"""Test units for `wait_for_keypress()` function and its helpers."""
import io
import sys
from types import SimpleNamespace
from typing import cast, TYPE_CHECKING

import pytest

from legion import wait_for_keypress

if sys.platform == 'win32':
    from legion import (
        _get_invocation_name,  # pyright: ignore[reportPrivateUsage]
        _has_attached_console,  # pyright: ignore[reportPrivateUsage]
        _is_attached_console_transient,  # pyright: ignore[reportPrivateUsage]
    )

from .helpers import CallableSpy, REQUIRES_WIN32, stub_returning

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize(('has_attached_console', 'is_attached_console_transient', 'expected'), [
    pytest.param(
        False,
        True,
        False,
        id='no_console_attached',
    ),
    pytest.param(
        True,
        False,
        False,
        id='no_transient_console',
    ),
    pytest.param(
        True,
        True,
        True,
        id='wait_for_keypress',
    ),
])
# pylint: disable-next=unused-variable
def test_wait_for_keypress(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    has_attached_console: bool,
    is_attached_console_transient: bool,
    expected: bool,
) -> None:
    """Test that the waiting happens only when it should."""
    prompt = 'Customized prompt before waiting for the keypress!'
    getch_spy = CallableSpy(stub_returning(b''))
    transient_console_spy = CallableSpy(stub_returning(is_attached_console_transient))

    monkeypatch.setitem(wait_for_keypress.__globals__, 'getch', getch_spy)
    monkeypatch.setitem(wait_for_keypress.__globals__, '_has_attached_console', stub_returning(has_attached_console))
    monkeypatch.setitem(wait_for_keypress.__globals__, '_is_attached_console_transient', transient_console_spy)

    with monkeypatch.context() as platform_patch:
        platform_patch.setattr(sys, 'platform', 'win32')
        wait_for_keypress(prompt)
    output = capsys.readouterr().out

    assert getch_spy.called is expected
    assert output == (prompt if expected else '')
    assert transient_console_spy.called is has_attached_console


@pytest.mark.parametrize(('prompt', 'expected'), [
    pytest.param(
        None,
        '\nPress any key to continue...',  # Hardcoded on purpose!
        id='default_prompt',
    ),
    pytest.param(
        'Customized prompt:',
        'Customized prompt:',
        id='customized_prompt',
    ),
    pytest.param(
        'Customized prompt\nwith a newline:',
        'Customized prompt\nwith a newline:',
        id='customized_prompt_with_newlines',
    ),
    pytest.param(
        '',
        '',
        id='empty_prompt',
    ),
])
# pylint: disable-next=unused-variable
def test_prompt(monkeypatch: pytest.MonkeyPatch, prompt: str | None, expected: str) -> None:
    """Test that the requested prompt is honored and handled properly.

    It should be already flushed when the key is awaited.
    """
    mock_stdout = io.BytesIO()
    shown_prompt: list[str] = []

    def mock_getch() -> bytes:
        shown_prompt.append(mock_stdout.getvalue().decode())
        return b''

    monkeypatch.setattr(sys, 'stdout', io.TextIOWrapper(mock_stdout, encoding='utf-8', newline=''))
    monkeypatch.setitem(wait_for_keypress.__globals__, 'getch', mock_getch)
    monkeypatch.setitem(wait_for_keypress.__globals__, '_has_attached_console', stub_returning(value=True))
    monkeypatch.setitem(wait_for_keypress.__globals__, '_is_attached_console_transient', stub_returning(value=True))

    with monkeypatch.context() as platform_patch:
        platform_patch.setattr(sys, 'platform', 'win32')
        wait_for_keypress(*(() if prompt is None else (prompt,)))

    assert shown_prompt == [expected]


@pytest.mark.parametrize(('main_module', 'argv', 'expected'), [
    pytest.param(
        SimpleNamespace(__spec__=SimpleNamespace(name='package_name.__main__')),
        ['root_directory/directory/package_name/__main__.py'],
        'package_name',
        id='package',
    ),
    pytest.param(
        SimpleNamespace(__spec__=SimpleNamespace(name='outer_package.inner_package.__main__')),
        ['root_directory/directory/outer_package/inner_package/__main__.py'],
        'outer_package.inner_package',
        id='nested_package',
    ),
    pytest.param(
        SimpleNamespace(__spec__=SimpleNamespace(name='module_name')),
        ['root_directory/directory/module_name.py'],
        'module_name',
        id='module',
    ),
    pytest.param(
        SimpleNamespace(__spec__=SimpleNamespace(name='package_name.module_name')),
        ['root_directory/directory/package_name/module_name.py'],
        'package_name.module_name',
        id='dotted_module',
    ),
    pytest.param(
        SimpleNamespace(__spec__=None),
        ['script_bare_name.py'],
        'script_bare_name.py',
        id='script_bare_name',
    ),
    pytest.param(
        SimpleNamespace(__spec__=None),
        ['root_directory/directory/script_name.py'],
        'script_name.py',
        id='script_with_directories',
    ),
    pytest.param(
        SimpleNamespace(),
        ['root_directory/directory/script_name.py'],
        'script_name.py',
        id='no_spec_attribute',
    ),
    pytest.param(
        SimpleNamespace(__spec__=None),
        [''],
        '',
        id='empty_invocation',
    ),
])
@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test__get_invocation_name(
    monkeypatch: pytest.MonkeyPatch,
    main_module: SimpleNamespace,
    argv: list[str],
    expected: str,
) -> None:
    """Test `_get_invocation_name()` helper."""
    monkeypatch.setitem(sys.modules, '__main__', main_module)
    monkeypatch.setattr(sys, 'argv', argv)

    assert _get_invocation_name() == expected  # pylint: disable=possibly-used-before-assignment


@pytest.mark.parametrize(('console_title', 'mock_sys', 'invocation_name', 'expected'), [
    pytest.param(
        '',
        SimpleNamespace(executable='ignored'),
        'ignored',
        False,
        id='title_not_readable',
    ),
    pytest.param(
        'A console title',
        SimpleNamespace(executable='C:/a_path/app.exe', frozen=True),
        'ignored',
        False,
        id='frozen_and_title_differs',
    ),
    pytest.param(
        'C:/a_path/app.exe',
        SimpleNamespace(executable='C:/a_path/app.exe', frozen=True),
        'ignored',
        True,
        id='frozen_and_title_equals',
    ),
    pytest.param(
        'script_name.py',
        SimpleNamespace(executable='script_name.py', frozen=False),
        'script_name.py',
        False,
        id='frozen_attribute_false',
    ),
    pytest.param(
        'a prefix script_name.py a suffix',
        SimpleNamespace(executable='ignored'),
        'script_name.py',
        False,
        id='not_frozen_and_name_in_title',
    ),
    pytest.param(
        'A console title',
        SimpleNamespace(executable='ignored'),
        'script_name.py',
        True,
        id='not_frozen_and_name_not_in_title',
    ),
    pytest.param(
        'ignored',
        SimpleNamespace(executable='ignored'),
        '',
        False,
        id='not_frozen_empty_invocation_name',
    ),
])
@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test__is_attached_console_transient(
    monkeypatch: pytest.MonkeyPatch,
    console_title: str,
    mock_sys: SimpleNamespace,
    invocation_name: str,
    *,
    expected: bool,
) -> None:
    """Test `_is_attached_console_transient()` helper."""
    monkeypatch.setattr('legion.create_unicode_buffer', stub_returning(SimpleNamespace(value=console_title)))
    monkeypatch.setattr('legion.windll.kernel32.GetConsoleTitleW', stub_returning(len(console_title)))
    monkeypatch.setattr('legion.sys', mock_sys)
    monkeypatch.setattr('legion._get_invocation_name', stub_returning(invocation_name))

    assert _is_attached_console_transient() is expected  # pylint: disable=possibly-used-before-assignment


@pytest.mark.parametrize(('console_mode_result', 'expected'), [
    pytest.param(
        0,
        False,
        id='no_console_attached',
    ),
    pytest.param(
        1,
        True,
        id='console_attached',
    ),
])
@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test__has_attached_console(monkeypatch: pytest.MonkeyPatch, console_mode_result: int, *, expected: bool) -> None:
    """Test `_has_attached_console()` helper."""
    stdout_descriptor = 1234
    operating_system_handle = 5678
    get_osfhandle_spy = CallableSpy(cast('Callable[[int], int]', stub_returning(operating_system_handle)))
    get_console_mode_spy = CallableSpy(cast('Callable[[int, int], int]', stub_returning(console_mode_result)))

    monkeypatch.setattr(sys, 'stdout', SimpleNamespace(fileno=stub_returning(stdout_descriptor)))
    monkeypatch.setattr('legion.get_osfhandle', get_osfhandle_spy)
    monkeypatch.setattr('legion.windll.kernel32.GetConsoleMode', get_console_mode_spy)

    assert _has_attached_console() is expected  # pylint: disable=possibly-used-before-assignment
    assert get_osfhandle_spy.calls == [(operating_system_handle, (stdout_descriptor,), {})]
    assert get_console_mode_spy.call_count == 1
    assert get_console_mode_spy.calls[0][1][0] == operating_system_handle
