import re
import logging
from typing import List, Tuple, Dict, Callable, Any, Optional


class _FenceTracker:
    """Tracks fenced code blocks line by line, also in list items and blockquotes."""

    _MARKERS = r"(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)"
    _ITEM_RE = re.compile(r"[ \t]*" + _MARKERS)
    # Unindented lines that end a list without a blank line before them
    _LIST_END_RE = re.compile(r"[#>|`~%]|([-*_])[ \t]*(?:\1[ \t]*){2,}$")
    _QUOTE_RE = re.compile(r"(?:[ \t]*" + _MARKERS + r"*>)+[ \t]?")
    # CommonMark/GFM fenced code block: 3+ backticks or 3+ tildes. A backtick
    # fence's info string may not contain backticks.
    _OPEN_RE = re.compile(
        r"(?P<prefix>[ \t]*" + _MARKERS + r"*)(?P<fence>`{3,}(?=[^`]*$)|~{3,})(?P<info>.*)$"
    )
    _CLOSE_RE = re.compile(r"([ \t]*)(`{3,}|~{3,})[ \t]*(\r?)$")
    _LANGUAGE_RE = re.compile(r"[\w+#.-]+")

    def __init__(self, fence: Optional[Tuple[str, int]] = None):
        self.fence = fence  # (char, length) of the open fence
        self.max_indent = 3  # Indentation allowed for its closing fence
        self.quote = 0  # Number of > before the current line
        # 0: outside lists, 1: in a list, 2: in a list, after a blank line
        self.in_list = 0
        self.in_quoted_list = 0

    def update(self, line: str) -> Optional[str]:
        """
        Process the next line.

        Slack only understands triple-backtick code blocks, so every opening or
        closing fence is normalised to ```.

        Returns:
            The normalised line if it is a fence delimiter, otherwise None.
        """
        if self.fence and self.quote:
            quote = self.match_quote(line)
            if not quote:
                self.fence = None  # The block ends with its quote
        else:
            quote = None
        if self.fence:
            # A closing fence uses the same character, is at least as long as the
            # opening fence, and has no info string.
            match = self._CLOSE_RE.match(line, quote.end() if quote else 0)
            if (
                not match
                or not match.group(2).startswith(self.fence[0] * self.fence[1])
                or len(match.group(1).expandtabs(4)) > self.max_indent
                # Only nested blocks can be closed by a line that ends with \r
                or (match.group(3) and not self.quote and self.max_indent == 3)
            ):
                return None
            self.fence = None
            return line[: match.start(2)] + "```"

        in_list = self.in_list = self._update_list(self.in_list, line)
        quote = self._QUOTE_RE.match(line)
        if quote and (in_list or line.expandtabs(4)[:4].strip()):
            if not self.quote or quote.group().strip(" \t>"):
                self.in_quoted_list = 0
            self.quote = quote.group().count(">")
            in_list = self.in_quoted_list = self._update_list(self.in_quoted_list, line[quote.end():])
        else:
            quote, self.quote = None, 0

        match = self._OPEN_RE.match(line, quote.end() if quote else 0)
        if not match:
            return None
        indent = len(match.group("prefix").expandtabs(4))
        nested = indent >= 4 or bool(match.group("prefix").strip())
        # Outside lists, 4 or more spaces make an indented code block
        if nested and not in_list:
            return None
        self.fence = (match.group("fence")[0], len(match.group("fence")))
        self.max_indent = indent + 3 if nested else 3
        info = match.group("info").split(maxsplit=1)
        language = info[0] if info and self._LANGUAGE_RE.fullmatch(info[0]) else ""
        return f"{line[: match.start('fence')]}```{language}"

    def match_quote(self, line: str) -> Optional["re.Match[str]"]:
        """Match the > markers of a line in the current blockquote."""
        return re.match(r"(?:[ \t]*>){%d}[ \t]?" % self.quote, line)

    def _update_list(self, in_list: int, line: str) -> int:
        """Return the list state after a line outside code blocks."""
        if not line.strip():
            return 2 if in_list else 0
        ends_list = self._LIST_END_RE.match(line)
        if self._ITEM_RE.match(line) and not ends_list:
            return 1
        # Unindented text right below an item still belongs to it
        if line[0] not in " \t" and (in_list == 2 or ends_list):
            return 0
        return min(in_list, 1)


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
    # "__" with an ASCII letter or digit on its outer side is inside a word (only
    # ASCII, so Japanese text keeps working). The text ends before a "__" that can
    # only open, which also keeps the search linear.
    _UNDERLINE_BOLD_RE = re.compile(
        r"(?<![A-Za-z0-9_])__((?:(?!(?<![A-Za-z0-9_])__+[A-Za-z0-9]).)+?)__(?!_*[A-Za-z0-9])"
    )

    # A match starts at the first "[" before the URL, which may be an earlier
    # bracket than the one that opens the link: see _convert_link.
    _LINK_RE = re.compile(r"\[(.+?)\]\((.+?)\)")
    _BRACKET_RE = re.compile(r"(?<!\\)[\[\]]")  # Not escaped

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
            # Horizontal line: 3 or more of one character. First, as "- - -" looks like a list
            (re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$", re.MULTILINE), r"──────────"),
            (re.compile(r"^(\s*)[-*+] \[([ ])\] (.+)", re.MULTILINE), r"\1• ☐ \3"),  # Unchecked task list
            (re.compile(r"^(\s*)[-*+] \[([xX])\] (.+)", re.MULTILINE), r"\1• ☑ \3"),  # Checked task list
            (re.compile(r"^(\s*)[-*+] (.+)", re.MULTILINE), r"\1• \2"),  # Unordered list
            (re.compile(r"^(\s*)(\d+)\. (.+)", re.MULTILINE), r"\1\2. \3"),  # Ordered list
            (re.compile(r"!\[.*?\]\((.+?)\)", re.MULTILINE), r"<\1>"),  # Images to URL
            (self._ITALIC_RE, "\x02_\\1_\x03"),  # Italic
            (re.compile(r"^###### (.+?)\s*$", re.MULTILINE), self._convert_heading), # H6 as bold
            (re.compile(r"^##### (.+?)\s*$", re.MULTILINE), self._convert_heading), # H5 as bold
            (re.compile(r"^#### (.+?)\s*$", re.MULTILINE), self._convert_heading), # H4 as bold
            (re.compile(r"^### (.+?)\s*$", re.MULTILINE), self._convert_heading),  # H3 as bold
            (re.compile(r"^## (.+?)\s*$", re.MULTILINE), self._convert_heading),  # H2 as bold
            (re.compile(r"^# (.+?)\s*$", re.MULTILINE), self._convert_heading),  # H1 as bold
            (re.compile(r"(^|\s)~\*\*(.+?)\*\*(\s|$)", re.MULTILINE), r"\1 *\2* \3"),  # Bold with space handling
            (self._BOLD_RE, "\x02*\\1*\x03"),  # Bold
            (self._UNDERLINE_BOLD_RE, "\x02*\\1*\x03"),  # Underline as bold
            (self._LINK_RE, self._convert_link),  # Links
            (re.compile(r"`(.+?)`", re.MULTILINE), r"`\1`"),  # Inline code
            (re.compile(r"^> (.+)", re.MULTILINE), r"> \1"),  # Blockquote
            (re.compile(r"~~(.+?)~~", re.MULTILINE), "\x02~\\1~\x03"),  # Strikethrough
        ]
        self.inline_patterns: List[Tuple[re.Pattern, str]] = [
            (re.compile(r"!\[.*?\]\((.+?)\)", re.MULTILINE), r"<\1>"),  # Images to URL
            (self._ITALIC_RE, "\x02_\\1_\x03"),  # Italic
            (re.compile(r"(^|\s)~\*\*(.+?)\*\*(\s|$)", re.MULTILINE), r"\1 *\2* \3"),  # Bold with space handling
            (self._BOLD_RE, "\x02*\\1*\x03"),  # Bold
            (self._UNDERLINE_BOLD_RE, "\x02*\\1*\x03"),  # Underline as bold
            (self._LINK_RE, self._convert_link),  # Links
            (re.compile(r"`(.+?)`", re.MULTILINE), r"`\1`"),  # Inline code
            (re.compile(r"~~(.+?)~~", re.MULTILINE), "\x02~\\1~\x03"),  # Strikethrough
        ]
        # Placeholders for triple emphasis
        self.triple_start = "%%BOLDITALIC_START%%"
        self.triple_end = "%%BOLDITALIC_END%%"

    def _convert_link(self, match) -> str:
        """
        Convert a link. As in CommonMark, its text starts at the "[" that the
        "]" before the URL closes, so "[1] see [a](b)" has the link text "a"
        and "[1] see " is kept as it is.
        """
        text, url = match.groups()
        open_brackets = [-1]  # The "[" that the match starts with
        for bracket in self._BRACKET_RE.finditer(text):
            if bracket.group() == "[":
                open_brackets.append(bracket.start())
            elif open_brackets:
                open_brackets.pop()
        start = open_brackets[-1] if open_brackets else -1
        if start < 0:
            return f"<{url}|{text}>"
        if start == len(text) - 1:
            return match.group(0)  # No link text: unchanged, like "[](b)"
        return f"[{text[:start]}<{url}|{text[start + 1:]}>"

    def _convert_heading(self, match) -> str:
        """Wrap a heading in bold."""
        return f"*{self._remove_bold(match.group(1))}*"

    def _remove_bold(self, text: str) -> str:
        """
        Drop the bold markers inside a heading or table header: the whole text
        is bold already, and Slack does not nest bold.
        """
        text = re.sub(
            re.escape(self.triple_start) + r"(.*?)" + re.escape(self.triple_end),
            "\x02_\\1_\x03",
            text,
        )

        def unbold(bold):
            # A run like "******" or "______" is not bold text
            return bold.group(1) if bold.group(1).strip("*_") else bold.group(0)

        text = self._BOLD_RE.sub(unbold, text)
        return self._UNDERLINE_BOLD_RE.sub(unbold, text)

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
            
            for line in lines:
                # Skip conversion for table placeholders
                if line.startswith("%%TABLE_PLACEHOLDER_") and line.endswith("%%"):
                    converted_lines.append(self._convert_line(line))
                    continue
                
                # Apply before line scope plugins
                for plugin_name in before_line_plugins:
                    line = self.plugins[plugin_name]["func"](line)
                
                # Apply standard line conversion
                line = self._convert_line(line)
                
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
        # [^\S\n] keeps a match from running past a blank line, which ends the table
        table_pattern = re.compile(
            r"^\|(.+)\|[^\S\n]*$\n^\|[-:| ]+\|[^\S\n]*$(\n^\|.+\|[^\S\n]*$)*", re.MULTILINE
        )

        tracker = _FenceTracker()
        position = 0

        def convert_table(match):
            nonlocal position
            original_table = match.group(0)

            # Follow code blocks from the previous table to this one
            for line in markdown[position:match.start()].split("\n")[:-1]:
                tracker.update(line)
            position = match.start()

            # If inside code block, return original table unchanged
            if tracker.fence and not tracker.quote:
                return original_table

            table_lines = original_table.strip().split("\n")
            header_line = table_lines[0]
            separator_line = table_lines[1]
            data_lines = table_lines[2:] if len(table_lines) > 2 else []

            headers = [
                self._convert_table_cell(cell, header=True)
                for cell in self._split_table_row(header_line)
            ]

            rows = []
            for line in data_lines:
                cells = [self._convert_table_cell(cell) for cell in self._split_table_row(line)]
                rows.append(cells)

            result = []
            result.append(" | ".join(headers))

            for row in rows:
                result.append(" | ".join(row))

            placeholder = f"%%TABLE_PLACEHOLDER_{hash(original_table)}%%"
            self.table_replacements[placeholder] = "\n".join(result)
            return placeholder

        return table_pattern.sub(convert_table, markdown)

    # As in GFM, a pipe after a backslash is part of the cell, also in inline code.
    _CELL_SEPARATOR_RE = re.compile(r"(?<!\\)\|")

    def _split_table_row(self, line: str) -> List[str]:
        """Split a table row into cells, writing escaped pipes as plain ones."""
        row = line.lstrip("|")
        body = row.rstrip("|")
        if body != row and body.endswith("\\"):
            body += "|"  # the first pipe stripped off was escaped
        return [
            cell.strip().replace("\\|", "|")
            for cell in self._CELL_SEPARATOR_RE.split(body)
        ]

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
            spans.append(f"\x02{match.group(0)}\x03")
            return f"\x00{len(spans) - 1}\x00"

        # NUL marks the placeholders, \x02 and \x03 the edges of formatted text
        return self._CODE_SPAN_RE.sub(protect, re.sub("[\x00\x02\x03]", "", text)), spans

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

    # A link around one or more images, such as a badge, and maybe text. The alt text
    # may contain one level of brackets, e.g. "[CI] Build".
    _IMAGE = r"!\[([^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*)\]\([^()]*\)"
    _IMAGE_RE = re.compile(_IMAGE)
    _LINKED_IMAGE_RE = re.compile(rf"(?<!!)\[((?:[^\[\]]*{_IMAGE})+[^\[\]]*)\]\(([^()]+)\)")

    def _protect_linked_images(self, text: str, spans: List[str]) -> str:
        """
        Replace images inside links with placeholders for their alt text, adding it to
        ``spans``: Slack cannot nest links. The link itself is converted later, unless
        it has no text at all.
        """

        def restore(part):
            part = self._CODE_SPAN_PLACEHOLDER_RE.sub(lambda m: spans[int(m.group(1))], part)
            return re.sub("[\x02\x03]", "", part).strip()

        def protect(part):
            spans.append(part)
            return f"\x00{len(spans) - 1}\x00"

        def protect_alt(match):
            # "<" and ">" would end the label early or start another link
            alt = restore(match.group(1)).replace("<", "&lt;").replace(">", "&gt;")
            return protect(alt) if alt else ""

        def convert(match):
            label = self._IMAGE_RE.sub(protect_alt, match.group(1)).strip()
            url = match.group(3)
            return f"[{label}]({url})" if label else protect(f"<{restore(url)}>")

        return self._LINKED_IMAGE_RE.sub(convert, text)

    # A URL written as text: whole inside angle brackets. Otherwise it ends before
    # "**", "~~" and trailing punctuation or emphasis markers, and may contain one
    # level of balanced parentheses. Trailing "_" are captured separately.
    _URL_CHAR = r"(?:(?!\*\*|~~)[!#-'*-;=?-Z\\^_a-{}~])"
    _BARE_URL_RE = re.compile(
        r"(?<=<)https?://[^\s<>|\x00]+(?=[>|])"
        rf"|https?://(?:{_URL_CHAR}|\({_URL_CHAR}*\))+(?<![.,:;!?'*_~])(_*)",
        re.IGNORECASE,
    )

    def _protect_bare_urls(self, text: str, spans: List[str]) -> str:
        """Replace bare URLs with placeholders too, adding them to ``spans``."""
        unclosed, end = 0, 0  # whether a "__" before the URL is still open

        def protect(match):
            nonlocal unclosed, end
            url, tail = match.group(0), match.group(1) or ""
            unclosed = (unclosed + text.count("__", end, match.start())) % 2
            end = match.end()
            if unclosed and len(tail) > 1:  # "__" closing bold, not part of the URL
                url, unclosed = url[: -len(tail)], 0
            else:
                tail = ""
            # Slack would take a closing marker as part of a bare URL
            if tail or text[end : end + 1] in ("*", "~"):
                label_end = text.find("](", end)
                if label_end < 0 or "[" in text[end:label_end]:  # not in a link label
                    url = f"<{url}>"
            spans.append(url)
            return f"\x00{len(spans) - 1}\x00{tail}"

        return self._BARE_URL_RE.sub(protect, text)

    def _restore_code_spans(self, text: str, spans: List[str]) -> str:
        """Put the code spans and link URLs taken out above back."""
        text = self._CODE_SPAN_PLACEHOLDER_RE.sub(lambda m: spans[int(m.group(1))], text)
        text = self._TIGHT_START_RE.sub("\u200b", text)
        text = self._TIGHT_END_RE.sub("\u200b", text)
        return re.sub("[\x02\x03]", "", text)

    # Slack shows the markers as plain text if a letter, a digit or certain
    # punctuation touches them on the outside, as is usual in Japanese. A
    # zero-width space in between makes the formatting work.
    _TIGHT_CHAR = r"[^\W_]|[\u3001-\u30ff\uff00-\uffef]"
    _TIGHT_START_RE = re.compile(rf"(?<=[')\]}}\x03]|{_TIGHT_CHAR})\x02")
    _TIGHT_END_RE = re.compile(rf"\x03(?=[(&]|{_TIGHT_CHAR})")

    def _convert_table_cell(self, text: str, header: bool = False) -> str:
        """
        Convert inline Markdown formatting supported inside table cells.

        Tables are extracted before normal line conversion, so cells need their
        own inline formatting pass to match non-table text behavior. Header
        cells are wrapped in bold, unless they are empty.
        """
        text, code_spans = self._protect_code_spans(text)
        text = self._protect_link_urls(text, code_spans)
        text = self._protect_linked_images(text, code_spans)
        text = self._protect_bare_urls(text, code_spans)

        text = self._BOLD_ITALIC_RE.sub(
            lambda m: f"{self.triple_start}{m.group(1)}{self.triple_end}",
            text,
        )

        if header:
            text = self._remove_bold(text)

        for pattern, replacement in self.inline_patterns:
            text = pattern.sub(replacement, text)

        text = re.sub(
            re.escape(self.triple_start) + r"(.*?)" + re.escape(self.triple_end),
            "\x02*_\\1_*\x03",
            text,
            flags=re.MULTILINE,
        )

        text = self._restore_code_spans(text, code_spans)
        return f"*{text}*" if header and text else text

    # Slack ends a code block at any ```, so backtick runs inside a block are
    # split with zero-width spaces to keep the block contained.
    _BACKTICK_RUN_RE = re.compile(r"`{3,}")

    def _convert_line(self, line: str) -> str:
        """
        Convert a single line of Markdown.

        Args:
            line (str): A single line of Markdown text.

        Returns:
            str: The converted line in Slack's mrkdwn format.
        """
        if self._fence_tracker.fence != self.code_fence:
            self._fence_tracker = _FenceTracker(self.code_fence)
        if self.code_fence and self._fence_tracker.quote:
            quote = self._fence_tracker.match_quote(line)
            if not quote:  # Close the block, which ends with its quote
                self.code_fence = None
                return "```\n" + self._convert_line(line)
            # Slack only wants the > before the opening fence and would show others
            fence_line = self._fence_tracker.update(line)
            self.code_fence = self._fence_tracker.fence
            self.in_code_block = self.code_fence is not None
            if fence_line is not None:
                return "```"
            line = line[quote.end():]
            return self._BACKTICK_RUN_RE.sub(lambda m: "\u200b".join(m.group(0)), line)
        fence_line = self._fence_tracker.update(line)
        self.code_fence = self._fence_tracker.fence
        self.in_code_block = self.code_fence is not None
        if line.startswith("%%TABLE_PLACEHOLDER_") and line.endswith("%%"):
            return line

        if fence_line is not None:
            prefix, fence, language = fence_line.partition("```")
            if not prefix.strip():
                # Fences indented by 0-3 spaces lose their indentation
                return (prefix if len(prefix.expandtabs(4)) > 3 else "") + fence + language
            for pattern, replacement in self.patterns:  # List markers
                prefix = pattern.sub(replacement, prefix + "x")[:-1]
            return prefix + fence + language

        if self.in_code_block:
            return self._BACKTICK_RUN_RE.sub(lambda m: "\u200b".join(m.group(0)), line)

        line, code_spans = self._protect_code_spans(line)
        line = self._protect_link_urls(line, code_spans)
        line = self._protect_linked_images(line, code_spans)
        line = self._protect_bare_urls(line, code_spans)

        line = self._BOLD_ITALIC_RE.sub(
            lambda m: f"{self.triple_start}{m.group(1)}{self.triple_end}",
            line,
        )

        for pattern, replacement in self.patterns:
            line = pattern.sub(replacement, line)

        line = re.sub(
            re.escape(self.triple_start) + r"(.*?)" + re.escape(self.triple_end),
            "\x02*_\\1_*\x03",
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
