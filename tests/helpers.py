"""Helpers for test units."""
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any, NoReturn


# pylint: disable-next=unused-variable
REQUIRES_WIN32 = f'Requires the win32 platform (running on {sys.platform})'


# pylint: disable-next=unused-variable,too-few-public-methods
class CallableSpy[**P, R]:
    """Generic spy pattern for callables.

    Every call is counted, whether *target* returns or raises. Calls
    that return are recorded in `calls` and calls that raise are
    recorded in `exceptions`.
    """

    def __init__(self, target: Callable[P, R]) -> None:
        """."""
        self.target = target

        self.call_count: int = 0
        self.calls: list[tuple[R, tuple[Any, ...], dict[str, Any]]] = []
        self.exceptions: list[BaseException] = []

    @property
    def called(self) -> bool:
        """Whether *target* has been called at least once."""
        return self.call_count > 0

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        """Call the target and register information about the call."""
        self.call_count += 1

        try:
            return_value = self.target(*args, **kwargs)
        except BaseException as exception:
            self.exceptions.append(exception)
            raise

        self.calls.append((return_value, args, kwargs))
        return return_value


# pylint: disable-next=unused-variable
def stub_returning[R](value: R) -> Callable[..., R]:
    """Create a stub that always yields *value*.

    The returned stub admits but ignores `*args` and `**kwargs`.
    """
    def _constant(*_args: object, **_kwargs: object) -> R:
        return value

    return _constant


# pylint: disable-next=unused-variable
def stub_raising(exception: type[BaseException] | BaseException) -> Callable[..., NoReturn]:
    """Create a stub that always raises *exception*.

    The returned stub admits but ignores `*args` and `**kwargs`.
    """
    def _raise(*_args: object, **_kwargs: object) -> NoReturn:
        raise exception

    return _raise
