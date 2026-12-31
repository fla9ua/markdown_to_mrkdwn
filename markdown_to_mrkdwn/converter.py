import copy
import itertools
import re
import logging
from typing import List, Tuple, Dict, Callable, Any, Iterable, Iterator, Optional


class _FenceTracker:
    """
    Tracks fenced code blocks line by line, including blocks inside list items
    and blockquotes.

    Attributes:
        fence: (char, length) of the open fence, or None outside code blocks.
    """

    _MARKER = r"(?:[-*+]|\d{1,9}[.)])"
    # CommonMark/GFM fenced code block: 3+ backticks or 3+ tildes, here also after
    # list markers. A backtick fence's info string may not contain backticks.
    _OPEN_RE = re.compile(
        r"^(?P<prefix>[ \t]*(?P<markers>(?:" + _MARKER + r"[ \t]+)*))"
        r"(?P<fence>`{3,}(?=[^`]*$)|~{3,})(?P<info>.*)$"
    )
    _BARE_RE = re.compile(r"^([ \t]*)(`{3,}|~{3,})\s*$")
    _LANGUAGE_RE = re.compile(r"[\w+#.-]+")
    _ITEM_RE = re.compile(r" *" + _MARKER + r"(?P<space> +|$)")
    _QUOTE_RE = re.compile(r"^(?:[ \t]*(?P<markers>(?:" + _MARKER + r"[ \t]+)*)>)+[ \t]?")
    # Lines that end a list item even without a blank line before them
    _BLOCK_START_RE = re.compile(r"#{1,6}(?:\s|$)|[>|]|%%TABLE_PLACEHOLDER_")

    def __init__(self, fence: Optional[Tuple[str, int]] = None):
        self.fence = fence
        self._items: List[int] = []  # content columns of the open list items
        self._after_blank = False
        # Open block in a list item: content column of the item (None for other
        # blocks), column of the fence, whether an indented line was seen, and
        # whether a closing fence is known to follow
        self._item: Optional[int] = None
        self._fence_column = 0
        self._indented = False
        self._closes = False
        # Blockquote of the previous line
        self._quote: Optional["_FenceTracker"] = None
        self._quote_depth = 0

    def update(self, line: str, following: Iterable[str] = ()) -> Optional[str]:
        """
        Process the next line.

        Slack only understands triple-backtick code blocks, so every recognised
        opening or closing fence (backticks or tildes, any length) is normalised
        to ```.

        Args:
            line: The line to process.
            following: The lines after it, read only if a code line in a list
                item is not indented enough to belong to the item.

        Returns:
            The line with its fence normalised if it is a fence delimiter,
            otherwise None.
        """
        if self.fence is not None:
            if self._quote is not None:
                content = self._strip_quote(line)
                if content is not None:
                    return self._update_quote(line, content, following)
                self.fence = None  # The block ends with its quote
            else:
                inside, fence_line = self._update_block(line, following)
                if inside:
                    return fence_line

        if not line.strip():
            self._after_blank = True
            self._quote = None
            return None

        column = self._column(line)
        match = self._OPEN_RE.match(line)
        self._update_items(line, column, match is not None)
        in_item = bool(self._items) and self._items[0] <= column

        quote = self._QUOTE_RE.match(line)
        if quote and (column < 4 or in_item):
            depth = quote.group(0).count(">")
            if self._quote is None or depth != self._quote_depth or quote.group("markers"):
                self._quote = _FenceTracker()
                self._quote_depth = depth
            return self._update_quote(line, line[quote.end():], following)
        self._quote = None

        if not match:
            return None
        # Other fences indented by 4 or more spaces are indented code
        if column >= 4 and not in_item and not match.group("markers"):
            return None

        prefix, fence = match.group("prefix"), match.group("fence")
        self.fence = (fence[0], len(fence))
        self._item = None
        if column >= 4 or match.group("markers"):
            self._item = self._items[-1]
            self._fence_column = len(prefix.expandtabs(4))
            self._indented = self._closes = False
        info = match.group("info").strip().split(maxsplit=1)
        language = info[0] if info else ""
        if not self._LANGUAGE_RE.fullmatch(language):
            language = ""
        return f"{prefix}```{language}"

    def contains_table(self, line: str, following: Iterable[str]) -> bool:
        """Check whether a table starting at the next line is inside the open block."""
        # Tables are not indented or quoted, so they are outside any blockquote
        if self.fence is None or self._quote is not None:
            return False
        return copy.copy(self)._update_block(line, following)[0]

    @staticmethod
    def _column(line: str) -> int:
        """Return the indentation of a line in columns."""
        return len(line[: len(line) - len(line.lstrip(" \t"))].expandtabs(4))

    def _update_items(self, line: str, column: int, is_fence: bool) -> None:
        """Update the open list items for a non-blank line outside code blocks."""
        after_blank, self._after_blank = self._after_blank, False
        text = "".join(line.split())
        is_rule = len(text) >= 3 and text[0] in "-*_" and text == text[0] * len(text)
        expanded = line.expandtabs(4).rstrip()
        match = None if is_rule else self._ITEM_RE.match(expanded)

        # Other text right below an item continues its paragraph
        if (match or after_blank or is_rule or is_fence
                or self._BLOCK_START_RE.match(line.lstrip())):
            while self._items and self._items[-1] > column:
                self._items.pop()
        while match:
            space = len(match.group("space"))
            self._items.append(match.end() if 1 <= space <= 4 else match.end() - space + 1)
            match = self._ITEM_RE.match(expanded, match.end()) if space else None

    def _update_block(self, line: str, following: Iterable[str]) -> Tuple[bool, Optional[str]]:
        """Return whether a line belongs to the open block, and its fence line if any."""
        assert self.fence is not None
        char, length = self.fence
        if self._item is None:
            # A closing fence uses the same character, is at least as long as the
            # opening fence, and has no info string.
            match = re.match(r"^( {0,3})" + re.escape(char) + "{" + str(length) + r",}[ \t]*$", line)
            if match:
                self.fence = None
                return True, f"{match.group(1)}```"
            return True, None

        if not line.strip():
            self._after_blank = True
            return True, None
        after_blank, self._after_blank = self._after_blank, False
        column = self._column(line)
        dedented = column < self._item and not self._closes
        if self._is_closing(line) and not (dedented and after_blank and self._indented):
            self.fence = None
            return True, f"{line[: len(line) - len(line.lstrip())]}```"
        if not dedented:
            self._indented = True
            return True, None

        # CommonMark ends the block here. Code pasted without its indentation is
        # common though, so go on if the closing fence of the block follows.
        next_item = self._indented and self._ITEM_RE.match(line.expandtabs(4))
        if not next_item and self._closes_later(line, following):
            self._closes = True
            return True, None
        self.fence = None
        self._after_blank = after_blank
        return False, None

    def _is_closing(self, line: str) -> bool:
        """Check for the closing fence of the open block in a list item."""
        assert self.fence is not None
        match = self._BARE_RE.match(line)
        return bool(
            match
            and match.group(2)[0] == self.fence[0]
            and len(match.group(2)) >= self.fence[1]
            and self._column(line) <= self._fence_column + 3
        )

    def _closes_later(self, line: str, following: Iterable[str]) -> bool:
        """Check whether the next fence closes the open block in a list item."""
        assert self.fence is not None and self._item is not None
        char, length = self.fence
        for text in itertools.chain([line], following):
            if char * length not in text:
                continue
            if self._is_closing(text):
                # Below indented code, a fence outside the item starts a new block
                return self._column(text) >= self._item or not self._indented
            match = self._OPEN_RE.match(text)
            if match and match.group("info").strip() and match.group("fence")[0] == char:
                return False
        return False

    def _strip_quote(self, line: str) -> Optional[str]:
        """Return the contents of a line of the current blockquote, or None after it."""
        match = re.match(r"(?:[ \t]*>){" + str(self._quote_depth) + r"}[ \t]?", line)
        return line[match.end():] if match else None

    def _quote_lines(self, following: Iterable[str]) -> Iterator[str]:
        for line in following:
            content = self._strip_quote(line)
            if content is None:
                return
            yield content

    def _update_quote(self, line: str, content: str, following: Iterable[str]) -> Optional[str]:
        """Process a line of the current blockquote."""
        assert self._quote is not None
        fence_line = self._quote.update(content, self._quote_lines(following))
        self.fence = self._quote.fence
        if fence_line is None:
            return None
        return line[: len(line) - len(content)] + fence_line


class SlackMarkdownConverter:
    """
    A converter class to transform Markdown text into Slack's mrkdwn format.

    Attributes:
        encoding (str): The character encoding used for the conversion.
        patterns (List[Tuple[str, str]]): A list of regex patterns and their replacements.
        plugins (Dict[str, Dict[str, Any]]): A dictionary of registered plugins.
        plugin_order (List[str]): A list of plugin names in execution order.
    """

    # As in CommonMark, * and ** only open emphasis before a non-space character
    # and only close it after one, so "2 * 3 * 4" has no emphasis.
    _EMPHASIS_TEXT = r"(?!\s)((?:[^*\n]|(?<=\s)\*(?=\s))+?)(?<!\s)"
    _BOLD_ITALIC_RE = re.compile(r"(?<!\*)\*\*\*" + _EMPHASIS_TEXT + r"\*\*\*(?!\*)")
    _ITALIC_RE = re.compile(r"(?<!\*)\*" + _EMPHASIS_TEXT + r"\*(?!\*)")
    # Bold text ends before the next opening **, which also keeps the search linear.
    _BOLD_RE = re.compile(
        r"(?<!\*)\*\*(?!\**\s)((?:(?!\s\*\*+[^\s*]).)+?)(?<!\s)(?<!\s\*)\*\*(?!\*)"
    )

    def __init__(self, encoding="utf-8"):
        """
        Initializes the SlackMarkdownConverter with a specified encoding.

        Args:
            encoding (str): The character encoding to use for the conversion. Default is 'utf-8'.
        """
        self.encoding = encoding
        self.in_code_block = False
        self.code_fence: Optional[Tuple[str, int]] = None  # (fence char, fence length) of the open block
        self._fence_tracker = _FenceTracker()
        self.table_replacements = {}
        self.plugins: Dict[str, Dict[str, Any]] = {}  # Dictionary to store plugins
        self.plugin_order: List[str] = []  # Plugin execution order
        # Use compiled regex patterns for better performance
        self.patterns: List[Tuple[re.Pattern, str]] = [
            (re.compile(r"^(\s*)[-*+] \[([ ])\] (.+)", re.MULTILINE), r"\1• ☐ \3"),  # Unchecked task list
            (re.compile(r"^(\s*)[-*+] \[([xX])\] (.+)", re.MULTILINE), r"\1• ☑ \3"),  # Checked task list
            (re.compile(r"^(\s*)[-*+] (.+)", re.MULTILINE), r"\1• \2"),  # Unordered list
            (re.compile(r"^(\s*)(\d+)\. (.+)", re.MULTILINE), r"\1\2. \3"),  # Ordered list
            (re.compile(r"!\[.*?\]\((.+?)\)", re.MULTILINE), r"<\1>"),  # Images to URL
            (self._ITALIC_RE, r"_\1_"),  # Italic
            (re.compile(r"^###### (.+?)\s*$", re.MULTILINE), r"*\1*"), # H6 as bold
            (re.compile(r"^##### (.+?)\s*$", re.MULTILINE), r"*\1*"), # H5 as bold
            (re.compile(r"^#### (.+?)\s*$", re.MULTILINE), r"*\1*"), # H4 as bold
            (re.compile(r"^### (.+?)\s*$", re.MULTILINE), r"*\1*"),  # H3 as bold
            (re.compile(r"^## (.+?)\s*$", re.MULTILINE), r"*\1*"),  # H2 as bold
            (re.compile(r"^# (.+?)\s*$", re.MULTILINE), r"*\1*"),  # H1 as bold
            (re.compile(r"(^|\s)~\*\*(.+?)\*\*(\s|$)", re.MULTILINE), r"\1 *\2* \3"),  # Bold with space handling
            (self._BOLD_RE, r"*\1*"),  # Bold
            (re.compile(r"__(.+?)__", re.MULTILINE), r"*\1*"),  # Underline as bold
            (re.compile(r"\[(.+?)\]\((.+?)\)", re.MULTILINE), r"<\2|\1>"),  # Links
            (re.compile(r"`(.+?)`", re.MULTILINE), r"`\1`"),  # Inline code
            (re.compile(r"^> (.+)", re.MULTILINE), r"> \1"),  # Blockquote
            (re.compile(r"^(---|\*\*\*|___)$", re.MULTILINE), r"──────────"),  # Horizontal line
            (re.compile(r"~~(.+?)~~", re.MULTILINE), r"~\1~"),  # Strikethrough
        ]
        self.inline_patterns: List[Tuple[re.Pattern, str]] = [
            (re.compile(r"!\[.*?\]\((.+?)\)", re.MULTILINE), r"<\1>"),  # Images to URL
            (self._ITALIC_RE, r"_\1_"),  # Italic
            (re.compile(r"(^|\s)~\*\*(.+?)\*\*(\s|$)", re.MULTILINE), r"\1 *\2* \3"),  # Bold with space handling
            (self._BOLD_RE, r"*\1*"),  # Bold
            (re.compile(r"__(.+?)__", re.MULTILINE), r"*\1*"),  # Underline as bold
            (re.compile(r"\[(.+?)\]\((.+?)\)", re.MULTILINE), r"<\2|\1>"),  # Links
            (re.compile(r"`(.+?)`", re.MULTILINE), r"`\1`"),  # Inline code
            (re.compile(r"~~(.+?)~~", re.MULTILINE), r"~\1~"),  # Strikethrough
        ]
        # Placeholders for triple emphasis
        self.triple_start = "%%BOLDITALIC_START%%"
        self.triple_end = "%%BOLDITALIC_END%%"

    def register_plugin(self, name: str, converter_func: Callable[[str], str], 
                       priority: int = 50, scope: str = "line", timing: str = "after") -> None:
        """
        Register a custom conversion plugin.
        
        Args:
            name (str): A unique name for the plugin
            converter_func (callable): A function that takes a text string and returns the converted text
            priority (int): Execution priority (lower numbers execute first)
            scope (str): Application scope - "global" (entire text), "line" (line by line), or "block" (block by block)
            timing (str): When to apply the plugin for line scope - "before" or "after" (default: "after")
        """
        if scope not in ["global", "line", "block"]:
            raise ValueError("Plugin scope must be 'global', 'line', or 'block'")
        if scope == "line" and timing not in ["before", "after"]:
            raise ValueError("Plugin timing must be 'before' or 'after' for line scope")
        self.plugins[name] = {
            "func": converter_func,
            "priority": priority,
            "scope": scope,
            "timing": timing if scope == "line" else None
        }
        # Update plugin execution order based on priority (lower numbers execute first, ascending order)
        self.plugin_order = sorted(
            self.plugins.keys(),
            key=lambda x: self.plugins[x]["priority"]
        )
        
    def remove_plugin(self, name: str) -> bool:
        """
        Remove a registered plugin.
        
        Args:
            name (str): The name of the plugin to remove
            
        Returns:
            bool: True if the plugin was removed, False if it wasn't found
        """
        if name in self.plugins:
            del self.plugins[name]
            self.plugin_order = [p for p in self.plugin_order if p != name]
            return True
        return False
        
    def get_registered_plugins(self) -> Dict[str, Dict[str, Any]]:
        """
        Get a list of all registered plugins.
        
        Returns:
            Dict[str, Dict[str, Any]]: A dictionary of plugin names and their properties
        """
        return {name: {
            "priority": info["priority"],
            "scope": info["scope"],
            "timing": info.get("timing")
        } for name, info in self.plugins.items()}

    def convert(self, markdown: str) -> str:
        """
        Convert Markdown text to Slack's mrkdwn format.

        Args:
            markdown (str): The Markdown text to convert.

        Returns:
            str: The converted text in Slack's mrkdwn format.
        """
        if not markdown:
            return ""

        try:
            markdown = markdown.strip()
            self.in_code_block = False
            self.code_fence = None
            self._fence_tracker = _FenceTracker()

            self.table_replacements = {}

            markdown = self._convert_tables(markdown)
            
            # Apply global scope plugins
            for plugin_name in self.plugin_order:
                plugin = self.plugins[plugin_name]
                if plugin["scope"] == "global":
                    markdown = plugin["func"](markdown)
            
            lines = markdown.splitlines()
            converted_lines = []

            # Get line-scope plugins for before/after timing in ascending priority order
            before_line_plugins = [name for name in self.plugin_order
                                  if self.plugins[name]["scope"] == "line" and self.plugins[name].get("timing", "after") == "before"]
            after_line_plugins = [name for name in self.plugin_order
                                 if self.plugins[name]["scope"] == "line" and self.plugins[name].get("timing", "after") == "after"]
            
            for index, line in enumerate(lines):
                following = self._lines_from(lines, index + 1)
                # Skip conversion for table placeholders
                if line.startswith("%%TABLE_PLACEHOLDER_") and line.endswith("%%"):
                    converted_lines.append(self._convert_line(line, following))
                    continue
                
                # Apply before line scope plugins
                for plugin_name in before_line_plugins:
                    line = self.plugins[plugin_name]["func"](line)
                
                # Apply standard line conversion
                line = self._convert_line(line, following)
                
                # Apply after line scope plugins
                for plugin_name in after_line_plugins:
                    line = self.plugins[plugin_name]["func"](line)
                
                converted_lines.append(line)
                
            result = "\n".join(converted_lines)

            for placeholder, table in self.table_replacements.items():
                result = result.replace(placeholder, table)
            
            # Apply block scope plugins
            for plugin_name in self.plugin_order:
                plugin = self.plugins[plugin_name]
                if plugin["scope"] == "block":
                    result = plugin["func"](result)
                
            return result.encode(self.encoding).decode(self.encoding)
        except Exception as e:
            # Log the error for debugging
            logging.error(f"Markdown conversion error: {str(e)}")
            return markdown

    def _convert_tables(self, markdown: str) -> str:
        """
        Convert Markdown tables to Slack's mrkdwn format.
        Tables inside code blocks are preserved as-is.

        Args:
            markdown (str): The Markdown text containing tables.

        Returns:
            str: The text with tables converted to Slack's format.
        """
        table_pattern = re.compile(
            r"^\|(.+)\|\s*$\n^\|[-:| ]+\|\s*$(\n^\|.+\|\s*$)*", re.MULTILINE
        )

        # Follow code blocks up to each table in turn
        lines = markdown.split("\n")
        tracker = _FenceTracker()
        index = position = 0

        def convert_table(match):
            nonlocal index, position
            original_table = match.group(0)

            while position < match.start():
                tracker.update(lines[index], self._lines_from(lines, index + 1))
                position += len(lines[index]) + 1
                index += 1

            # If inside code block, return original table unchanged
            # (a table row may also be what ends a block in a list item)
            if tracker.contains_table(lines[index], self._lines_from(lines, index + 1)):
                return original_table

            table_lines = original_table.strip().split("\n")
            header_line = table_lines[0]
            separator_line = table_lines[1]
            data_lines = table_lines[2:] if len(table_lines) > 2 else []

            headers = [cell.strip() for cell in header_line.strip("|").split("|")]

            rows = []
            for line in data_lines:
                cells = [self._convert_table_cell(cell.strip()) for cell in line.strip("|").split("|")]
                rows.append(cells)

            result = []
            result.append(" | ".join(f"*{header}*" for header in headers))

            for row in rows:
                result.append(" | ".join(row))

            placeholder = f"%%TABLE_PLACEHOLDER_{hash(original_table)}%%"
            self.table_replacements[placeholder] = "\n".join(result)
            return placeholder

        return table_pattern.sub(convert_table, markdown)

    # Inline code: a run of backticks closed by a run of the same length.
    _CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)")
    _CODE_SPAN_PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")

    def _protect_code_spans(self, text: str) -> Tuple[str, List[str]]:
        """
        Replace inline code with placeholders so its contents are not converted.

        Args:
            text (str): A single line or table cell of Markdown text.

        Returns:
            The text with placeholders, and the code spans they stand for.
        """
        spans: List[str] = []

        def protect(match):
            spans.append(match.group(0))
            return f"\x00{len(spans) - 1}\x00"

        # NUL marks the placeholders and is not valid in Markdown text
        return self._CODE_SPAN_RE.sub(protect, text.replace("\x00", "")), spans

    # URL of a link or image, with one level of balanced parentheses, and an
    # optional title. Slack links have no title, so it is dropped.
    _LINK_URL_RE = re.compile(
        r"(?<=\]\()((?:[^()\s\x00]|\([^()\s\x00]*\))+)"
        r"(?:\s+(?:\"[^\"]*\"|'[^']*'))?(?=\))"
    )

    def _protect_link_urls(self, text: str, spans: List[str]) -> str:
        """Replace link URLs with placeholders too, adding them to ``spans``."""
        label_start = text.find("[")

        def protect(match):
            if not 0 <= label_start < match.start():
                return match.group(0)
            spans.append(match.group(1))
            return f"\x00{len(spans) - 1}\x00"

        return self._LINK_URL_RE.sub(protect, text)

    def _restore_code_spans(self, text: str, spans: List[str]) -> str:
        """Put the code spans and link URLs taken out above back."""
        return self._CODE_SPAN_PLACEHOLDER_RE.sub(lambda m: spans[int(m.group(1))], text)

    def _convert_table_cell(self, text: str) -> str:
        """
        Convert inline Markdown formatting supported inside table cells.

        Tables are extracted before normal line conversion, so body cells need
        their own inline formatting pass to match non-table text behavior.
        """
        text, code_spans = self._protect_code_spans(text)
        text = self._protect_link_urls(text, code_spans)

        text = self._BOLD_ITALIC_RE.sub(
            lambda m: f"{self.triple_start}{m.group(1)}{self.triple_end}",
            text,
        )

        for pattern, replacement in self.inline_patterns:
            text = pattern.sub(replacement, text)

        text = re.sub(
            re.escape(self.triple_start) + r"(.*?)" + re.escape(self.triple_end),
            r"*_\1_*",
            text,
            flags=re.MULTILINE,
        )

        return self._restore_code_spans(text, code_spans)

    # Slack ends a code block at any ```, so backtick runs inside a block are
    # split with zero-width spaces to keep the block contained.
    _BACKTICK_RUN_RE = re.compile(r"`{3,}")

    @staticmethod
    def _lines_from(lines: List[str], start: int) -> Iterator[str]:
        """Iterate over the lines from an index on without copying them."""
        return (lines[i] for i in range(start, len(lines)))

    def _convert_line(self, line: str, following: Iterable[str] = ()) -> str:
        """
        Convert a single line of Markdown.

        Args:
            line (str): A single line of Markdown text.
            following (Iterable[str]): The lines after it, if known.

        Returns:
            str: The converted line in Slack's mrkdwn format.
        """
        if self._fence_tracker.fence != self.code_fence:
            self._fence_tracker = _FenceTracker(self.code_fence)
        fence_line = self._fence_tracker.update(line, following)
        self.code_fence = self._fence_tracker.fence
        self.in_code_block = self.code_fence is not None
        if line.startswith("%%TABLE_PLACEHOLDER_") and line.endswith("%%"):
            return line

        if fence_line is not None:
            prefix, _, language = fence_line.partition("```")
            if prefix.strip():
                # Convert the list markers before the fence
                for pattern, replacement in self.patterns:
                    prefix = pattern.sub(replacement, prefix + "x")[:-1]
            elif len(prefix.expandtabs(4)) < 4:
                prefix = ""
            return f"{prefix}```{language}"

        if self.in_code_block:
            return self._BACKTICK_RUN_RE.sub(lambda m: "\u200b".join(m.group(0)), line)

        line, code_spans = self._protect_code_spans(line)
        line = self._protect_link_urls(line, code_spans)

        line = self._BOLD_ITALIC_RE.sub(
            lambda m: f"{self.triple_start}{m.group(1)}{self.triple_end}",
            line,
        )

        for pattern, replacement in self.patterns:
            line = pattern.sub(replacement, line)

        line = re.sub(
            re.escape(self.triple_start) + r"(.*?)" + re.escape(self.triple_end),
            r"*_\1_*",
            line,
            flags=re.MULTILINE,
        )

        return self._restore_code_spans(line, code_spans).rstrip()

    def register_regex_plugin(self, name: str, pattern: str, replacement: str, priority: int = 50, timing: str = "after") -> None:
        """
        Register a line-scope plugin using only regex pattern and replacement.
        Args:
            name (str): Unique name for the plugin
            pattern (str): Regex pattern to search for
            replacement (str): Replacement string
            priority (int): Execution priority (lower numbers execute first)
            timing (str): When to apply the plugin - "before" or "after" (default: "after")
        """
        compiled = re.compile(pattern)
        def regex_func(line: str) -> str:
            return compiled.sub(replacement, line)
        self.register_plugin(name, regex_func, priority=priority, scope="line", timing=timing)
