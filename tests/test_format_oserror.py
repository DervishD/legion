"""Test units for `format_oserror()` function."""
import errno

import pytest

from legion import format_oserror

from .helpers import CallableSpy, SAMPLE_FILENAME, SAMPLE_INTEGER, SAMPLE_STRING

SAMPLE_ERRCODES = f'{SAMPLE_STRING.upper().replace(' ', '_')}/WinError{SAMPLE_INTEGER}'
SAMPLE_FILENAME_1 = f'1_{SAMPLE_FILENAME}'
SAMPLE_FILENAME_2 = f'2_{SAMPLE_FILENAME}'
CONTEXT = SAMPLE_STRING[::-1]


@pytest.mark.parametrize(('munged', 'exc', 'expected'), [
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRING,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': SAMPLE_FILENAME_2,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {CONTEXT} '{SAMPLE_FILENAME_1}' -> '{SAMPLE_FILENAME_2}'.\n"
            f'{SAMPLE_STRING}.'
        ),
        id='baseline',
    ),
    pytest.param(
        {
            'errcodes': None,
            'strerror': SAMPLE_STRING,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [None] {CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRING}.'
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
            f"OSError [{SAMPLE_ERRCODES}] {CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            'None.'
        ),
        id='missing_strerror',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRING,
            'filename1': None,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {CONTEXT} 'None'.\n"
            f'{SAMPLE_STRING}.'
        ),
        id='missing_filename1',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRING,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        OSError(),
        (
            f"OSError [{SAMPLE_ERRCODES}] {CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRING}.'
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
            f"OSError [None] {CONTEXT} 'None'.\n"
            'None.'
        ),
        id='empty',
    ),
    pytest.param(
        {
            'errcodes': SAMPLE_ERRCODES,
            'strerror': SAMPLE_STRING,
            'filename1': SAMPLE_FILENAME_1,
            'filename2': None,
        },
        PermissionError(),
        (
            f"OS.PermissionError [{SAMPLE_ERRCODES}] {CONTEXT} '{SAMPLE_FILENAME_1}'.\n"
            f'{SAMPLE_STRING}.'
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

    assert format_oserror(CONTEXT, exc) == expected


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

    format_oserror(CONTEXT, exc)

    assert munge_oserror_spy.call_count == 1
    _, args, _ = munge_oserror_spy.calls[0]
    assert args == (exc,)


# pylint: disable-next=unused-variable
def test_format_oserror_integration() -> None:
    """Test `format_oserror()` using the real `munge_oserror()`."""
    error_code = errno.EINVAL
    error_name = errno.errorcode[error_code]
    exc = OSError(error_code, f'{SAMPLE_STRING}.', SAMPLE_FILENAME_1, None, SAMPLE_FILENAME_2)

    expected = f"OSError [{error_name}] {CONTEXT} '{SAMPLE_FILENAME_1}' -> '{SAMPLE_FILENAME_2}'.\n{SAMPLE_STRING}."
    assert format_oserror(CONTEXT, exc) == expected
