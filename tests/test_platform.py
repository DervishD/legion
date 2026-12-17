"""Test platform-specific behavior."""
import importlib
import sys

import pytest

from .helpers import REQUIRES_WIN32

WIN32_ONLY_SYMBOLS = (
    'byref', 'c_uint', 'create_unicode_buffer', 'Structure', 'windll',  # From ctypes
    'BYTE', 'DWORD', 'LPWSTR', '_MAX_PATH_LEN', 'WORD',  # From ctypes.wintypes
    'get_osfhandle', 'getch',  # From msvcrt
    '_get_invocation_name', '_has_attached_console', '_is_attached_console_transient',  # From legion
)

@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test_platform_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that the module loads correctly on win32 platform."""
    monkeypatch.delitem(sys.modules, 'legion', raising=False)
    module = importlib.import_module('legion')

    for symbol in WIN32_ONLY_SYMBOLS:
        assert hasattr(module, symbol)


# pylint: disable-next=unused-variable
def test_platform_non_win32(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Test that NotImplementedError is raised on non-win32."""
    monkeypatch.delitem(sys.modules, 'legion', raising=False)
    monkeypatch.setattr('sys.platform', 'any_non_win32_platform')
    module = importlib.import_module('legion')

    for symbol in WIN32_ONLY_SYMBOLS:
        assert not hasattr(module, symbol)

    with pytest.raises(NotImplementedError):
        module.wait_for_keypress()

    assert not capsys.readouterr().out
