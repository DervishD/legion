"""Tests for the Markdown helpers."""
import pytest

# pylint: disable=protected-access
# pyright: reportPrivateUsage=false
from legion import _indent_markdown, _unwrap_markdown


@pytest.mark.parametrize(('markdown', 'expected'), [
    pytest.param(
        '',
        '',
        id='empty',
    ),
    pytest.param(
        '\n   \n\n',
        '',
        id='only_blank_lines',
    ),
    pytest.param(
        'first line\nsecond line\nthird and final line',
        'first line second line third and final line',
        id='wrapped_lines',
    ),
    pytest.param(
        '  first line with surrounding whitespace   \n    another line with surrouding whitespace   ',
        '  first line with surrounding whitespace another line with surrouding whitespace',
        id='surrounding_whitespace',
    ),
    pytest.param(
        'first paragraph, first line\nfirst paragraph, another line\n\nnew paragraph\nsecond line of new paragraph',
        'first paragraph, first line first paragraph, another line\n\nnew paragraph second line of new paragraph',
        id='paragraphs',
    ),
    pytest.param(
        'content followed by a few blank lines\n   \n\nmore content',
        'content followed by a few blank lines\n\n\nmore content',
        id='consecutive_blank_lines',
    ),
    pytest.param(
        'trailing blank lines are removed\n\n\n',
        'trailing blank lines are removed',
        id='trailing_blank_lines',
    ),
    pytest.param(
        'a paragraph before the list\n- first item\n- another item',
        'a paragraph before the list\n- first item\n- another item',
        id='list_after_paragraph',
    ),
    pytest.param(
        '- first item in the list\n- second list item',
        '- first item in the list\n- second list item',
        id='list_at_start',
    ),
    pytest.param(
        'preceeding paragraph followed by a blank line\n\n- list item',
        'preceeding paragraph followed by a blank line\n\n- list item',
        id='list_after_blank_line',
    ),
    pytest.param(
        'paragraph before the list\n- item\n  with continuation text\n- another item\nalso continued',
        'paragraph before the list\n- item with continuation text\n- another item also continued',
        id='list_continuation_lines',
    ),
    pytest.param(
        'paragraph followed by nested list\n- first item\n    - nested item\n      which is continued\n- another item',
        'paragraph followed by nested list\n- first item\n    - nested item which is continued\n- another item',
        id='nested_list',
    ),
    pytest.param(
        'numbered lists are not supported\n1. list item will join to\n2. next item',
        'numbered lists are not supported 1. list item will join to 2. next item',
        id='numbered_list_is_joined',
    ),
    pytest.param(
        'asterisked lists are not supported\n* list item will join to\n* next item',
        'asterisked lists are not supported * list item will join to * next item',
        id='asterisk_list_is_joined',
    ),
    pytest.param(
        '| cell 1 |\n|---|\n| cell 2 |',
        '| cell 1 | |---| | cell 2 |',
        id='table_is_joined',
    ),
    pytest.param(
        'first line<br>\nsecond line',
        'first line\\\nsecond line',
        id='br',
    ),
    pytest.param(
        'first line\nsecond line<br>\nthird line\nnot fourth line, but continuation',
        'first line\nsecond line\\\nthird line not fourth line, but continuation',
        id='br_after_wrapped_line',
    ),
    pytest.param(
        'first line<br>second line',
        'first line<br>second line',
        id='br_inside_line_only',
    ),
    pytest.param(
        'line with embedded break `<br>` trailing text<br>',
        'line with embedded break `\\` trailing text\\',
        id='br_in_inline_code',
    ),
    pytest.param(
        'first line followed by space hard break  \ncontinuation content',
        'first line followed by space hard break continuation content',
        id='two_space_hard_break_is_lost',
    ),
    pytest.param(
        'some contents\n# level 1 heading\nmore contents',
        'some contents\n# level 1 heading\nmore contents',
        id='level_1_heading',
    ),
    pytest.param(
        'some content\n## level 2 heading\nmore contents',
        'some content\n## level 2 heading\nmore contents',
        id='level_2_heading',
    ),
    pytest.param(
        'The level 3 heading is joined\n### level 3 heading\ntrailing text',
        'The level 3 heading is joined ### level 3 heading trailing text',
        id='level_3_heading_is_joined',
    ),
    pytest.param(
        '> quoted contents\n> second line of quoted contents',
        '> quoted contents\n> second line of quoted contents',
        id='quote',
    ),
    pytest.param(
        'fenced code follows\n```python\nif True:\n    pass  \n\n- not a list\n<br>\n```\nfirst line\nsecond line',
        'fenced code follows\n```python\nif True:\n    pass\n\n- not a list\n<br>\n```\nfirst line second line',
        id='fenced_code',
    ),
    pytest.param(
        '```\nfenced code at start position\n```',
        '```\nfenced code at start position\n```',
        id='fence_at_start',
    ),
    pytest.param(
        'fenced code after blank line\n\n```\ncode\n```',
        'fenced code after blank line\n\n```\ncode\n```',
        id='fence_after_blank_line',
    ),
    pytest.param(
        'indented fenced code\n  ```\n  code\n  ```\ntrailing contents',
        'indented fenced code\n  ```\n  code\n  ```\ntrailing contents',
        id='indented_fence',
    ),
    pytest.param(
        'unterminated fence\n```\nfirst line\nsecond line\n\n',
        'unterminated fence\n```\nfirst line\nsecond line',
        id='unterminated_fence',
    ),
    pytest.param(
        'fenced code with longer closing\n```\ncode\n````\nsome text\n\n```\nfirst line\nsecond line\n```',
        'fenced code with longer closing\n```\ncode\n````\nsome text\n\n```\nfirst line\nsecond line\n```',
        id='longer_closing_fence',
    ),
    pytest.param(
        '````markdown\n```python\npass\n```\nfirst line\nsecond line\n````',
        '````markdown\n```python\npass\n```\nfirst line\nsecond line\n````',
        id='nested_fence',
    ),
    pytest.param(
        'tilde fences are not supported\n~~~\ncode\n~~~',
        'tilde fences are not supported ~~~ code ~~~',
        id='tilde_fence_is_joined',
    ),
])
# pylint: disable-next=unused-variable
def test_unwrap_markdown(markdown: str, expected: str) -> None:
    """Test unwrapping of Markdown text."""
    assert _unwrap_markdown(markdown) == expected


@pytest.mark.parametrize(('markdown', 'expected'), [
    pytest.param(
        '',
        '',
        id='empty',
    ),
    pytest.param(
        'single line of text',
        '    single line of text',
        id='single_line',
    ),
    pytest.param(
        'first line of text\nsecond line of text',
        '    first line of text\n    second line of text',
        id='multiple_lines',
    ),
    pytest.param(
        '  line with indentation',
        '      line with indentation',
        id='existing_indentation',
    ),
    pytest.param(
        'text with trailing whitespace   ',
        '    text with trailing whitespace',
        id='trailing_whitespace',
    ),
    pytest.param(
        'line followed by blank lines\n\n   \nsecond line of text',
        '    line followed by blank lines\n\n\n    second line of text',
        id='blank_lines',
    ),
    pytest.param(
        'text with a final newline\n',
        '    text with a final newline',
        id='final_newline',
    ),
])
# pylint: disable-next=unused-variable
def test_indent_markdown(markdown: str, expected: str) -> None:
    """Test indentation of Markdown text."""
    assert _indent_markdown(markdown) == expected
