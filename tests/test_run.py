"""Test units for `run()` function."""
import subprocess
import sys

import pytest

from legion import run

from .helpers import CallableSpy, REQUIRES_WIN32, stub_returning


@pytest.mark.parametrize(('kwargs', 'expected'), [
    pytest.param(
        {},
        {
            'capture_output': True,
            'check': False,
            'text': True,
            'errors': 'replace',
        },
        id='baseline',
    ),
    pytest.param(
        {'capture_output': False},
        {
            'capture_output': False,
            'check': False,
        },
        id='capture_output_modified',
    ),
    pytest.param(
        {'check': True},
        {
            'capture_output': True,
            'check': True,
            'text': True,
            'errors': 'replace',
        },
        id='check_modified',
    ),
    pytest.param(
        {'text': False},
        {
            'capture_output': True,
            'check': False,
            'text': False,
            'errors': 'replace',
        },
        id='text_modified',
    ),
    pytest.param(
        {'errors': 'strict'},
        {
            'capture_output': True,
            'check': False,
            'text': True,
            'errors': 'strict',
        },
        id='errors_modified',
    ),
])
# pylint: disable-next=unused-variable
def test_run_applies_defaults_unless_overridden(
    monkeypatch: pytest.MonkeyPatch,
    kwargs: dict[str, object],
    expected: dict[str, object],
)-> None:
    """."""
    command = ('example_command', 'example_argument')
    retval: subprocess.CompletedProcess[str] = subprocess.CompletedProcess('', 0)
    subprocess_run_spy = CallableSpy(stub_returning(retval))

    monkeypatch.setattr(subprocess, 'run', subprocess_run_spy)
    monkeypatch.setattr(sys, 'platform', 'example_platform')

    assert run(command, **kwargs) is retval
    assert subprocess_run_spy.calls == [(retval, (command,), expected)]


@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test_run_adds_create_no_window_flag_on_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    command = ('example_command', 'example_argument')
    retval: subprocess.CompletedProcess[str] = subprocess.CompletedProcess('', 0)
    subprocess_run_spy = CallableSpy(stub_returning(retval))

    monkeypatch.setattr(subprocess, 'run', subprocess_run_spy)

    assert run(command) is retval
    assert subprocess_run_spy.calls == [(retval, (command,), {
        'capture_output': True,
        'check': False,
        'text': True,
        'errors': 'replace',
        'creationflags': subprocess.CREATE_NO_WINDOW,
    })]


@pytest.mark.skipif(sys.platform != 'win32', reason=REQUIRES_WIN32)
# pylint: disable-next=unused-variable
def test_run_explicit_creationflags_override_default_on_win32(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    command = ('example_command', 'example_argument')
    retval: subprocess.CompletedProcess[str] = subprocess.CompletedProcess('', 0)
    subprocess_run_spy = CallableSpy(stub_returning(retval))

    monkeypatch.setattr(subprocess, 'run', subprocess_run_spy)

    assert run(command, creationflags=42) is retval
    assert subprocess_run_spy.calls == [(retval, (command,), {
        'capture_output': True,
        'check': False,
        'text': True,
        'errors': 'replace',
        'creationflags': 42,
    })]
