"""Test units for `format_message()` function."""
from string import whitespace

import pytest

from legion import format_message


@pytest.mark.parametrize(('heading', 'message', 'expected'), [
    pytest.param(
        '',
        '',
        '',
        id='both_empty',
    ),
    pytest.param(
        whitespace,
        whitespace,
        '',
        id='both_whitespace',
    ),
    pytest.param(
        'heading',
        '',
        'heading',
        id='heading_with_empty_message',
    ),
    pytest.param(
        'heading',
        whitespace,
        'heading',
        id='heading_with_whitespace_message',
    ),
    pytest.param(
        '',
        'message',
        '>>>message',
        id='message_with_empty_heading',
    ),
    pytest.param(
        whitespace,
        'message',
        '>>>message',
        id='message_with_whitespace_heading',
    ),
    pytest.param(
        'heading',
        'message',
        'heading\n>>>message',
        id='heading_and_message',
    ),
])
# pylint: disable-next=unused-variable
def test_format_message_joins_heading_and_message(heading: str, message: str, expected: str) -> None:
    """."""
    assert format_message(heading, message, indentation='>>>') == expected


@pytest.mark.parametrize(('heading', 'expected'), [
    pytest.param(
        '   heading',
        '   heading',
        id='leading_whitespace_preserved',
    ),
    pytest.param(
        'heading  \t  \n',
        'heading',
        id='trailing_whitespace_stripped',
    ),
    pytest.param(
        'one   two \t  \t   three\n    \nfour',
        'one two three four',
        id='internal_whitespace_collapsed',
    ),
])
# pylint: disable-next=unused-variable
def test_format_message_normalizes_heading_to_single_line(heading: str, expected: str) -> None:
    """."""
    assert format_message(heading, '') == expected


@pytest.mark.parametrize(('message', 'expected'), [
    pytest.param(
        'first line\nsecond line',
        '>>>first line\n>>>second line',
        id='every_line_indented',
    ),
    pytest.param(
        '   first line\n\tsecond line',
        '>>>   first line\n>>>\tsecond line',
        id='leading_whitespace_preserved',
    ),
    pytest.param(
        'first line   second line',
        '>>>first line   second line',
        id='internal_whitespace_preserved',
    ),
    pytest.param(
        'first line  \nsecond line\t',
        '>>>first line\n>>>second line',
        id='trailing_whitespace_stripped',
    ),
    pytest.param(
        '\n\nfirst line',
        '\n\n>>>first line',
        id='leading_blank_lines_preserved',
    ),
    pytest.param(
        'first line\n\n\nsecond line',
        '>>>first line\n\n\n>>>second line',
        id='internal_blank_lines_preserved',
    ),
    pytest.param(
        'first line\n  \t\nsecond line',
        '>>>first line\n\n>>>second line',
        id='whitespace_only_line_emptied',
    ),
    pytest.param(
        'first line\n\n  \n',
        '>>>first line',
        id='trailing_blank_lines_removed',
    ),
])
# pylint: disable-next=unused-variable
def test_format_message_indents_message_preserving_layout(message: str, expected: str) -> None:
    """."""
    assert format_message('', message, indentation='>>>') == expected


# pylint: disable-next=unused-variable
def test_format_message_indents_with_one_space_by_default() -> None:
    """."""
    assert format_message('', 'message') == ' message'
