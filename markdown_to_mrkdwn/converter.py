import re
import logging
from typing import List, Tuple, Dict, Callable, Any, Optional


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
                    converted_lines.append(line)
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
        table_pattern = re.compile(
            r"^\|(.+)\|\s*$\n^\|[-:| ]+\|\s*$(\n^\|.+\|\s*$)*", re.MULTILINE
        )

        def convert_table(match):
            original_table = match.group(0)
            match_start = match.start()
            
            # Check if this table is inside a code block
            text_before = markdown[:match_start]
            open_fence = None
            for line in text_before.split('\n'):
                open_fence, _ = self._update_code_fence(open_fence, line)
            
            # If inside code block, return original table unchanged
            if open_fence is not None:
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

    # A URL written as text. It ends at non-ASCII text, "<", ">", "|" (Slack's
    # <url|label>), a quote, a backtick or the "](" of a link.
    _URL_SCHEME_RE = re.compile(r"(?i:https?)://")
    _BARE_URL_RE = re.compile(r"(?i:https?)://(?:(?!\]\()[!#-;=?-_a-{}~])+")
    # Inside "**" or "~~", which URLs hardly contain, those markers end the URL
    _BARE_URL_IN_EMPHASIS_RE = re.compile(
        r"(?i:https?)://(?:(?!\]\(|\*\*|~~)[!#-;=?-_a-{}~])+"
    )
    _EMPHASIS_RUN_RE = re.compile(r"\*+|_+|~+")

    def _protect_bare_urls(self, text: str, spans: List[str]) -> str:
        """
        Replace bare URLs with placeholders too, adding them to ``spans``.

        Punctuation, unmatched brackets and markers that close emphasis opened
        before the URL are left outside it.
        """
        opened = {"*": 0, "_": 0, "~": 0}  # emphasis markers not closed yet
        position = 0  # end of the text already scanned for markers

        def scan(end):
            for run in self._EMPHASIS_RUN_RE.finditer(text, position, end):
                char, start, stop = run.group(0)[0], run.start(), run.end()
                size = stop - start
                if opened[char] and start and not text[start - 1].isspace():
                    opened[char] -= min(size, opened[char])
                elif stop < len(text) and not text[stop].isspace():
                    # As in "a__b", "_" after a letter or digit opens nothing
                    if char != "_" or not start or not text[start - 1].isalnum():
                        opened[char] += size

        parts: List[str] = []
        copied = 0  # end of the text already in parts
        for scheme in self._URL_SCHEME_RE.finditer(text):
            start = scheme.start()
            if start < position:
                continue
            scan(start)
            position = start
            angled = text[start - 1 : start] == "<"
            in_emphasis = not angled and max(opened["*"], opened["~"]) >= 2
            pattern = self._BARE_URL_IN_EMPHASIS_RE if in_emphasis else self._BARE_URL_RE
            match = pattern.match(text, start)
            if not match:
                continue
            url, position = match.group(0), match.end()
            end = len(url)
            if not (angled and text[position : position + 1] in (">", "|")):
                unmatched = {
                    ")": url.count(")") - url.count("("),
                    "]": url.count("]") - url.count("["),
                }
                while end:
                    char = url[end - 1]
                    if char in ".,:;!?'":
                        end -= 1
                    elif unmatched.get(char, 0) > 0:
                        unmatched[char] -= 1
                        end -= 1
                    elif opened.get(char, 0) >= (1 if char == "*" else 2):
                        first = end
                        while url[first - 1] == char:
                            first -= 1
                        closing = min(end - first, opened[char])
                        opened[char] -= closing
                        end -= closing
                    else:
                        break
            spans.append(url[:end])
            parts.append(f"{text[copied:start]}\x00{len(spans) - 1}\x00{url[end:]}")
            copied = position

        parts.append(text[copied:])
        return "".join(parts)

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
        text = self._protect_bare_urls(text, code_spans)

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

    # CommonMark/GFM fenced code block: 0-3 spaces of indentation, then 3+ backticks
    # or 3+ tildes. A backtick fence's info string may not contain backticks.
    _FENCE_OPEN_RE = re.compile(r"^ {0,3}(?P<fence>`{3,}(?=[^`]*$)|~{3,})(?P<info>.*)$")
    _FENCE_LANGUAGE_RE = re.compile(r"[\w+#.-]+")
    # Slack ends a code block at any ```, so backtick runs inside a block are
    # split with zero-width spaces to keep the block contained.
    _BACKTICK_RUN_RE = re.compile(r"`{3,}")

    def _update_code_fence(
        self, open_fence: Optional[Tuple[str, int]], line: str
    ) -> Tuple[Optional[Tuple[str, int]], Optional[str]]:
        """
        Track fenced code block state for a single line.

        Slack only understands triple-backtick code blocks, so every recognised
        opening or closing fence (backticks or tildes, any length) is normalised
        to ```.

        Args:
            open_fence: (char, length) of the currently open fence, or None.
            line: The line to inspect.

        Returns:
            The new fence state, and the Slack fence line to emit if ``line`` is
            a fence delimiter (otherwise None).
        """
        if open_fence is None:
            match = self._FENCE_OPEN_RE.match(line)
            if not match:
                return None, None
            fence = match.group("fence")
            info = match.group("info").strip().split(maxsplit=1)
            language = info[0] if info else ""
            if not self._FENCE_LANGUAGE_RE.fullmatch(language):
                language = ""
            return (fence[0], len(fence)), f"```{language}"

        char, length = open_fence
        # A closing fence uses the same character, is at least as long as the
        # opening fence, and has no info string.
        if re.match(r"^ {0,3}" + re.escape(char) + "{" + str(length) + r",}[ \t]*$", line):
            return None, "```"
        return open_fence, None

    def _convert_line(self, line: str) -> str:
        """
        Convert a single line of Markdown.

        Args:
            line (str): A single line of Markdown text.

        Returns:
            str: The converted line in Slack's mrkdwn format.
        """
        if line.startswith("%%TABLE_PLACEHOLDER_") and line.endswith("%%"):
            return line

        self.code_fence, fence_line = self._update_code_fence(self.code_fence, line)
        self.in_code_block = self.code_fence is not None
        if fence_line is not None:
            return fence_line

        if self.in_code_block:
            return self._BACKTICK_RUN_RE.sub(lambda m: "\u200b".join(m.group(0)), line)

        line, code_spans = self._protect_code_spans(line)
        line = self._protect_link_urls(line, code_spans)
        line = self._protect_bare_urls(line, code_spans)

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
