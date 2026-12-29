"""Test units for `timestamp()` function."""
from typing import TYPE_CHECKING

from legion import timestamp

from .helpers import CallableSpy, stub_returning

if TYPE_CHECKING:
    import pytest


# pylint: disable-next=unused-variable
def test_timestamp_forwards_format_to_strftime(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    format_string = 'Example timestamp template, will be ignored'
    time_string = '2084-07-07 06:54:54.9'  # TMA-1

    strftime_spy = CallableSpy(stub_returning(time_string))

    monkeypatch.setitem(timestamp.__globals__, 'strftime', strftime_spy)

    assert timestamp() == time_string
    assert timestamp(format_string) == time_string

    assert strftime_spy.calls == [
        (time_string, ('%Y%m%d_%H%M%S',), {}),
        (time_string, (format_string,), {}),
    ]
