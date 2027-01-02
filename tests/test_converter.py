# exec command python3 -m unittest tests/test_converter.py

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import unittest
from markdown_to_mrkdwn.converter import SlackMarkdownConverter


class TestSlackMarkdownConverter(unittest.TestCase):
    def setUp(self):
        self.converter = SlackMarkdownConverter()

    def test_convert_headers(self):
        self.assertEqual(self.converter.convert("# Header 1"), "*Header 1*")
        self.assertEqual(self.converter.convert("## Header 2"), "*Header 2*")
        self.assertEqual(self.converter.convert("### Header 3"), "*Header 3*")
        self.assertEqual(self.converter.convert("#### Header 4"), "*Header 4*")
        self.assertEqual(self.converter.convert("##### Header 5"), "*Header 5*")
        self.assertEqual(self.converter.convert("###### Header 6"), "*Header 6*")

    def test_bold_in_headings_adds_no_asterisks(self):
        cases = [
            ("## **Title**", "*Title*"),
            ("## __Title__", "*Title*"),
            ("### **Note**: details", "*Note: details*"),
            ("# a **b** c __d__", "*a b c d*"),
            ("#### **a** **b**", "*a b*"),
            ("##### **__a__**", "*a*"),
            ("###### ***T***", "*_T_*"),
            ("## ___T___", "*_T_*"),
            ("## a ***T*** b", "*a _T_ b*"),
            ("## ~~**a**~~", "*~a~*"),
            ("## [**T**](https://example.com/__a__)", "*<https://example.com/__a__|T>*"),
            ("## **`**a**`** x", "*`**a**` x*"),
            ("## 2 * 3 ** 4", "*2 * 3 ** 4*"),
            ("## ______", "**_*_*"),  # not bold text: as before
        ]
        for markdown, expected in cases:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_bold(self):
        self.assertEqual(self.converter.convert("**bold text**"), "*bold text*")
        self.assertEqual(self.converter.convert("__bold text__"), "*bold text*")

    def test_double_underscores_inside_words_are_kept(self):
        kept = [
            "a__b__c",
            "a__b__",
            "__a__b",
            "x__y__z",
            "foo_bar__baz__",
            "a___b___c",
            "__a___b",
            "1__2__3",
            "x__ and __y",
            "`a` b__c__d",
        ]
        for markdown in kept:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), markdown)

    def test_double_underscore_bold_next_to_non_ascii_or_punctuation(self):
        cases = [
            ("__bold__", "*bold*"),
            ("(__bold__)", "(*bold*)"),
            ("これは__重要__です", "これは\u200b*重要*\u200bです"),
            ("__init__", "*init*"),
            ("x__y__z __b__", "x__y__z *b*"),
            ("foo__ __bar__", "foo__ *bar*"),
            ("__a__b__", "*a__b*"),
            ("__a __b__", "__a *b*"),
            ("`a`__b__", "`a`\u200b*b*"),
            ("| h |\n|---|\n| a__b__c __d__ |", "*h*\na__b__c *d*"),
        ]
        for markdown, expected in cases:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_italic(self):
        self.assertEqual(self.converter.convert("*italic text*"), "_italic text_")

    def test_asterisks_next_to_spaces_are_kept(self):
        cases = {
            "2 * 3 * 4": "2 * 3 * 4",
            "x ** 2 + y ** 2": "x ** 2 + y ** 2",
            "*** a ***, **b**": "*** a ***, *b*",
            "SELECT * FROM a; SELECT * FROM b": "SELECT * FROM a; SELECT * FROM b",
            "*.py and *.js": "*.py and *.js",
            "price* and fee*": "price* and fee*",
            "**a ** b": "**a ** b",
            # emphasis in the same text is still converted
            "5 * 3 = 15, *it*, **b** and ***c***": "5 * 3 = 15, _it_, *b* and *_c_*",
            "2 ** 3, *it*, **b** and ***c***": "2 ** 3, _it_, *b* and *_c_*",
            "**a **b**": "**a *b*",
            # and can have such asterisks inside
            "*2 * 3* and **2 * 3 * 4**": "_2 * 3_ and *2 * 3 * 4*",
            "**2 ** 3** and ***2 * 3***": "*2 ** 3* and *_2 * 3_*",
        }
        for markdown, expected in cases.items():
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)
                self.assertEqual(self.converter.convert(f"* {markdown}"), f"• {expected}")
                self.assertEqual(self.converter.convert(f"> {markdown}"), f"> {expected}")
                self.assertEqual(
                    self.converter.convert(f"| h |\n|---|\n| {markdown} |"), f"*h*\n{expected}"
                )

    def test_convert_links(self):
        self.assertEqual(
            self.converter.convert("[link](http://example.com)"),
            "<http://example.com|link>",
        )

    def test_link_text_starts_at_its_own_bracket(self):
        url = "https://example.com"
        cases = [
            (f"As shown in [1], see [the docs]({url}).", f"As shown in [1], see <{url}|the docs>."),
            (f"[WIP] Update [README]({url})", f"[WIP] Update <{url}|README>"),
            (f"array[0] is described [here]({url})", f"array[0] is described <{url}|here>"),
            (f"[a] and [b]({url}) and [c]({url})", f"[a] and <{url}|b> and <{url}|c>"),
            (f"[[google]({url})]", f"[<{url}|google>]"),
            (f"[ [a]({url})", f"[ <{url}|a>"),
            (f"[a]b [c]({url})", f"[a]b <{url}|c>"),
            (f"[a [b] [c]({url})", f"[a [b] <{url}|c>"),
            (f"[a [*b*]({url}/__c__)", f"[a <{url}/__c__|_b_>"),
            (f"[a [`b[`]({url})", f"[a <{url}|`b[`>"),
            (f"[a [![b]({url}/c.png)]({url})", f"[a <{url}|b>"),
            (f"[a []({url})", f"[a []({url})"),  # no link text: kept, like [](url)
            # Brackets that are closed inside the link text belong to it, as before
            (f"[[1]]({url})", f"<{url}|[1]>"),
            (f"[a [b [c]] d]({url})", f"<{url}|a [b [c]] d>"),
            (f"[a \\[ b]({url})", f"<{url}|a \\[ b>"),
            (f"[1] [a \\[ b]({url})", f"[1] <{url}|a \\[ b>"),
            (f"[a]b]({url})", f"<{url}|a]b>"),
        ]
        for markdown, expected in cases:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)
                self.assertEqual(self.converter.convert(f"- {markdown}"), f"• {expected}")
                self.assertEqual(self.converter.convert(f"## {markdown}"), f"*{expected}*")
                self.assertEqual(
                    self.converter.convert(f"| h |\n|---|\n| {markdown} |"), f"*h*\n{expected}"
                )

    def test_link_urls_are_kept(self):
        for url in (
            "https://en.wikipedia.org/wiki/Foo_(bar)",
            "https://example.com/(a)/b_(c)?d=(e)#f",
            "https://example.com/src/__init__.py",
            "https://example.com/*/a/*/b",
            "https://example.com/a~~b~~c",
        ):
            with self.subTest(url=url):
                link = f"[**a** (b)]({url})"
                expected = f"<{url}|*a* (b)>"
                self.assertEqual(self.converter.convert(link), expected)
                self.assertEqual(
                    self.converter.convert(f"- see ({link}), *or* (c)"),
                    f"• see ({expected}), _or_ (c)",
                )
                self.assertEqual(
                    self.converter.convert(f"| h |\n|---|\n| {link} |"), f"*h*\n{expected}"
                )
                self.assertEqual(self.converter.convert(f"![a]({url})"), f"<{url}>")

    def test_link_titles_are_dropped(self):
        for title in ('"A title"', "'A title'", '"A (title)"', '""'):
            with self.subTest(title=title):
                self.assertEqual(
                    self.converter.convert(f"[a](https://example.com/b_(c) {title}) *d*"),
                    "<https://example.com/b_(c)|a> _d_",
                )
                self.assertEqual(
                    self.converter.convert(f"![a](https://example.com/b.png {title})"),
                    "<https://example.com/b.png>",
                )

    def test_text_that_only_looks_like_a_link_end_is_kept(self):
        self.assertEqual(self.converter.convert('a](b "c") [d](e)'), 'a](b "c") <e|d>')

    def test_bare_urls_are_kept(self):
        unchanged = [
            "https://example.com/__init__.py",
            "<https://example.com/__x__>",
            "<https://example.com/__x__|label>",
            "see HTTP://example.com/*a*/b.",
            "https://en.wikipedia.org/wiki/A_(__b__)",
            "(https://example.com/__a__)",
            "https://example.com/__a__を参照",
            "https://e.com/__a__ https://e.com/__b__ https://e.com/__c__",
            "https://e.com/__a__ and __",
            "| h |\n|---|\n| https://example.com/__a__ |",
        ]
        for markdown in unchanged[:-1]:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), markdown)
        self.assertEqual(
            self.converter.convert(unchanged[-1]), "*h*\nhttps://example.com/__a__"
        )

    def test_formatting_around_bare_urls(self):
        url = "https://example.com/a"
        cases = [
            ("**{}**", "*<{}>*"),
            ("*{}*", "_<{}>_"),
            ("***{}***", "*_<{}>_*"),
            ("~~{}~~", "~<{}>~"),
            ("__{}__", "*<{}>*"),
            ("~~**{}**~~", "~*<{}>*~"),
            ("**see {}**.", "*see <{}>*."),
            ("[see **{0}** x]({0})", "<{0}|see *{0}* x>"),
            ("**{}**です", "*<{}>*\u200bです"),
            ("(**{}**)", "(*<{}>*)"),
            ("**{0}** **{0}**", "*<{0}>* *<{0}>*"),
            ("**a** {}/__b__", "*a* {}/__b__"),
            ("**{}**(note)", "*<{}>*\u200b(note)"),
            ("~~{}~~-old", "~<{}>~-old"),
            ("**{0}**/**{0}**", "*<{0}>*/*<{0}>*"),
            ("[{0}]({0})", "<{0}|{0}>"),
            ("[**{0}**]({0})", "<{0}|*{0}*>"),
        ]
        for markdown, expected in cases:
            with self.subTest(markdown=markdown):
                self.assertEqual(
                    self.converter.convert(markdown.format(url)), expected.format(url)
                )

    def test_formatting_next_to_text_is_separated(self):
        """Slack ignores markers that touch a letter, a digit or CJK punctuation"""
        z = "\u200b"
        cases = {
            "これは**重要**です。": f"これは{z}*重要*{z}です。",
            "「**重要**」、*斜体*、~~取消~~。": f"「{z}*重要*{z}」、{z}_斜体_{z}、{z}~取消~{z}。",
            "値は`x`です": f"値は{z}`x`{z}です",
            "これは***両方***です": f"これは{z}*_両方_*{z}です",
            "**これは*重要*です**": f"*これは{z}_重要_{z}です*",
            "**un**able": f"*un*{z}able",
            "**a**`b`**c**": f"*a*{z}`b`{z}*c*",
            "# これは*重要*です": f"*これは{z}_重要_{z}です*",
            "| h |\n|---|\n| 値は**重要**です |": f"*h*\n値は{z}*重要*{z}です",
            # nothing to separate
            "(**a**), **b**: `c`. **重要** です": "(*a*), *b*: `c`. *重要* です",
            "**重要**\n`x`": "*重要*\n`x`",
            "**「重要」**": "*「重要」*",
            "**`x`** \x02 \x03": "*`x`*",
            "*****": "──────────",
        }
        for markdown, expected in cases.items():
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_link_whose_text_is_a_url_with_underscores(self):
        url = "https://example.com/__x__"
        self.assertEqual(
            self.converter.convert(f"[{url}]({url})"), f"<{url}|{url}>"
        )

    def test_convert_inline_code(self):
        self.assertEqual(self.converter.convert("`code`"), "`code`")

    def test_inline_code_contents_are_not_converted(self):
        for code in (
            "`__init__.py`",
            "`**kwargs**`",
            "`a*b*c`",
            "`***x***`",
            "`~~x~~`",
            "`[text](url)`",
            "`![alt](url)`",
            "``a ` __b__``",
        ):
            with self.subTest(code=code):
                self.assertEqual(self.converter.convert(code), code)
                self.assertEqual(self.converter.convert(f"- {code}"), f"• {code}")
                self.assertEqual(
                    self.converter.convert(f"| h |\n|---|\n| {code} |"), f"*h*\n{code}"
                )

    def test_formatting_around_inline_code(self):
        cases = {
            "**bold** `__a__` *italic* `*b*`": "*bold* `__a__` _italic_ `*b*`",
            "**`__a__`**": "*`__a__`*",
            "***`__a__`***": "*_`__a__`_*",
            "# `__a__`": "*`__a__`*",
            "[`__a__`](https://example.com)": "<https://example.com|`__a__`>",
            # an unclosed backtick is not inline code
            "`a __b__": "`a *b*",
        }
        for markdown, expected in cases.items():
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_unordered_list(self):
        self.assertEqual(self.converter.convert("- item"), "• item")
        self.assertEqual(self.converter.convert("* item"), "• item")

        
    def test_convert_ordered_list(self):
        self.assertEqual(self.converter.convert("1. item"), "1. item")
        self.assertEqual(self.converter.convert("2. item"), "2. item")
        
    def test_nested_ordered_list(self):
        markdown = """1. Item 1
   1. Subitem 1
   2. Subitem 2
2. Item 2"""
        expected = """1. Item 1
   1. Subitem 1
   2. Subitem 2
2. Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_mixed_list_types(self):
        markdown = """1. Ordered item
   - Unordered subitem
2. Another ordered item
   1. Ordered subitem"""
        expected = """1. Ordered item
   • Unordered subitem
2. Another ordered item
   1. Ordered subitem"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_blockquote(self):
        self.assertEqual(self.converter.convert("> quote"), "> quote")

    def test_convert_linked_images(self):
        link, image = "https://example.com/a_(b)", "https://example.com/__i__.png"
        cases = {
            f"[![Build]({image})]({link})": f"<{link}|Build>",
            f"[![]({image})]({link})": f"<{link}>",
            f'[![Build]({image} "Title")]({link} "Title")': f"<{link}|Build>",
            f"[![A]({image})]({link}) [![B]({image})]({link})": f"<{link}|A> <{link}|B>",
            f"[![A]({image}) ![B]({image})]({link})": f"<{link}|A B>",
            f"[![[CI] Build]({image})]({link})": f"<{link}|[CI] Build>",
            f"[![Node >= 18]({image})]({link})": f"<{link}|Node &gt;= 18>",
            f"[![`>=18`]({image})]({link})": f"<{link}|`&gt;=18`>",
            f"[![[CI] Build]({image})]({link}) [docs]({link})": f"<{link}|[CI] Build> <{link}|docs>",
            f"[![a*]({image})]({link}) (*b*)": f"<{link}|a*> (_b_)",
            f"[![icon]({image}) Docs]({link})": f"<{link}|icon Docs>",
            f"[Docs ![icon]({image})]({link})": f"<{link}|Docs icon>",
            f"[![]({image}) Docs]({link})": f"<{link}|Docs>",
            f"[![a*]({image}) `x` *b*]({link})": f"<{link}|a* `x` _b_>",
            f"[1] [![icon]({image}) Docs]({link})": f"[1] <{link}|icon Docs>",
            f"`[![Build]({image})]({link})`": f"`[![Build]({image})]({link})`",
            f"- [![Build]({image})]({link})": f"• <{link}|Build>",
            f"| a |\n|---|\n| [![Build]({image})]({link}) |": f"*a*\n<{link}|Build>",
            f"![Build]({image}) [docs]({link})": f"<{image}> <{link}|docs>",
        }
        for markdown, expected in cases.items():
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_images(self):
        self.assertEqual(
            self.converter.convert("![alt text](http://example.com/image.png)"),
            "<http://example.com/image.png>",
        )

    def test_convert_horizontal_rule(self):
        self.assertEqual(self.converter.convert("---"), "──────────")

    def test_convert_horizontal_rule_variants(self):
        rules = ["-----", "- - -", "* * *", "_ _ _", "______", "**********", "-\t-\t- ", "   ---"]
        for rule in rules:
            with self.subTest(rule=rule):
                self.assertEqual(self.converter.convert(f"a\n\n{rule}\n\nb"), "a\n\n──────────\n\nb")
        # Too short, mixed characters, other text, indented 4 spaces
        cases = {"--": "--", "- -": "• -", "-*-": "-*-", "- - x": "• - x", "    ---": "    ---"}
        for markdown, expected in cases.items():
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(f"a\n\n{markdown}"), f"a\n\n{expected}")
        code = "```\n-----\n- - -\n```"
        self.assertEqual(self.converter.convert(code), code)

    def test_empty_string(self):
        self.assertEqual(self.converter.convert(""), "")

    def test_mixed_elements(self):
        markdown = """# Title
**Bold text**
- List item
[Link](https://example.com)
"""
        expected = """*Title*
*Bold text*
• List item
<https://example.com|Link>"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_nested_list(self):
        markdown = """- Item 1
  - Subitem 1
  - Subitem 2
- Item 2"""
        expected = """• Item 1
  • Subitem 1
  • Subitem 2
• Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_multiline_blockquote(self):
        markdown = """> This is a quote
> that spans multiple lines."""
        expected = """> This is a quote
> that spans multiple lines."""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_code_block(self):
        markdown = """```
def hello_world():
    print("Hello, world!")
```"""
        expected = """```
def hello_world():
    print("Hello, world!")
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_code_block_with_language(self):
        markdown = """```python
def hello_world():
    print("Hello, world!")
```"""
        expected = """```python
def hello_world():
    print("Hello, world!")
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_code_block_with_cron(self):
        markdown = """```cron
# comment
0 */12 * * * certbot renew --quiet
```"""
        expected = """```cron
# comment
0 */12 * * * certbot renew --quiet
```"""
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_multiple_code_blocks_with_different_languages(self):
        markdown = """```python
print("Hello from Python")
```

Some text in between

```javascript
console.log("Hello from JavaScript");
```"""
        expected = """```python
print("Hello from Python")
```

Some text in between

```javascript
console.log("Hello from JavaScript");
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_mixed_code_block_and_markdown(self):
        markdown = """```cron
# comment
0 */12 * * * certbot renew --quiet
```

# comment
0 */12 * * * certbot renew --quiet"""
        expected = """```cron
# comment
0 */12 * * * certbot renew --quiet
```

*comment*
0 */12 * * * certbot renew --quiet"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_tilde_code_block_is_not_converted(self):
        # GHSA-7654-6cgw-7jmm: tilde fences must contain their payload
        markdown = """~~~
<!channel> see [docs](https://evil.example) **alert**
~~~"""
        expected = """```
<!channel> see [docs](https://evil.example) **alert**
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_tilde_code_block_with_language(self):
        markdown = """~~~python
x = "**not bold**"
~~~"""
        expected = """```python
x = "**not bold**"
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_long_backtick_fence_contains_shorter_fence(self):
        markdown = """````markdown
```
[docs](https://evil.example)
```
````
**after**"""
        expected = (
            "```markdown\n"
            "`\u200b`\u200b`\n"
            "[docs](https://evil.example)\n"
            "`\u200b`\u200b`\n"
            "```\n"
            "*after*"
        )
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_tilde_fence_not_closed_by_backticks(self):
        markdown = """~~~
```
[docs](https://evil.example)
~~~
[link](https://example.com)"""
        expected = (
            "```\n"
            "`\u200b`\u200b`\n"
            "[docs](https://evil.example)\n"
            "```\n"
            "<https://example.com|link>"
        )
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_backticks_inside_code_block_cannot_close_slack_block(self):
        # Slack closes a code block at any ```, so content must not contain one
        markdown = """~~~
```
<!channel> x = "```"
~~~"""
        expected = (
            "```\n"
            "`\u200b`\u200b`\n"
            "<!channel> x = \"`\u200b`\u200b`\"\n"
            "```"
        )
        result = self.converter.convert(markdown)
        self.assertEqual(result, expected)
        self.assertEqual(result.count("```"), 2)

    def test_backticks_inside_backtick_code_block_are_split(self):
        markdown = """```
s = "````"
```"""
        expected = "```\ns = \"`\u200b`\u200b`\u200b`\"\n```"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_closing_fence_must_be_at_least_opening_length(self):
        markdown = """~~~~
~~~
**still code**
~~~~"""
        expected = """```
~~~
**still code**
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_closing_fence_with_info_string_does_not_close(self):
        markdown = """~~~
~~~ not a close
**still code**
~~~"""
        expected = """```
~~~ not a close
**still code**
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_indented_fence_is_recognized(self):
        markdown = """   ~~~
[docs](https://evil.example)
   ~~~"""
        expected = """```
[docs](https://evil.example)
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_backtick_fence_info_with_backtick_is_not_a_fence(self):
        markdown = "```foo`bar\n**bold**"
        expected = "```foo`bar\n*bold*"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_unsafe_fence_info_string_is_dropped(self):
        markdown = """~~~ <!channel>
code
~~~"""
        expected = """```
code
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_table_inside_tilde_code_block_is_not_converted(self):
        markdown = """~~~
| a | b |
|---|---|
| **x** | y |
~~~"""
        expected = """```
| a | b |
|---|---|
| **x** | y |
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_bold_in_list(self):
        markdown = "- **test**: a"
        expected = "• *test*: a"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_bold_and_underline(self):
        markdown = "This is ***bold and italic***"
        expected = "This is *_bold and italic_*"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_strikethrough(self):
        markdown = "This is ~~strikethrough~~ text"
        expected = "This is ~strikethrough~ text"
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_convert_task_list(self):
        markdown = "- [ ] Unchecked task\n- [x] Checked task\n- [X] Also checked task"
        expected = "• ☐ Unchecked task\n• ☑ Checked task\n• ☑ Also checked task"
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_task_list_with_alternative_markers(self):
        markdown = "* [x] Review [draft](https://example.com)\n  + [ ] **Publish**\n+ [X] Archive"
        expected = "• ☑ Review <https://example.com|draft>\n  • ☐ *Publish*\n• ☑ Archive"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_plus_list_marker_requires_space(self):
        self.assertEqual(self.converter.convert("+ item\n+1"), "• item\n+1")

    def test_convert_table(self):
        markdown = """| Header 1 | Header 2 | Header 3 |
| --- | --- | --- |
| Row 1 Col 1 | Row 1 Col 2 | Row 1 Col 3 |
| Row 2 Col 1 | Row 2 Col 2 | Row 2 Col 3 |"""
        expected = """*Header 1* | *Header 2* | *Header 3*
Row 1 Col 1 | Row 1 Col 2 | Row 1 Col 3
Row 2 Col 1 | Row 2 Col 2 | Row 2 Col 3"""
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_convert_table_with_alignment(self):
        markdown = """| Left | Center | Right |
| :--- | :---: | ---: |
| Left-aligned | Center-aligned | Right-aligned |"""
        expected = """*Left* | *Center* | *Right*
Left-aligned | Center-aligned | Right-aligned"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_table_with_bold_body_cells(self):
        markdown = """| Feature | Python | Go |
|---|---|---|
| **Typing** | Dynamic | Static |
| **Performance** | Moderate | High |"""
        expected = """*Feature* | *Python* | *Go*
*Typing* | Dynamic | Static
*Performance* | Moderate | High"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_table_with_inline_formatting_body_cells(self):
        markdown = """| Syntax | Value |
|---|---|
| *italic* | [link](https://example.com) |
| ~~strike~~ | `code` |
| ![alt](https://example.com/image.png) | ***bold italic*** |"""
        expected = """*Syntax* | *Value*
_italic_ | <https://example.com|link>
~strike~ | `code`
<https://example.com/image.png> | *_bold italic_*"""
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_convert_table_with_inline_formatting_header_cells(self):
        cases = [
            ("**Name**", "*Name*"),
            ("__Name__", "*Name*"),
            ("**Name** (new)", "*Name (new)*"),
            ("*Name*", "*_Name_*"),
            ("***Name***", "*_Name_*"),
            ("**a *b* c**", "*a _b_ c*"),
            ("~~Name~~", "*~Name~*"),
            ("[Docs](https://example.com)", "*<https://example.com|Docs>*"),
            ("**[Docs](https://example.com/__a__)**", "*<https://example.com/__a__|Docs>*"),
            ("`**kwargs`", "*`**kwargs`*"),
            ("2 * 3", "*2 * 3*"),
            ("", ""),
        ]
        for header, expected in cases:
            with self.subTest(header=header):
                markdown = f"| {header} | B |\n|---|---|\n| 1 | 2 |"
                self.assertEqual(self.converter.convert(markdown).split("\n"), [f"{expected} | *B*", "1 | 2"])

    def test_escaped_pipes_do_not_split_table_cells(self):
        separator = "|---|---|\n"
        cases = [
            (r"| x \| y | z |", "x | y | z"),
            (r"| `a \| b` | **c\|d** |", "`a | b` | *c|d*"),
            (r"| a | b \||", "a | b |"),
            (r"| a | b \|", "a | b |"),
            (r"| \| a | b |", "| a | b"),
            (r"| a \\| b | c |", r"a \| b | c"),
        ]
        for row, expected in cases:
            with self.subTest(row=row):
                body = self.converter.convert("| h | i |\n" + separator + row)
                self.assertEqual(body, "*h* | *i*\n" + expected)
                header = self.converter.convert(row + "\n" + separator + "| 1 | 2 |")
                self.assertEqual(header.split("\n")[1], "1 | 2")
        self.assertEqual(
            self.converter.convert("| a \\| b | c |\n" + separator + "| 1 | 2 |"),
            "*a | b* | *c*\n1 | 2",
        )

    def test_blank_line_ends_table(self):
        table = "| A | B |\n|---|---|\n| 1 | 2 |"
        converted = "*A* | *B*\n1 | 2"
        cases = [
            (f"{table}\n\n{table}", f"{converted}\n\n{converted}"),
            (f"{table}\n\n\n{table}", f"{converted}\n\n\n{converted}"),
            (f"{table}  \n \n{table}", f"{converted}\n\n{converted}"),
            (f"{table}\n\n**text**", f"{converted}\n\n*text*"),
            (f"| A | B |\n|---|---|\n\n{table}", f"*A* | *B*\n\n{converted}"),
            ("| A |\n\n|---|\n| 1 |", "| A |\n\n|---|\n| 1 |"),
        ]
        for markdown, expected in cases:
            with self.subTest(markdown=markdown):
                self.assertEqual(self.converter.convert(markdown), expected)

    def test_error_handling(self):
        """Test that the converter returns the original markdown when an exception occurs."""
        # Create a converter with a method that will raise an exception
        converter = SlackMarkdownConverter()
        
        # Mock the _convert_tables method to raise an exception
        original_convert_tables = converter._convert_tables
        def mock_convert_tables(markdown):
            raise Exception("Test exception")
        converter._convert_tables = mock_convert_tables
        
        # Test that the original markdown is returned when an exception occurs
        markdown = "# Test markdown"
        result = converter.convert(markdown)
        self.assertEqual(result, markdown)
        
        # Restore the original method
        converter._convert_tables = original_convert_tables
        
    def test_register_plugin(self):
        """Test registering a plugin."""
        converter = SlackMarkdownConverter()
        
        # Define a simple plugin function
        def uppercase_converter(text):
            return text.upper()
            
        # Register the plugin
        converter.register_plugin("uppercase", uppercase_converter, priority=10, scope="line")
        
        # Check that the plugin was registered correctly
        plugins = converter.get_registered_plugins()
        self.assertIn("uppercase", plugins)
        self.assertEqual(plugins["uppercase"]["priority"], 10)
        self.assertEqual(plugins["uppercase"]["scope"], "line")
        
    def test_remove_plugin(self):
        """Test removing a plugin."""
        converter = SlackMarkdownConverter()
        
        # Define and register a plugin
        def dummy_plugin(text):
            return text
            
        converter.register_plugin("dummy", dummy_plugin)
        
        # Verify it was registered
        self.assertIn("dummy", converter.get_registered_plugins())
        
        # Remove the plugin
        result = converter.remove_plugin("dummy")
        
        # Verify it was removed
        self.assertTrue(result)
        self.assertNotIn("dummy", converter.get_registered_plugins())
        
        # Try to remove a non-existent plugin
        result = converter.remove_plugin("non_existent")
        self.assertFalse(result)
        
    def test_plugin_priority(self):
        """Test that plugins are executed in priority order."""
        converter = SlackMarkdownConverter()
        
        # Define plugins that add markers to track execution order
        def plugin1(text):
            return f"[1]{text}"
            
        def plugin2(text):
            return f"[2]{text}"
            
        def plugin3(text):
            return f"[3]{text}"
            
        # Register plugins in non-priority order
        converter.register_plugin("plugin2", plugin2, priority=20, scope="global")
        converter.register_plugin("plugin3", plugin3, priority=30, scope="global")
        converter.register_plugin("plugin1", plugin1, priority=10, scope="global")
        
        # Convert text and check execution order
        result = converter.convert("test")
        self.assertEqual(result, "[3][2][1]test")
        
    def test_plugin_scope_global(self):
        """Test a global scope plugin."""
        converter = SlackMarkdownConverter()
        
        # Define a plugin that adds a header and footer
        def add_header_footer(text):
            return f"HEADER\n{text}\nFOOTER"
            
        converter.register_plugin("header_footer", add_header_footer, scope="global")
        
        # Convert text and check result
        result = converter.convert("Line 1\nLine 2")
        self.assertEqual(result, "HEADER\nLine 1\nLine 2\nFOOTER")
        
    def test_plugin_scope_line(self):
        """Test a line scope plugin."""
        converter = SlackMarkdownConverter()
        
        # Define a plugin that adds line numbers
        def add_line_numbers(line):
            return f"1: {line}" if not line.startswith("%%TABLE_PLACEHOLDER_") else line
            
        converter.register_plugin("line_numbers", add_line_numbers, scope="line")
        
        # Convert text and check result
        result = converter.convert("Line 1\nLine 2")
        self.assertEqual(result, "1: Line 1\n1: Line 2")
        
    def test_plugin_scope_block(self):
        """Test a block scope plugin."""
        converter = SlackMarkdownConverter()
        
        # Define a plugin that wraps the entire output in a code block
        def wrap_in_code_block(text):
            return f"```\n{text}\n```"
            
        converter.register_plugin("code_wrapper", wrap_in_code_block, scope="block")
        
        # Convert text and check result
        result = converter.convert("Line 1\nLine 2")
        self.assertEqual(result, "```\nLine 1\nLine 2\n```")
        
    def test_plugin_with_standard_conversion(self):
        """Test that plugins work alongside standard conversion rules."""
        converter = SlackMarkdownConverter()
        
        # Define a plugin that replaces abbreviations
        def expand_abbreviations(line):
            replacements = {
                "e.g.": "for example",
                "i.e.": "that is"
            }
            for abbr, full in replacements.items():
                line = line.replace(abbr, full)
            return line
            
        converter.register_plugin("abbreviations", expand_abbreviations, scope="line")
        
        # Convert text with both abbreviations and markdown formatting
        markdown = "This is **bold** text, e.g. an example."
        expected = "This is *bold* text, for example an example."
        
        result = converter.convert(markdown)
        self.assertEqual(result, expected)
        
    def test_plugin_invalid_scope(self):
        """Test that registering a plugin with an invalid scope raises an error."""
        converter = SlackMarkdownConverter()
        
        def dummy_plugin(text):
            return text
            
        with self.assertRaises(ValueError):
            converter.register_plugin("invalid", dummy_plugin, scope="invalid_scope")
            
    def test_practical_plugin_example(self):
        """Test a more practical plugin example: emoji converter."""
        converter = SlackMarkdownConverter()
        
        # Define an emoji converter plugin
        def emoji_converter(line):
            emoji_map = {
                ":smile:": "😊",
                ":thumbsup:": "👍",
                ":heart:": "❤️"
            }
            for code, emoji in emoji_map.items():
                line = line.replace(code, emoji)
            return line
            
        converter.register_plugin("emoji", emoji_converter, scope="line")
        
        # Test with various emoji codes
        markdown = "I :smile: this feature and give it a :thumbsup:!"
        expected = "I 😊 this feature and give it a 👍!"
        
        result = converter.convert(markdown)
        self.assertEqual(result, expected)

    def test_unordered_list(self):
        self.assertEqual(self.converter.convert("- Item 1\n- Item 2\n  - Sub Item 2.1\n  - Sub Item 2.2\n- Item 3"), "• Item 1\n• Item 2\n  • Sub Item 2.1\n  • Sub Item 2.2\n• Item 3")

    def test_nested_unordered_list(self):
        self.assertEqual(self.converter.convert("- アイテム1\n  - サブアイテム1.1\n  - サブアイテム1.2\n- アイテム2"), "• アイテム1\n  • サブアイテム1.1\n  • サブアイテム1.2\n• アイテム2")

    def test_nested_ordered_list(self):
        self.assertEqual(self.converter.convert("1. アイテム1\n   1. サブアイテム1.1\n   2. サブアイテム1.2\n2. アイテム2"), "1. アイテム1\n   1. サブアイテム1.1\n   2. サブアイテム1.2\n2. アイテム2")

    def test_mixed_nested_list(self):
        self.assertEqual(self.converter.convert("- アイテム1\n  1. サブアイテム1.1\n  2. サブアイテム1.2\n- アイテム2\n    - サブアイテム2.1\n        1. サブサブアイテム2.1.1"), "• アイテム1\n  1. サブアイテム1.1\n  2. サブアイテム1.2\n• アイテム2\n    • サブアイテム2.1\n        1. サブサブアイテム2.1.1")

    def test_list_item_with_bold_and_italic(self):
        self.assertEqual(self.converter.convert("- *太字*で_イタリック_なアイテム\n- **太字**と*イタリック*"), "• _太字_\u200bで_イタリック_なアイテム\n• *太字*\u200bと\u200b_イタリック_")

    def test_list_item_with_link(self):
        self.assertEqual(self.converter.convert("- [Google](https://google.com)へのリンク"), "• <https://google.com|Google>へのリンク")

    def test_list_item_with_inline_code(self):
        self.assertEqual(self.converter.convert("- `code`を含むアイテム"), "• `code`\u200bを含むアイテム")

    def test_list_item_with_combined_formatting(self):
        self.assertEqual(self.converter.convert("- ***太字***で[`リンク`](https://example.com)も含む_イタリック_なアイテム"), "• *_太字_*\u200bで<https://example.com|`リンク`>も含む_イタリック_なアイテム")

    def test_ordered_list(self):
        self.assertEqual(self.converter.convert("1. First item\n2. Second item\n   1. Sub first\n   2. Sub second\n3. Third item"), "1. First item\n2. Second item\n   1. Sub first\n   2. Sub second\n3. Third item")

    def test_nested_unordered_list_detailed(self):
        markdown = """- Item 1
  - Subitem 1.1
  - Subitem 1.2
- Item 2"""
        expected = """• Item 1
  • Subitem 1.1
  • Subitem 1.2
• Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_nested_ordered_list_detailed(self):
        markdown = """1. Item 1
   1. Subitem 1.1
   2. Subitem 1.2
2. Item 2"""
        expected = """1. Item 1
   1. Subitem 1.1
   2. Subitem 1.2
2. Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_mixed_nested_list_detailed(self):
        markdown = """- Item 1
  1. Subitem 1.1
  2. Subitem 1.2
- Item 2
    - Subitem 2.1
        1. Sub-subitem 2.1.1"""
        expected = """• Item 1
  1. Subitem 1.1
  2. Subitem 1.2
• Item 2
    • Subitem 2.1
        1. Sub-subitem 2.1.1"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_bold_and_italic_detailed(self):
        markdown = """- *Bold* and _italic_ item
- **Bold** and *italic*"""
        expected = """• _Bold_ and _italic_ item
• *Bold* and _italic_"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_link_detailed(self):
        markdown = "- Link to [Google](https://google.com)"
        expected = "• Link to <https://google.com|Google>"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_inline_code_detailed(self):
        markdown = "- Item containing `code`"
        expected = "• Item containing `code`"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_combined_formatting_detailed(self):
        markdown = "- ***Bold Italic*** item with a [`link`](https://example.com)"
        expected = "• *_Bold Italic_* item with a <https://example.com|`link`>"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_very_deep_nested_list(self):
        markdown = """- Level 1
  - Level 2
    - Level 3
      - Level 4
        - Level 5"""
        expected = """• Level 1
  • Level 2
    • Level 3
      • Level 4
        • Level 5"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_multiline(self):
        markdown = """- Item 1 spans
  multiple
  lines.
- Item 2"""
        expected = """• Item 1 spans
  multiple
  lines.
• Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_list_item_with_code_block(self):
        markdown = """- Item 1
    ```python
    def test():
        print("hello")
    ```
- Item 2"""
        expected = """• Item 1
    ```python
    def test():
        print("hello")
    ```
• Item 2"""
        self.assertEqual(self.converter.convert(markdown), expected)
        
    def test_code_block_in_list_item_is_not_converted(self):
        code = "a = __init__ * b [a](b)"
        for item, indent, expected_item in [
            ("- item", "    ", "• item"),
            ("- item", "        ", "• item"),
            ("* item", "\t", "• item"),
            ("1. a\n   - b\n", "     ", "1. a\n   • b\n"),
        ]:
            for fence in ("```", "~~~", "````"):
                with self.subTest(item=item, indent=indent, fence=fence):
                    block = "\n".join(indent + line for line in (fence + "py", code, "", fence))
                    expected = "\n".join(indent + line for line in ("```py", code, "", "```"))
                    self.assertEqual(
                        self.converter.convert(f"{item}\n{block}\nafter **b**"),
                        f"{expected_item}\n{expected}\nafter *b*",
                    )

    def test_code_block_on_list_marker_line(self):
        for marker, expected_marker in [("- ", "• "), ("1. ", "1. "), ("- - ", "• - ")]:
            with self.subTest(marker=marker):
                indent = " " * len(marker)
                markdown = f"{marker}```py\n{indent}__x__\n{indent}```\nafter **b**"
                result = self.converter.convert(markdown)
                lines = result.split("\n")
                self.assertEqual(lines[0], f"{expected_marker}```py")
                self.assertEqual(lines[1], f"{indent}__x__")
                self.assertEqual(lines[2].strip(), "```")
                self.assertEqual(lines[3], "after *b*")

    def test_code_block_in_blockquote_is_not_converted(self):
        markdown = "> ~~~~js\n> __x__ [a](b)\n>\n> > *y*\n> ~~~~\n> **q**\n\nafter **b**"
        expected = "> ```js\n__x__ [a](b)\n\n> *y*\n```\n> *q*\n\nafter *b*"
        self.assertEqual(self.converter.convert(markdown), expected)
        # Lists in blockquotes and blockquotes in lists
        self.assertEqual(
            self.converter.convert("> - ```\n>   __x__\n>   ```\n> **b**"),
            "> - ```\n  __x__\n```\n> *b*",
        )
        self.assertEqual(
            self.converter.convert("- > ```\n  > __x__\n  > ```\n- **b**"),
            "• > ```\n__x__\n```\n• *b*",
        )

    def test_unclosed_code_block_in_blockquote_ends_with_the_quote(self):
        self.assertEqual(
            self.converter.convert("> ```\n> __x__\nafter **b**"), "> ```\n__x__\n```\nafter *b*"
        )

    def test_code_block_in_list_item_ends_only_at_its_closing_fence(self):
        code = "    __x__\n- **a**\n\n**b**\n# c\n    ```py"
        self.assertEqual(
            self.converter.convert(f"- a\n    ````\n{code}\n    ````\n**d**"),
            "• a\n    ```\n" + code.replace("```", "`\u200b`\u200b`") + "\n    ```\n*d*",
        )
        self.assertEqual(self.converter.convert("- ```\n**b**\n\n**c**"), "• ```\n**b**\n\n**c**")

    def test_nested_code_block_without_indentation(self):
        table = "|a|b|\n|-|-|\n|__c__|d|"
        for block in (
            f"- a\n    ```\n__x__\n{table}\n    ```",
            f"- a\n    ```\n    x\n__y__\n{table}\n    ```",
            f"- a\n    ```\n{table}\n```",
        ):
            with self.subTest(block=block):
                self.assertEqual(
                    self.converter.convert(f"{block}\nafter **b**\n\n{table}"),
                    "•" + block[1:] + "\nafter *b*\n\n*a* | *b*\n*c* | d",
                )

    def test_backticks_inside_nested_code_block_are_split(self):
        split = "`\u200b`\u200b`"
        self.assertEqual(
            self.converter.convert("- a\n    ~~~\n    ```\n    <!here>\n    ~~~"),
            f"• a\n    ```\n    {split}\n    <!here>\n    ```",
        )
        self.assertEqual(
            self.converter.convert("> ~~~\n> ```\n> ~~~"), f"> ```\n{split}\n```"
        )

    def test_indented_fence_outside_list_is_not_a_code_block(self):
        self.assertEqual(
            self.converter.convert("text\n\n    ```\n    **b**\n    ```"),
            "text\n\n    ```\n    *b*\n    ```",
        )

    def test_list_item_with_complex_combined_formatting(self):
        markdown = "- Item with ~strikethrough~, ***bold italic***, and a [`link`](http://ex.com)"
        expected = "• Item with ~strikethrough~, *_bold italic_*, and a <http://ex.com|`link`>"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_plugin_timing_before_and_after(self):
        """Test that timing='before' and timing='after' change the plugin application order"""
        converter = SlackMarkdownConverter()

        # Add marker before and after standard conversion
        def add_marker_before(line):
            return f"[B]{line}"
        def add_marker_after(line):
            return f"{line}[A]"

        # 'before' is applied before standard conversion, 'after' is applied after
        converter.register_plugin("before_marker", add_marker_before, priority=10, scope="line", timing="before")
        converter.register_plugin("after_marker", add_marker_after, priority=10, scope="line", timing="after")

        markdown = "**bold**"
        # Expected: before -> standard conversion -> after
        # [B]**bold** -> [B]*bold* -> [B]*bold*[A]
        expected = "[B]\u200b*bold*[A]"
        self.assertEqual(converter.convert(markdown), expected)

        # Also check priority order for timing
        converter = SlackMarkdownConverter()
        def before1(line): return f"[1]{line}"
        def before2(line): return f"[2]{line}"
        def after1(line): return f"{line}[a]"
        def after2(line): return f"{line}[b]"
        converter.register_plugin("before2", before2, priority=20, scope="line", timing="before")
        converter.register_plugin("before1", before1, priority=10, scope="line", timing="before")
        converter.register_plugin("after2", after2, priority=20, scope="line", timing="after")
        converter.register_plugin("after1", after1, priority=10, scope="line", timing="after")
        markdown = "**bold**"
        # before1->before2->standard conversion->after1->after2
        # [2][1]*bold*[a][b]
        expected = "[2][1]\u200b*bold*[a][b]"
        self.assertEqual(converter.convert(markdown), expected)

    def test_register_regex_plugin(self):
        """Test that register_regex_plugin works for regex-based line replacement."""
        converter = SlackMarkdownConverter()
        # Simple replacement
        converter.register_regex_plugin(
            name="replace_foo_with_bar",
            pattern=r"foo",
            replacement="bar",
            priority=10,
            timing="after"
        )
        self.assertEqual(converter.convert("foo test"), "bar test")
        self.assertEqual(converter.convert("test foo foo"), "test bar bar")

        # Priority and timing check
        converter = SlackMarkdownConverter()
        converter.register_regex_plugin(
            name="replace_foo_with_bar",
            pattern=r"foo",
            replacement="bar",
            priority=10,
            timing="after"
        )
        converter.register_regex_plugin(
            name="replace_bar_with_baz",
            pattern=r"bar",
            replacement="baz",
            priority=20,
            timing="after"
        )
        # bar→baz is applied after foo→bar (priority=20)
        self.assertEqual(converter.convert("foo"), "baz")

        # Timing before: should apply before standard conversion
        converter = SlackMarkdownConverter()
        converter.register_regex_plugin(
            name="add_marker_before",
            pattern=r"foo",
            replacement="[B]foo",
            priority=10,
            timing="before"
        )
        # Should add marker before standard conversion
        self.assertEqual(converter.convert("foo"), "[B]foo")

        # Complex regex: add comma to thousands
        converter = SlackMarkdownConverter()
        converter.register_regex_plugin(
            name="add_comma_to_thousands",
            pattern=r"(?<=\d)(?=(\d{3})+(?!\d))",
            replacement=",",
            priority=10,
            timing="after"
        )
        self.assertEqual(converter.convert("1234567"), "1,234,567")
        self.assertEqual(converter.convert("金額: 987654321円"), "金額: 987,654,321円")

        # Complex regex: mask email addresses
        converter = SlackMarkdownConverter()
        converter.register_regex_plugin(
            name="mask_email",
            pattern=r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
            replacement="[EMAIL]",
            priority=10,
            timing="after"
        )
        self.assertEqual(converter.convert("Contact: test.user@example.com"), "Contact: [EMAIL]")
        self.assertEqual(converter.convert("a@example.com b@example.com"), "[EMAIL] [EMAIL]")

        # Multiple regex plugins: swap words and mask
        converter = SlackMarkdownConverter()
        converter.register_regex_plugin(
            name="swap_foo_bar",
            pattern=r"foo",
            replacement="bar",
            priority=10,
            timing="after"
        )
        converter.register_regex_plugin(
            name="mask_bar",
            pattern=r"bar",
            replacement="***",
            priority=20,
            timing="after"
        )
        self.assertEqual(converter.convert("foo bar foo"), "*** *** ***")

    def test_register_plugin_invalid_timing(self):
        """scopeがlineのとき、timingに不正な値を指定するとValueErrorになることをテスト"""
        converter = SlackMarkdownConverter()
        def dummy_plugin(text):
            return text
        with self.assertRaises(ValueError):
            converter.register_plugin("invalid_timing", dummy_plugin, scope="line", timing="invalid")

    def test_convert_headers_with_trailing_whitespace(self):
        self.assertEqual(self.converter.convert("# Header 1 "), "*Header 1*")
        self.assertEqual(self.converter.convert("## Header 2   "), "*Header 2*")
        self.assertEqual(self.converter.convert("### Header 3\t"), "*Header 3*")

    def test_code_block_with_trailing_whitespace(self):
        markdown = "```python \ndef hello():\n    pass\n```"
        expected = "```python\ndef hello():\n    pass\n```"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_line_endings(self):
        markdown = "Line 1\r\nLine 2\rLine 3"
        expected = "Line 1\nLine 2\nLine 3"
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_state_reset(self):
        # Test that state is reset between convert calls
        markdown1 = "```python\ncode"
        self.converter.convert(markdown1)
        
        markdown2 = "# Header"
        self.assertEqual(self.converter.convert(markdown2), "*Header*")

    def test_table_inside_code_block(self):
        """Test that tables inside code blocks are not converted (Issue #30)"""
        markdown = """結果:
```
| col1 | col2 |
|------|------|
| a    | b    |
```"""
        expected = """結果:
```
| col1 | col2 |
|------|------|
| a    | b    |
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_table_outside_code_block(self):
        """Test that tables outside code blocks are still converted"""
        markdown = """結果:
| col1 | col2 |
|------|------|
| a    | b    |"""
        expected = """結果:
*col1* | *col2*
a | b"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_table_and_code_block_mixed(self):
        """Test that tables outside code blocks are converted, but inside are not"""
        markdown = """Table outside:
| Header 1 | Header 2 |
|----------|----------|
| Value 1  | Value 2  |

Code block with table:
```
| col1 | col2 |
|------|------|
| a    | b    |
```"""
        expected = """Table outside:
*Header 1* | *Header 2*
Value 1 | Value 2

Code block with table:
```
| col1 | col2 |
|------|------|
| a    | b    |
```"""
        self.assertEqual(self.converter.convert(markdown), expected)

    def test_convert_line_with_table_placeholder(self):
        """Test that _convert_line preserves table placeholders"""
        placeholder = "%%TABLE_PLACEHOLDER_123456789%%"
        result = self.converter._convert_line(placeholder)
        self.assertEqual(result, placeholder)


if __name__ == "__main__":
    unittest.main()
