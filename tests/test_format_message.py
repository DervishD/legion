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
def test_format_message_composition(heading: str, message: str, expected: str) -> None:
    """Test `format_message()` heading and message composition."""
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
def test_format_message_heading_normalization(heading: str, expected: str) -> None:
    """Test `format_message()` heading normalization."""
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
def test_format_message_message_formatting(message: str, expected: str) -> None:
    """Test `format_message()` message formatting."""
    assert format_message('', message, indentation='>>>') == expected


# pylint: disable-next=unused-variable
def test_format_message_default_indentation() -> None:
    """Test `format_message()` default indentation (a single space)."""
    assert format_message('', 'message') == ' message'
