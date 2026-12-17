"""Test suite for `excepthook()` and helpers."""
import linecache
import sys
import traceback
from traceback import FrameSummary, StackSummary
from typing import TYPE_CHECKING

import pytest

# pyright: reportPrivateUsage=false
from legion import (
    _format_exception,
    _get_exception_chain,
    _munge_exception_args,
    _munge_exception_traceback,
    excepthook,
)

from .helpers import CallableSpy

if TYPE_CHECKING:
    from types import TracebackType


@pytest.mark.parametrize(('code', 'expected'), [
    pytest.param(
        'raise ValueError',
        [
            ('ValueError', ''),
        ],
        id='plain_raise',
    ),
    pytest.param(
        'try:\n'
        '    raise ValueError\n'
        'except ValueError as e:\n'
        '   raise RuntimeError from e',
        [
            ('ValueError', ''),
            ('RuntimeError', ' __cause__ '),
        ],
        id='with_cause',
    ),
    pytest.param(
        'try:\n'
        '   raise ValueError\n'
        'except ValueError:\n'
        '   raise RuntimeError',
        [
            ('ValueError', ''),
            ('RuntimeError', '__context__'),
        ],
        id='with_context',
    ),
    pytest.param(
        'try:\n'
        '   raise ValueError\n'
        'except ValueError:\n'
        '   raise RuntimeError from None',
        [
            ('RuntimeError', ''),
        ],
        id='suppressed_exception',
    ),
    pytest.param(
        'first, second = ValueError(), RuntimeError()\n'
        'first.__cause__, second.__cause__ = second, first\n'
        'raise first',
        [
            ('RuntimeError', ''),
            ('ValueError', ' __cause__ '),
        ],
        id='cause_cycle',
    ),
    pytest.param(
        'looped = ValueError()\n'
        'looped.__context__ = looped\n'
        'raise looped',
        [
            ('ValueError', ''),
        ],
        id='self_context_cycle',
    ),
])
# pylint: disable-next=unused-variable
def test__get_exception_chain(code: str, expected: list[tuple[str, str]]) -> None:
    """Test `_get_exception_chain()`."""
    with pytest.raises((ValueError, RuntimeError)) as raised:
        exec(code)  # ruff: ignore[S102]  # pylint: disable=exec-used

    chain = _get_exception_chain(raised.value)

    assert [(type(exception).__name__, marker) for (exception, marker) in chain] == expected


@pytest.mark.parametrize('exception_type', [
    pytest.param(
        KeyboardInterrupt,
        id='baseline',
    ),
    pytest.param(
        type('CustomInterrupt', (KeyboardInterrupt,), {}),
        id='subclass',
    ),
])
# pylint: disable-next=unused-variable
def test_keyboard_interrupt_handling(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    exception_type: type[KeyboardInterrupt],
) -> None:
    """Test `KeyboardInterrupt` handling."""
    original_excepthook_spy = CallableSpy(lambda *_: None)
    monkeypatch.setattr(sys, '__excepthook__', original_excepthook_spy)
    exception = exception_type()

    excepthook(exception_type, exception, None)

    assert original_excepthook_spy.call_count == 1
    assert original_excepthook_spy.calls[0][1] == (exception_type, exception, None)
    assert not caplog.records


@pytest.mark.parametrize(('exception', 'expected'), [
    pytest.param(
        Exception('A string value', 42, 137.036, True),  # ruff: ignore[FBT003]
        [
            ('  str', 'A string value'),
            ('  int', 42),
            ('float', 137.036),
            (' bool', True),
        ],
        id='baseline_args',
    ),
    pytest.param(
        Exception(),
        [],
        id='void_args',
    ),
    pytest.param(
        Exception(None),
        [('NoneType', None)],
        id='none_args',
    ),
    pytest.param(
        Exception(''),
        [('str', '')],
        id='empty_args',
    ),
    pytest.param(
        Exception(' \n \t '),
        [('str', ' \n \t ')],
        id='whitespace_args',
    ),
])
# pylint: disable-next=unused-variable
def test__munge_exception_args(exception: Exception, expected: list[tuple[str, object]]) -> None:
    """Test `_munge_exception_args()`."""
    assert _munge_exception_args(exception) == [(label, repr(value)) for (label, value) in expected]


# pylint: disable-next=unused-variable
def test__munge_exception_args_oserror(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test `_munge_exception_args()` `OSError` handling."""
    k1 = 'A key'
    v1 = 'A value'
    k2 = 'Another key'
    v2 = None

    def mock_munge_oserror(_: OSError) -> dict[str, str | None]:
        return {k1: v1, k2: v2}

    munge_oserror_spy = CallableSpy(mock_munge_oserror)
    monkeypatch.setattr('legion.munge_oserror', munge_oserror_spy)

    exception = FileNotFoundError()

    result = _munge_exception_args(exception)

    assert munge_oserror_spy.call_count == 1
    assert munge_oserror_spy.calls[0][1] == (exception,)
    assert result == [
        (k1.rjust(len(k2)), repr(v1)),
        (k2, repr(v2)),
    ]


@pytest.mark.parametrize(('frames', 'expected'), [
    pytest.param(
        [],  # This tests `None` tracebacks, too.
        [],
        id='no_frames',
    ),
    pytest.param(
        [FrameSummary('example_file.py', 42, 'example_func', line='example_line_of_code')],
        [('example_file.py', '42', 'example_func', 'example_line_of_code')],
        id='single_frame',
    ),
    pytest.param(
        [
            FrameSummary('example_file_1.py',  42, 'example_func_1', line='example_line_of_code_1'),
            FrameSummary('example_file_2.py',  73, 'example_func_2', line='example_line_of_code_2'),
            FrameSummary('example_file_3.py', 137, 'example_func_3', line='example_line_of_code_3'),
        ],
        [
            ('example_file_1.py',  '42', 'example_func_1', 'example_line_of_code_1'),
            ('example_file_2.py',  '73', 'example_func_2', 'example_line_of_code_2'),
            ('example_file_3.py', '137', 'example_func_3', 'example_line_of_code_3'),
        ],
        id='multiple_frames',
    ),
    pytest.param(
        [FrameSummary('example_file.py', None, 'example_func', line='example_line_of_code')],
        [('example_file.py', '1', 'example_func', 'example_line_of_code')],
        id='none_lineno',
    ),
    pytest.param(
        [FrameSummary('example_file.py', 0, 'example_func', line='example_line_of_code')],
        [('example_file.py', '1', 'example_func', 'example_line_of_code')],
        id='zero_lineno',
    ),
    pytest.param(
        [FrameSummary('example_file.py', 42, 'example_func')],
        [('example_file.py', '42', 'example_func', '')],
        id='no_source',
    ),
])
# pylint: disable-next=unused-variable
def test__munge_exception_traceback(
    monkeypatch: pytest.MonkeyPatch,
    frames: list[FrameSummary],
    expected: list[tuple[str, str, str, str]],
) -> None:
    """Test `_munge_exception_traceback()`."""
    def mock_extract_tb (_: TracebackType) -> StackSummary:
        return StackSummary.from_list(frames)
    monkeypatch.setattr(traceback, 'extract_tb', mock_extract_tb)
    assert _munge_exception_traceback(Exception()) == expected


@pytest.mark.parametrize(('lines', 'expected'), [
    pytest.param(
        [
            'This line is ignored',
            'First line of code',
            'Second line of code',
            'Third line of code',
            'This line is ignored',
        ],
        'First line of codeSecond line of codeThird line of code',
        id='baseline',
    ),
    pytest.param(
        [],
        '_code_',
        id='empty_cache',
    ),
])
# pylint: disable-next=unused-variable
def test__munge_exception_traceback_linecache(monkeypatch: pytest.MonkeyPatch, lines: list[str], expected: str) -> None:
    """Test `_munge_exception_traceback()` `linecache` handling."""
    def mock_extract_tb (_: TracebackType) -> StackSummary:
        return StackSummary.from_list([FrameSummary('example_file.py', 2, 'example_func', end_lineno=4, line='_code_')])
    monkeypatch.setattr(traceback, 'extract_tb', mock_extract_tb)

    def mock_getlines(filename: str, *_: object) -> list[str]:
        assert filename == 'example_file.py'
        return lines
    monkeypatch.setattr('linecache.getlines', mock_getlines)

    assert _munge_exception_traceback(Exception()) == [('example_file.py', '2', 'example_func', expected)]


@pytest.mark.parametrize(('marker', 'excmsg', 'expected'), [
    pytest.param(
        '',
        '',
        '* Exception',
        id='empty_header',
    ),
    pytest.param(
        'A marker',
        '',
        '* [A marker] Exception',
        id='header_is_marker',
    ),
    pytest.param(
        '',
        'An exception message.',
        '* Exception: An exception message.',
        id='header_is_excmsg',
    ),
    pytest.param(
        'Another marker',
        'Another exception message.',
        '* [Another marker] Exception: Another exception message.',
        id='header_has_both',
    ),
])
# pylint: disable-next=unused-variable
def test__format_exception_header(marker: str, excmsg: str, expected: str) -> None:
    """Test `_format_exception()` header handling."""
    exception = Exception(excmsg) if excmsg else Exception()
    header = _format_exception(exception, marker).splitlines()[0]
    assert header == expected


@pytest.mark.parametrize(('args', 'expected'), [
    pytest.param(
        [
            ('argument', 'a string value'),
            ('NoneType', None),
            ('empty_str', ''),
            ('number', 137.036),
        ],
        (
            "  argument: 'a string value'\n"
            '  NoneType: None\n'
            "  empty_str: ''\n"
            '  number: 137.036\n'
            '\n'
        ),
        id='baseline',
    ),
    pytest.param(
        [],
        '',
        id='empty_args',
    ),
    pytest.param(
        [
            ('a_bit_longer_label', 'one value'),
            ('   a_shorter_label', 'another value'),
        ],
        (
            "  a_bit_longer_label: 'one value'\n"
            "     a_shorter_label: 'another value'\n"
            '\n'
        ),
        id='honor_padding',
    ),
])
# pylint: disable-next=unused-variable
def test__format_exception_args(monkeypatch: pytest.MonkeyPatch, args: list[tuple[str, object]], expected: str) -> None:
    """Test `_format_exception()` exception arguments handling."""
    def mock_munge_exception_args(*_: object) -> list[tuple[str, object]]:
        return [(label, repr(value)) for (label, value) in args]
    monkeypatch.setattr('legion._munge_exception_args', mock_munge_exception_args)

    result = _format_exception(Exception(), '')

    assert result.split('\n')[1:] == expected.split('\n')


@pytest.mark.parametrize(('frames', 'expected'), [
    pytest.param(
        [('example_file.py', '42', 'example_func', 'example_line_of_code')],
        (
            '  > example_file.py:\n'
            '    42, example_func: example_line_of_code\n'
        ),
        id='baseline',
    ),
    pytest.param(
        [],
        '',
        id='empty_traceback',
    ),
    pytest.param(
        [('example_file.py', '42', 'example_func', '')],
        (
            '  > example_file.py:\n'
            '    42, example_func\n'
        ),
        id='no_source',
    ),
    pytest.param(
        [
            ('example_file_1.py',  '42', 'example_func_1', 'example_line_of_code_1'),
            ('example_file_1.py',  '73', 'example_func_1', 'example_line_of_code_2'),
            ('example_file_1.py', '137', 'example_func_1', 'example_line_of_code_3'),
            ('example_file_2.py',  '42', 'example_func_2', 'example_line_of_code_1'),
            ('example_file_2.py',  '73', 'example_func_2', 'example_line_of_code_2'),
            ('example_file_2.py', '137', 'example_func_2', 'example_line_of_code_3'),
            ('example_file_1.py',  '42', 'example_func_1', 'example_line_of_code_1'),
            ('example_file_1.py',  '73', 'example_func_1', 'example_line_of_code_2'),
            ('example_file_1.py', '137', 'example_func_1', 'example_line_of_code_3'),
        ],
        (
            '  > example_file_1.py:\n'
            '    42, example_func_1: example_line_of_code_1\n'
            '    73, example_func_1: example_line_of_code_2\n'
            '    137, example_func_1: example_line_of_code_3\n'
            '  > example_file_2.py:\n'
            '    42, example_func_2: example_line_of_code_1\n'
            '    73, example_func_2: example_line_of_code_2\n'
            '    137, example_func_2: example_line_of_code_3\n'
            '  > example_file_1.py:\n'
            '    42, example_func_1: example_line_of_code_1\n'
            '    73, example_func_1: example_line_of_code_2\n'
            '    137, example_func_1: example_line_of_code_3\n'
        ),
        id='multiple_files',
    ),
])
# pylint: disable-next=unused-variable
def test__format_exception_traceback(
    monkeypatch: pytest.MonkeyPatch,
    frames: list[tuple[str, str, str, str]],
    expected:str,
) -> None:
    """Test `_format_exception()` exception traceback handling."""
    def mock_munge_exception_traceback(*_: object) -> list[tuple[str, str, str, str]]:
        return frames
    monkeypatch.setattr('legion._munge_exception_traceback', mock_munge_exception_traceback)

    result = _format_exception(Exception(), '')

    assert result.split('\n')[1:] == expected.split('\n')


# pylint: disable-next=unused-variable
def test_excepthook(caplog: pytest.LogCaptureFixture) -> None:
    """Test `excepthook()` end to end, without mocks."""
    value_error_message = 'A ValueError was raised'
    value_error_value = object()
    runtime_error_message = 'A RuntimeError was raised'

    def raise_chain() -> None:
        try:
            raise ValueError(value_error_message, value_error_value)  # ruff: ignore[TRY301]
        except ValueError as exception:
            raise RuntimeError(runtime_error_message) from exception

    with pytest.raises(RuntimeError) as raised:
        raise_chain()

    assert raised.value.__cause__ is not None
    assert raised.value.__cause__.__traceback__ is not None
    assert raised.tb.tb_next is not None

    raise_lineno = raised.value.__cause__.__traceback__.tb_lineno
    chain_lineno = raised.tb.tb_next.tb_lineno

    default_heading = 'Unhandled exception'  # Hardcoded on purpose!
    custom_heading = 'Custom heading'  # Hardcoded on purpose!
    expected = '\n'.join((
        default_heading,
        f' * ValueError: ({value_error_message!r}, {value_error_value})',
        f'      str: {value_error_message!r}',
        f'   object: {value_error_value}',
        '',
        f'   > {__file__}:',
        f'     {raise_lineno}, {raise_chain.__name__}: {linecache.getline(__file__, raise_lineno).strip()}',
        '',
        f' * [ __cause__ ] RuntimeError: {runtime_error_message}',
        f'   str: {runtime_error_message!r}',
        '',
        f'   > {__file__}:',
        f'     {raised.tb.tb_lineno}, {test_excepthook.__name__}: {raise_chain.__name__}()',
        f'     {chain_lineno}, {raise_chain.__name__}: {linecache.getline(__file__, chain_lineno).strip()}',
    ))

    excepthook(raised.type, raised.value, raised.tb)
    excepthook(raised.type, raised.value, raised.tb, heading=custom_heading)

    default_record, custom_record = caplog.records
    assert (default_record.name, default_record.levelname) == ('legion', 'ERROR')
    assert default_record.getMessage() == expected
    assert custom_record.getMessage() == expected.replace(default_heading, custom_heading, 1)
