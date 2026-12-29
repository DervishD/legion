"""Test units for `ensure_utf8_output()`."""
from functools import partial
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING

from legion import ensure_utf8_output

from .helpers import CallableSpy, stub_returning

if TYPE_CHECKING:
    import pytest


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_sets_utf8_on_stdout_and_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    events_spy = CallableSpy(stub_returning(None))

    monkeypatch.setattr(sys, 'stdout', SimpleNamespace(reconfigure=partial(events_spy, 'stdout')))
    monkeypatch.setattr(sys, 'stderr', SimpleNamespace(reconfigure=partial(events_spy, 'stderr')))

    @ensure_utf8_output
    def example_function() -> None:
        events_spy('function')

    example_function()

    assert events_spy.calls == [
        (None, ('stdout',), {'encoding': 'utf-8'}),
        (None, ('stderr',), {'encoding': 'utf-8'}),
        (None, ('function',), {}),
    ]


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_ignores_unreconfigurable_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    monkeypatch.setattr(sys, 'stdout', object())
    monkeypatch.setattr(sys, 'stderr', object())

    @ensure_utf8_output
    def example_function() -> None:
        pass

    example_function()


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_ignores_missing_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    monkeypatch.setattr(sys, 'stdout', None)
    monkeypatch.setattr(sys, 'stderr', None)

    @ensure_utf8_output
    def example_function() -> None:
        pass

    example_function()


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_forwards_arguments() -> None:
    """."""
    @ensure_utf8_output
    def example_function(x: int, y: int, *, reverse: bool = False) -> tuple[int, int]:
        return (y, x) if reverse else (x, y)

    assert example_function(42, 73) == (42, 73)
    assert example_function(42, 73, reverse=True) == (73, 42)


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_returns_wrapped_result() -> None:
    """."""
    retval = 42

    @ensure_utf8_output
    def example_function() -> int:
        return retval

    assert example_function() == retval


# pylint: disable-next=unused-variable
def test_ensure_utf8_output_preserves_wrapped_function_metadata() -> None:
    """."""
    @ensure_utf8_output
    def example_function() -> None:
        """Use this example docstring."""

    assert example_function.__name__ == 'example_function'
    assert example_function.__doc__ == 'Use this example docstring.'
    assert getattr(example_function, '__wrapped__', None) is not None
