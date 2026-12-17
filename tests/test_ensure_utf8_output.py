"""Test units for `ensure_utf8_output()`."""
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING

from legion import ensure_utf8_output

from .helpers import CallableSpy, stub_returning

if TYPE_CHECKING:
    import pytest


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_reconfigure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test decorator baseline."""
    stdout_reconfigure_spy = CallableSpy(stub_returning(None))
    stderr_reconfigure_spy = CallableSpy(stub_returning(None))
    monkeypatch.setattr(sys, 'stdout', SimpleNamespace(reconfigure=stdout_reconfigure_spy))
    monkeypatch.setattr(sys, 'stderr', SimpleNamespace(reconfigure=stderr_reconfigure_spy))

    @ensure_utf8_output
    def example_function() -> None:
        pass

    example_function()

    assert stdout_reconfigure_spy.called
    assert stdout_reconfigure_spy.call_count == 1
    assert stdout_reconfigure_spy.calls == [(None, (), {'encoding': 'utf-8'})]
    assert stderr_reconfigure_spy.called
    assert stderr_reconfigure_spy.call_count == 1
    assert stderr_reconfigure_spy.calls == [(None, (), {'encoding': 'utf-8'})]


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_missing_reconfigure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test decorator on streams without `reconfigure()`."""
    monkeypatch.setattr(sys, 'stdout', object())
    monkeypatch.setattr(sys, 'stderr', object())

    @ensure_utf8_output
    def example_function() -> None:
        pass

    example_function()


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_none_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test decorator on streams which are `None`."""
    monkeypatch.setattr(sys, 'stdout', None)
    monkeypatch.setattr(sys, 'stderr', None)

    @ensure_utf8_output
    def example_function() -> None:
        pass

    example_function()


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_decorator_args() -> None:
    """Test proper forward of arguments by decorator."""
    @ensure_utf8_output
    def example_function(x: int, y: int, *, reverse: bool = False) -> tuple[int, int]:
        return (y, x) if reverse else (x, y)

    assert example_function(42, 73) == (42, 73)
    assert example_function(42, 73, reverse=True) == (73, 42)


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_decorator_retval() -> None:
    """Test proper forward of return value by decorator."""
    retval = 42

    @ensure_utf8_output
    def example_function() -> int:
        return retval

    assert example_function() == retval


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_decorator_transparency() -> None:
    """Test proper forward of metadata by decorator."""
    @ensure_utf8_output
    def example_function() -> None:
        """Example docstring."""  # ruff: ignore[D401]

    assert example_function.__name__ == 'example_function'
    assert example_function.__doc__ == 'Example docstring.'
    assert getattr(example_function, '__wrapped__', None) is not None
