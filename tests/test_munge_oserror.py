"""Test units for `munge_oserror()`."""
import errno as errno_module
import os
import sys
from typing import cast

import pytest

from legion import munge_oserror

from .helpers import SAMPLE_FILENAME, SAMPLE_INTEGER, SAMPLE_STRING

ABSENT = sentinel('ABSENT')


class MockOSError:
    """Minimal `OSError` replacement, for testing under full control.

    This class allows precise control over all possible arguments of a
    real `OSError` exception, including the ones that may be not present
    depending on the platform, the particular `OSError` subclass, etc.
    """  # ruff: ignore[D204]
    def __init__(self,  # pylint: disable=too-many-arguments,too-many-positional-arguments
        errno: int | None = None,
        strerror: str | None = None,
        filename: str | bytes | None = None,
        filename2: str | bytes | None = None,
        winerror: int | ABSENT | None = ABSENT,
    ) -> None:
        """."""
        self.errno = errno
        self.strerror = strerror
        self.filename = filename
        self.filename2 = filename2
        if winerror is not ABSENT:
            self.winerror = winerror


@pytest.mark.parametrize(('errno', 'winerror', 'expected'), [
    pytest.param(
        errno_module.EILSEQ,
        SAMPLE_INTEGER,
        f'{errno_module.errorcode[errno_module.EILSEQ]}/WinError{SAMPLE_INTEGER}',
        id='both_errorcodes',
    ),
    pytest.param(
        errno_module.EILSEQ,
        None,
        errno_module.errorcode[errno_module.EILSEQ],
        id='winerror_is_none',
    ),
    pytest.param(
        errno_module.EILSEQ,
        ABSENT,
        errno_module.errorcode[errno_module.EILSEQ],
        id='winerror_is_absent',
    ),
    pytest.param(
        errno_module.EILSEQ,
        0,
        errno_module.errorcode[errno_module.EILSEQ],
        id='winerror_is_zero',
    ),
    pytest.param(
        None,
        SAMPLE_INTEGER,
        f'WinError{SAMPLE_INTEGER}',
        id='errno_is_none',
    ),
    pytest.param(
        0,
        None,
        None,
        id='errno_is_zero',
    ),
    pytest.param(
        None,
        None,
        None,
        id='no_errorcodes_winerror_is_none',
    ),
    pytest.param(
        None,
        ABSENT,
        None,
        id='no_errorcodes_winerror_is_absent',
    ),
    pytest.param(
        None,
        0,
        None,
        id='no_errorcodes_winerror_is_zero',
    ),
    pytest.param(
        -SAMPLE_INTEGER,
        None,
        None,
        id='invalid_errno',
    ),
])
# pylint: disable-next=unused-variable
def test_munge_oserror_errorcodes_handling(
    errno: int | None,
    winerror: int | ABSENT | None,
    expected: str | None,
) -> None:
    """Test `munge_oserror()` handling of `errcodes`."""
    exc = cast('OSError', MockOSError(errno=errno, winerror=winerror))
    assert munge_oserror(exc)['errcodes'] == expected


@pytest.mark.parametrize(('strerror', 'expected'), [
    pytest.param(
        f'Aa, {SAMPLE_STRING}, Zz',
        f'Aa, {SAMPLE_STRING}, Zz',
        id='baseline',
    ),
    pytest.param(
        None,
        None,
        id='strerror_is_none',
    ),
    pytest.param(
        '',
        None,
        id='strerror_is_empty',
    ),
    pytest.param(
        f'aa, {SAMPLE_STRING}, Zz',
        f'Aa, {SAMPLE_STRING}, Zz',
        id='lowercase',
    ),
    pytest.param(
        f'Aa, {SAMPLE_STRING}, Zz.',
        f'Aa, {SAMPLE_STRING}, Zz',
        id='trailing_period',
    ),
    pytest.param(
        f'Aa, {SAMPLE_STRING}, Zz{'.' * SAMPLE_INTEGER}',
        f'Aa, {SAMPLE_STRING}, Zz',
        id='trailing_periods',
    ),
    pytest.param(
        '.',
        None,
        id='only_period',
    ),
    pytest.param(
        f'aa, {SAMPLE_STRING}, Zz.',
        f'Aa, {SAMPLE_STRING}, Zz',
        id='full_normalization',
    ),
])
# pylint: disable-next=unused-variable
def test_munge_oserror_strerror_handling(strerror: str | None, expected: str | None) -> None:
    """Test `munge_oserror()` handling of `strerror`."""
    exc = cast('OSError', MockOSError(strerror=strerror))
    assert munge_oserror(exc)['strerror'] == expected


@pytest.mark.parametrize(('filename', 'filename2', 'expected_filename1', 'expected_filename2'), [
    pytest.param(
        None,
        None,
        None,
        None,
        id='no_filenames',
    ),
    pytest.param(
        f'1_{SAMPLE_FILENAME}',
        f'2_{SAMPLE_FILENAME}',
        f'1_{SAMPLE_FILENAME}',
        f'2_{SAMPLE_FILENAME}',
        id='filenames_are_strings',
    ),
    pytest.param(
        f'1_{SAMPLE_FILENAME}'.encode(),
        f'2_{SAMPLE_FILENAME}'.encode(),
        os.fsdecode(f'1_{SAMPLE_FILENAME}'.encode()),
        os.fsdecode(f'2_{SAMPLE_FILENAME}'.encode()),
        id='filenames_are_bytestrings',
    ),
    pytest.param(
        f'1_{SAMPLE_FILENAME}',
        f'2_{SAMPLE_FILENAME}'.encode(),
        f'1_{SAMPLE_FILENAME}',
        os.fsdecode(f'2_{SAMPLE_FILENAME}'.encode()),
        id='filenames_are_str_and_bytes',
    ),
    pytest.param(
        f'1_{SAMPLE_FILENAME}'.encode(),
        f'2_{SAMPLE_FILENAME}',
        os.fsdecode(f'1_{SAMPLE_FILENAME}'.encode()),
        f'2_{SAMPLE_FILENAME}',
        id='filenames_are_bytes_and_str',
    ),
    pytest.param(
        SAMPLE_FILENAME,
        None,
        SAMPLE_FILENAME,
        None,
        id='only_first_filename',
    ),
])
# pylint: disable-next=unused-variable
def test_munge_oserror_filenames_handling(
    filename: str | bytes | None,
    filename2: str | bytes | None,
    expected_filename1: str | None,
    expected_filename2: str | None,
) -> None:
    """Test `munge_oserror()` handling of filenames."""
    exc = cast('OSError', MockOSError(filename=filename, filename2=filename2))
    munged = munge_oserror(exc)
    assert munged['filename1'] == expected_filename1
    assert munged['filename2'] == expected_filename2


# pylint: disable-next=unused-variable
def test_munge_oserror_return_contract() -> None:
    """Test `munge_oserror()` return contract."""
    exc = cast('OSError', MockOSError())
    result = munge_oserror(exc)
    assert isinstance(result, dict)
    assert result.keys() == {'errcodes', 'strerror', 'filename1', 'filename2'}
    assert all(value is None for value in result.values())


@pytest.mark.parametrize(('exception', 'expected'), [
    pytest.param(
        OSError(SAMPLE_STRING),
        {
            'errcodes': None,
            'strerror': None,
            'filename1': None,
            'filename2': None,
        },
        id='message_only',
    ),
    pytest.param(
        OSError(
            errno_module.ENOENT,
            SAMPLE_STRING,
            f'1_{SAMPLE_FILENAME}',
            None,
            f'2_{SAMPLE_FILENAME}',
        ),
        {
            'errcodes': errno_module.errorcode[errno_module.ENOENT],
            'strerror': SAMPLE_STRING,
            'filename1': f'1_{SAMPLE_FILENAME}',
            'filename2': f'2_{SAMPLE_FILENAME}',
        },
        id='both_filenames',
    ),
])
# pylint: disable-next=unused-variable
def test_munge_oserror_real_oserror_contract(exception: OSError, expected: dict[str, str | None]) -> None:
    """Test `munge_oserror()` assumptions about `OSError` contract."""
    assert munge_oserror(exception) == expected


@pytest.mark.skipif(sys.platform != 'win32', reason='`win32` only test')
# pylint: disable-next=unused-variable
def test_munge_oserror_real_winerror() -> None:
    """Test `munge_oserror()` with a real `winerror`."""
    winerror = errno_module.ENOENT  # Used because its value is the same for both `errno` and `winerror`.
    # An `errno` value of 0 is used below because it will be overwritten by the `winerror` value anyway.
    exc = OSError(0, SAMPLE_STRING, f'1_{SAMPLE_FILENAME}', winerror, f'2_{SAMPLE_FILENAME}')
    assert munge_oserror(exc) == {
        'errcodes': f'{errno_module.errorcode[winerror]}/WinError{winerror}',
        'strerror': SAMPLE_STRING,
        'filename1': f'1_{SAMPLE_FILENAME}',
        'filename2': f'2_{SAMPLE_FILENAME}',
    }
