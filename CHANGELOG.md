# Changelog



## [Unreleased]

## [0.5.1] - 2027-01-02
### Fixed
- Fixed horizontal rules with more than three characters or with spaces between them not being converted, e.g. `-----` was left as it is and `- - -` became `• - -` [#71](https://github.com/fla9ua/markdown_to_mrkdwn/pull/71)
- Fixed links around an image, such as badges, becoming a link inside a link, e.g. `[![Build](https://example.com/b.png)](https://example.com)` became `<https://example.com|<https://example.com/b.png>>`. The label is now the image's alt text, also when the link contains other text, e.g. `[![icon](https://example.com/i.png) Docs](https://example.com)` [#67](https://github.com/fla9ua/markdown_to_mrkdwn/pull/67) [#68](https://github.com/fla9ua/markdown_to_mrkdwn/pull/68)
- Fixed links taking in the text from an earlier `[` on the same line, e.g. `[1] see [docs](https://example.com)` became `<https://example.com|1] see [docs>` and `[[docs](https://example.com)]` became `<https://example.com|[docs>]` [#66](https://github.com/fla9ua/markdown_to_mrkdwn/pull/66)
- Fixed a table right after another table and a blank line being converted as more rows of the first one, and the blank line after a table being dropped [#70](https://github.com/fla9ua/markdown_to_mrkdwn/pull/70)
- Fixed Markdown in table headers not being converted, e.g. `| **Name** |` became `***Name***`, and empty headers becoming `**` [#69](https://github.com/fla9ua/markdown_to_mrkdwn/pull/69)

### Changed
- The blank line after a table is now kept [#70](https://github.com/fla9ua/markdown_to_mrkdwn/pull/70)
- A line such as `-----` right under text is now converted to a horizontal line, like `---` [#71](https://github.com/fla9ua/markdown_to_mrkdwn/pull/71)

## [0.5.0] - 2026-12-31
### Fixed
- Fixed asterisks next to spaces being converted as emphasis, e.g. `2 * 3 * 4` became `2 _ 3 _ 4` and `x ** 2 + y ** 2` became `x * 2 + y * 2` [#51](https://github.com/fla9ua/markdown_to_mrkdwn/pull/51)
- Fixed the contents of code blocks inside list items and blockquotes being converted, and text after a block that starts on the list marker line not being converted [#58](https://github.com/fla9ua/markdown_to_mrkdwn/pull/58)
- Fixed doubled asterisks in headings with bold text, e.g. `## **Title**` became `**Title**` [#59](https://github.com/fla9ua/markdown_to_mrkdwn/pull/59)
- Fixed `__` inside words being converted to bold, e.g. `a__b__c` became `a*b*c` [#60](https://github.com/fla9ua/markdown_to_mrkdwn/pull/60)
- Fixed URLs written without link syntax being changed, e.g. `https://example.com/__init__.py` became `https://example.com/*init*.py` [#61](https://github.com/fla9ua/markdown_to_mrkdwn/pull/61)
- Fixed escaped pipes (`\|`) splitting table cells [#62](https://github.com/fla9ua/markdown_to_mrkdwn/pull/62)
- Fixed bold, italic, strikethrough and inline code not showing in Slack when text touches them, as in `これは**重要**です` [#64](https://github.com/fla9ua/markdown_to_mrkdwn/pull/64)
- Fixed bold, italic and strikethrough URLs not showing as such in Slack [#64](https://github.com/fla9ua/markdown_to_mrkdwn/pull/64)
- Fixed `> ` showing inside code blocks in blockquotes [#64](https://github.com/fla9ua/markdown_to_mrkdwn/pull/64)

### Changed
- Bold and italic text with a space just inside the asterisks, e.g. `**Note: **text`, is no longer converted, as in CommonMark [#51](https://github.com/fla9ua/markdown_to_mrkdwn/pull/51)
- An unclosed code block inside a list item now runs to the end of the text, like one outside a list [#58](https://github.com/fla9ua/markdown_to_mrkdwn/pull/58)
- The output contains zero-width spaces (U+200B) where formatting touches letters, digits or CJK punctuation, since Slack ignores the formatting otherwise [#64](https://github.com/fla9ua/markdown_to_mrkdwn/pull/64)

## [0.4.3] - 2026-12-31
### Fixed
- Fixed links and images whose URL contains parentheses or Markdown characters, or is followed by a title, e.g. `[Foo](https://example.com/Foo_(bar))` became `<https://example.com/Foo_(bar|Foo>)` [#48](https://github.com/fla9ua/markdown_to_mrkdwn/pull/48)

## [0.4.2] - 2026-12-30
### Fixed
- Fixed the regex plugin examples in the README, which had double-escaped patterns and did not match
- Fixed Markdown inside inline code being converted, e.g. `` `__init__.py` `` became `` `*init*.py` `` [#46](https://github.com/fla9ua/markdown_to_mrkdwn/pull/46)

### Changed
- `python_requires` is now `>=3.8`, matching the documented and tested minimum
- Added supported Python versions and project links to the package metadata

## [0.4.1] - 2026-12-27
### Fixed
- Fixed task list items starting with `*` or `+` not being recognized, which broke links inside them [#42](https://github.com/fla9ua/markdown_to_mrkdwn/pull/42)

### Changed
- Unordered list items starting with `+` are now converted to `•`, like `-` and `*` [#42](https://github.com/fla9ua/markdown_to_mrkdwn/pull/42)
- Added Python 3.14 and 3.15 to the CI test matrix

## [0.4.0] - 2026-12-03
### Security
- Fixed tilde-fenced (`~~~`) and longer (```` ```` ````) code blocks not being recognized, which caused their contents to be converted as live Slack mrkdwn and allowed mention/link injection ([GHSA-7654-6cgw-7jmm](https://github.com/fla9ua/markdown_to_mrkdwn/security/advisories/GHSA-7654-6cgw-7jmm))

### Changed
- Fenced code blocks now follow CommonMark/GFM fence rules
  - Openers of 3+ backticks or 3+ tildes, indented up to 3 spaces, are recognized
  - A block closes only on a fence of the same character, at least as long as the opener, with no info string
  - All fences are emitted as ```` ``` ```` since Slack only supports triple-backtick code blocks
  - The language label is kept only when it looks like a language name (`[\w+#.-]+`)
  - Runs of 3+ backticks inside a code block are split with zero-width spaces (U+200B) so they cannot end the block on the Slack side
- Table detection inside code blocks uses the same fence rules
- Added regression tests for tilde fences, longer fences, closing-fence rules and tables inside tilde fences

## [0.3.3] - 2026-05-27
### Fixed
- Fixed inline Markdown formatting inside table body cells not being converted [#37](https://github.com/fla9ua/markdown_to_mrkdwn/issues/37)
  - Table cells now convert inline formatting such as bold text
  - Added a regression test for bold text in table body cells

## [0.3.2] - 2026-03-10
### Added
- Support for asterisk (*) in unordered lists alongside hyphen (-) [#36](https://github.com/fla9ua/markdown_to_mrkdwn/pull/36)
  - Updated regex pattern to accept both `-` and `*` as unordered list markers
  - Added test case for asterisk-based unordered lists

## [0.3.1] - 2026-01-03
### Fixed
- Fixed tables inside code blocks being incorrectly converted [#30](https://github.com/fla9ua/markdown_to_mrkdwn/issues/30)
  - Tables inside code blocks are now preserved as-is without conversion
  - Added code block detection in `_convert_tables` method to skip table conversion when inside code blocks
  - Added test cases for tables inside code blocks

## [0.3.0] - 2025-12-24
### Fixed
- Fixed parsing failures when converting Markdown text containing Windows-style line endings (\r\n)
  - Code block detection: Updated regex to handle trailing whitespace including \r characters
  - Header parsing: Updated header regexes to be more robust against trailing whitespace
  - Changed line splitting from `split('\n')` to `splitlines()` to universally handle \n, \r, and \r\n
  - Ensured `self.in_code_block` is reset at the beginning of conversion to prevent state leakage

## [0.2.0] - 2025-04-19
### Added
- Plugin system: `register_plugin`, `register_regex_plugin` for user-defined conversions
- Support for regex-based line plugins (with priority and timing)
- `timing` (before/after) to control plugin application order
- Enhanced tests for plugin and regex features
- Expanded documentation and usage examples in README.md, README.rst

## [0.1.7] - 2025-04-12
### Added
- Added support for header (H4, H5, H6)

## [0.1.6] - 2025-04-02
### Added
- Added support for ordered lists (numbered lists with proper indentation)
- Improved code block handling to preserve language specification

## [0.1.5] - 2025-04-01
### Fixed
- Fixed Sphinx documentation issues
  - Added proper toctree references in index.rst
  - Enhanced documentation content with installation and usage examples
  - Improved navigation between documentation pages
### Added
- Added support for task lists (- [ ] task, - [x] task)
- Added support for Markdown tables
- Added support for strikethrough text conversion (~~text~~ to ~text~)

## [0.1.4] - 2025-02-25
### Fixed
- Fixed an issue where both bold and italic text was converted incorrectly [#8](https://github.com/fla9ua/markdown_to_mrkdwn/issues/8)
  - Added related test cases

## [0.1.3] - 2025-02-10
### Changed
- Rename Author

## [0.1.2] - 2025-01-25
### Fixed
- Fixed code block conversion issue [#5](https://github.com/fla9ua/markdown_to_mrkdwn/issues/5)
  - Added code block state tracking
  - Skip conversion inside code blocks
  - Added related test cases

## [0.1.1] - 2024-12-13
### Changed
- Bug fix [#1](https://github.com/fla9ua/markdown_to_mrkdwn/issues/1)

## [0.1.0] - 2024-12-05
### Changed
- First Release
