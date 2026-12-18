"""Test units for `get_desktop_path()` function."""
from ctypes.wintypes import LPWSTR
from pathlib import Path, PurePosixPath
import sys
from typing import Self

import pytest
from typing_extensions import Sentinel

from legion import get_desktop_path

from .helpers import CallableSpy, REQUIRES_WIN32, stub_returning


@pytest.mark.parametrize(('path_text', 'expected'), [
    pytest.param(
        'C:\\Users\\example_user\\example_Desktop',
        Path('C:\\Users\\example_user\\example_Desktop'),
        id='path_found',
    ),
    pytest.param(
        None,
        None,
        id='path_not_found',
    ),
])
@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test_get_desktop_path_win32(monkeypatch: pytest.MonkeyPatch, path_text: str | None, expected: Path | None) -> None:
    """Test behavior of `get_desktop_path()` in `win32` platform."""
    path_output = LPWSTR(path_text)
    byref_sentinel = Sentinel('byref_sentinel')
    clsid_from_string_spy = CallableSpy(stub_returning(0))
    sh_get_known_folder_path_spy = CallableSpy(stub_returning(0))
    co_task_mem_free_spy = CallableSpy(stub_returning(0))

    monkeypatch.setattr('legion.LPWSTR', stub_returning(path_output))
    monkeypatch.setattr('legion.byref', stub_returning(byref_sentinel))
    monkeypatch.setattr('legion.windll.ole32.CLSIDFromString', clsid_from_string_spy)
    monkeypatch.setattr('legion.windll.shell32.SHGetKnownFolderPath', sh_get_known_folder_path_spy)
    monkeypatch.setattr('legion.windll.ole32.CoTaskMemFree', co_task_mem_free_spy)

    assert get_desktop_path() == expected

    assert clsid_from_string_spy.calls == [(
        0,  # Expected return value, success.
        (   # *args
            '{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}',  # Folder ID.
            byref_sentinel,  # The byref returned CLSID, ignored.
        ),
        {},  # *kwargs, should be empty.
    )]
    assert sh_get_known_folder_path_spy.calls == [(
        0,  # Expected return value, success.
        (   # *args
            byref_sentinel,  # The byref folder ID, ignored.
            0,  # Flags.
            None,  # Access token.
            byref_sentinel,  # The byref returned path, ignored.
        ),
        {}, # *kwargs, should be empty.
    )]
    assert co_task_mem_free_spy.calls == [(
        0,  # Expected return value, success.
        (   # *args
            path_output,  # The path output object.
        ),
        {}, # *kwargs, should be empty.
    )]


@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test_get_desktop_path_win32_releases_memory_when_shell_call_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that the memory is released even if `SHGetKnownFolderPath()` raises."""
    exc_message = 'an exception message'
    path_output = LPWSTR()
    byref_sentinel = Sentinel('byref_sentinel')
    co_task_mem_free_spy = CallableSpy(stub_returning(0))

    def failing_known_folder_path(*_args: object) -> int:
        raise OSError(exc_message)

    monkeypatch.setattr('legion.LPWSTR', stub_returning(path_output))
    monkeypatch.setattr('legion.byref', stub_returning(byref_sentinel))
    monkeypatch.setattr('legion.windll.ole32.CLSIDFromString', stub_returning(0))
    monkeypatch.setattr('legion.windll.shell32.SHGetKnownFolderPath', failing_known_folder_path)
    monkeypatch.setattr('legion.windll.ole32.CoTaskMemFree', co_task_mem_free_spy)

    with pytest.raises(OSError, match=exc_message):
        get_desktop_path()

    assert co_task_mem_free_spy.calls == [(
        0,  # Expected return value, success.
        (   # *args
            path_output,  # The path output object.
        ),
        {}, # *kwargs, should be empty.
    )]


@pytest.mark.parametrize('platform', ['linux', 'darwin'])
# pylint: disable-next=unused-variable
def test_get_desktop_path_posix(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    """Test behavior of `get_desktop_path()` in POSIX platforms.

    For now, only 'linux*' and 'darwin' are supported.
    """
    class MockPurePosixPath(PurePosixPath):  # pylint: disable=missing-class-docstring
        TEST_HOME = '/home/example_user'
        @classmethod
        def home(cls) -> Self:  # pylint: disable=missing-function-docstring
            return cls(cls.TEST_HOME)

    monkeypatch.setattr(sys, 'platform', platform)
    monkeypatch.setitem(get_desktop_path.__globals__, 'Path', MockPurePosixPath)

    desktop_path = MockPurePosixPath.home() / 'xdg_desktop_path'
    monkeypatch.setenv('XDG_DESKTOP_DIR', str(desktop_path))
    assert get_desktop_path() == desktop_path

    desktop_path = MockPurePosixPath.home() / 'Desktop'
    monkeypatch.delenv('XDG_DESKTOP_DIR')
    assert get_desktop_path() == desktop_path


# pylint: disable-next=unused-variable
def test_get_desktop_path_unsupported_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test `get_desktop_path()` returns `None` when it should.

    To wit, in unsupported platforms for now.
    """
    monkeypatch.setattr(sys, 'platform', 'unsupported-platform')

    assert get_desktop_path() is None
