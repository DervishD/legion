"""Test units for `format_oserror()` function."""
import errno
from pathlib import Path

import pytest

from legion import format_oserror

from .helpers import CallableSpy

SAMPLE_ERRCODES = 'AN_ERRNO_CONSTANT/A_WinError'
SAMPLE_STRERROR = 'An strerror message from the operating system.'
SAMPLE_FILENAME_1 = str(Path('a_directory', 'first_filename_stem.a_suffix'))
SAMPLE_FILENAME_2 = str(Path('another_directory', 'second_filename_stem.a_suffix'))
SAMPLE_CONTEXT = 'An error operation context'


@pytest.mark.parametrize(('munged', 'exc', 'expected'), [
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRERROR,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': SAMPLE_FILENAME_2,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}' -> '{SAMPLE_FILENAME_2}'.\n"
            f'{SAMPLE_STRERROR}.'
        ),
        id='baseline',
    ),
    pytest.param(
        {
            'errcodes': None,
            'strerror': SAMPLE_STRERROR,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [None] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRERROR}.'
        ),
        id='missing_errcodes',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': None,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            'None.'
        ),
        id='missing_strerror',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRERROR,
            'filename1': None,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {SAMPLE_CONTEXT} 'None'.\n"
            f'{SAMPLE_STRERROR}.'
        ),
        id='missing_filename1',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRERROR,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRERROR}.'
        ),
        id='missing_filename2',
    ),
    pytest.param(
        {
            'errcodes': None,
            'strerror': None,
            'filename1': None,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [None] {SAMPLE_CONTEXT} 'None'.\n"
            'None.'
        ),
        id='empty',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRERROR,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        PermissionError(),
        (
            f"OS.PermissionError [{SAMPLE_ERRCODES}] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRERROR}.'
        ),
        id='subclass',
    ),
])
# pylint: disable-next=unused-variable
def test_format_oserror(
    monkeypatch: pytest.MonkeyPatch,
    munged: dict[str, str | None],
    exc: OSError, expected: str,
) -> None:
    """Test `format_oserror()` output."""
    def mock_munge_oserror(*_: object) -> dict[str, str | None]:
        return munged
    monkeypatch.setattr('legion.munge_oserror', mock_munge_oserror)

    assert format_oserror(SAMPLE_CONTEXT, exc) == expected


# pylint: disable-next=unused-variable
def test_format_oserror_calls_munge_oserror_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test `format_oserror()` calls `munge_oserror()` once.

    The call must happen with the same exception.
    """
    def mock_munge_oserror(_: OSError) -> dict[str, str | None]:
        return {'errcodes': None, 'strerror': None, 'filename1': None, 'filename2': None}
    exc = OSError()
    munge_oserror_spy = CallableSpy(mock_munge_oserror)
    monkeypatch.setattr('legion.munge_oserror', munge_oserror_spy)

    format_oserror(SAMPLE_CONTEXT, exc)

    assert munge_oserror_spy.call_count == 1
    _, args, _ = munge_oserror_spy.calls[0]
    assert args == (exc,)


# pylint: disable-next=unused-variable
def test_format_oserror_integration() -> None:
    """Test `format_oserror()` using the real `munge_oserror()`."""
    error_code = errno.EINVAL
    error_name = errno.errorcode[error_code]
    strerror = SAMPLE_STRERROR.rstrip('.')
    exc = OSError(error_code, f'{strerror}.', SAMPLE_FILENAME_1, None, SAMPLE_FILENAME_2)

    expected = f"OSError [{error_name}] {SAMPLE_CONTEXT} '{SAMPLE_FILENAME_1}' -> '{SAMPLE_FILENAME_2}'.\n{strerror}."
    assert format_oserror(SAMPLE_CONTEXT, exc) == expected
