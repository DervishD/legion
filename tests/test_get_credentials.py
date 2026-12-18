"""Test units for `get_credentials()` function."""
from annotationlib import Format
import inspect
from pathlib import Path
from typing import Any

import pytest

from legion import get_credentials


@pytest.mark.parametrize(('contents', 'expected'), [
    pytest.param(
        '',
        {},
        id='empty_contents',
    ),
    pytest.param(
        'this is not [ valid toml !!!',
        None,
        id='invalid_contents',
    ),
    pytest.param(
        '[single_section]\n'
        '   a_key = "a value"\n'
        '   another_key = "another value"',
        {
            'single_section': {
                'a_key': 'a value',
                'another_key': 'another value',
            },
        },
        id='single_section',
    ),
    pytest.param(
        '[first_section]\n'
        '   a_key = "a value"\n'
        '   another_key = "another value"\n'
        '[second_section]\n'
        '   a_new_key = "a new value"\n'
        '   another_new_key = "another new value"\n'
        '[third_section]\n'
        '   an_extra_key = "an extra value"\n'
        '   another_extra_key = "another extra value"\n',
        {
            'first_section': {
                'a_key': 'a value',
                'another_key': 'another value',
            },
            'second_section': {
                'a_new_key': 'a new value',
                'another_new_key': 'another new value',
            },
            'third_section': {
                'an_extra_key': 'an extra value',
                'another_extra_key': 'another extra value',
            },
        },
        id='multiple_sections',
    ),
])
# pylint: disable-next=unused-variable
def test_get_credentials_returns_parsed_toml(
    tmp_path: Path,
    contents: str,
    expected: dict[str, Any] | None,
) -> None:
    """Test contents processing."""
    credentials_file = tmp_path / 'example_credentials.toml'
    credentials_file.write_text(contents, encoding='utf-8')

    result = get_credentials(credentials_file)

    assert result == expected


# pylint: disable-next=unused-variable
def test_get_credentials_oserror(tmp_path: Path) -> None:
    """Test that `None` is returned if `OSError` is raised."""
    credentials_path = tmp_path / 'example_credentials_which_does_not_exist'
    result = get_credentials(credentials_path)

    assert not credentials_path.is_file()
    assert result is None


# pylint: disable-next=unused-variable
def test_get_credentials_invalid_utf8(tmp_path: Path) -> None:
    """Test that `None` is returned if the file is not valid UTF-8."""
    credentials_path = tmp_path / 'example_credentials_invalid_utf8.toml'
    credentials_path.write_bytes(b'[section]\na_key = "' + b'\xff\xfe' + b'"\n')

    result = get_credentials(credentials_path)

    assert credentials_path.is_file()
    assert result is None


# pylint: disable-next=unused-variable
def test_get_credentials_default_path() -> None:
    """Test that the default value is correct."""
    signature = inspect.signature(get_credentials, annotation_format=Format.STRING)

    assert signature.parameters['credentials_path'].default == Path.home() / '.credentials'
