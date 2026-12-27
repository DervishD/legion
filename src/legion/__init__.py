"""# legion

*`v{}` · [GitHub]({})*

> 'What is your name?'<br>
> 'My name is Legion,' he replied, 'for we are many.'

Since this is many, it's *legion*. This package (currently, a single
module) contains miscellaneous functions and constants used in some of
the maintenance scripts of my private system. It is shared publicly in
case the code is useful to others.

## API reference
{}
"""  # ruff: ignore[D400,D415]
import ast
import contextlib
from copy import deepcopy
from dataclasses import dataclass, field
from enum import auto, IntEnum
from errno import errorcode
import functools
from inspect import cleandoc, getsource
from itertools import pairwise
import linecache
import logging
from logging.config import dictConfig
from os import environ, fsdecode
from pathlib import Path
import re
import subprocess
import sys
from textwrap import indent
from time import strftime
import tomllib
import traceback as tb
from typing import cast, TextIO, TYPE_CHECKING

from .about import REPOSITORY, VERSION

if sys.platform == 'win32':
    from ctypes import byref, c_uint, create_unicode_buffer, Structure, windll
    from ctypes.wintypes import BYTE, DWORD, LPWSTR, MAX_PATH as _MAX_PATH_LEN, WORD
    from msvcrt import get_osfhandle, getch

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from io import TextIOWrapper
    from types import TracebackType
    from typing import Any, LiteralString


__all__: list[str] = [
    'LegionLogger',
    'docs',
    'ensure_utf8_output',
    'excepthook',
    'format_message',
    'format_oserror',
    'get_credentials',
    'get_desktop_path',
    'get_logger',
    'get_project_metadata',
    'munge_oserror',
    'run',
    'timestamp',
    'wait_for_keypress',
]


class LegionLogger(logging.Logger):
    """Highly opinionated, extended logger.

    Drop-in replacement for `logging.Logger` with indentation support,
    multiline records and a simple but powerful configuration helper.

    It is intentionally opinionated about how logging should work, and
    although it provides a convenient configuration helper, it enforces
    a specific application-level logging model. For this reason, it is
    generally not suitable for reusable library modules. Its intended
    audience is applications, where authoritative logging configuration
    and consistent output are desirable.

    Example usage:
    ```python
    import logging
    import legion

    # Option 1: Replace the default Logger class globally.
    # Using `logging.setLoggerClass()` affects *all* subsequent
    # `logging.getLogger()` calls!
    logging.setLoggerClass(legion.LegionLogger)
    logger = logging.getLogger(__name__)

    # Option 2: Use the `legion`-provided shortcut.
    logger = legion.get_logger(__name__)

    # Then configure the logger with default or custom settings:
    logger.config()  # Check the method documentation below for details.

    ```

    The following members differ from or extend `logging.Logger`:
    """

    _LEVELNAME_MAX_LEN = len(max(logging.getLevelNamesMapping(), key=len))
    _LEVELNAME_SEPARATOR = '|'
    _INCREASE_INDENT_SYMBOL = '+'
    _DECREASE_INDENT_SYMBOL = '-'
    _INDENT_CHAR = ' '
    _FORMAT_STYLE = '{'

    TIMESTAMP_FORMAT = '%Y%m%d_%H%M%S'
    """`strftime()` format for `{asctime}` in log records."""

    SHORT_FORMAT = '{asctime} {indentation}{message}'
    """Default logging record format for the main log file."""

    CONSOLE_FORMAT = '{indentation}{message}'
    """Default logging record format for console output."""

    LONG_FORMAT = (
        '{asctime}.{msecs:04.0f} '
        f'{{levelname:{_LEVELNAME_MAX_LEN}}} '
        f'{_LEVELNAME_SEPARATOR} '
        '{indentation}{funcName}() {message}'
    )
    """Default logging record format for the full log file."""

    def __init__(self, name: str, level: int = logging.NOTSET) -> None:
        """Initialize logger with a *name* and an optional *level*."""
        super().__init__(name, level)
        self.indent_level: int = 0
        self.indentation: str = ''

    def makeRecord(self, *args: Any, **kwargs: Any) -> logging.LogRecord:  # ruff: ignore[ANN401,N802]
        """Create a new logging record with indentation.

        Used internally by logger objects to support indentation, it can
        also be called manually if needed.
        """
        record = super().makeRecord(*args, **kwargs)
        record.indentation = self.indentation
        return record

    def set_indent(self, level: int) -> None:
        """Set the current logging indentation to *level*.

        *level* can be any positive integer or zero.

        For any other value, `ValueError` is raised.
        """
        if type(level) is not int:  # pylint: disable=unidiomatic-typecheck
            raise ValueError(level)
        self._set_indent_level(level)

    def indent(self) -> None:
        """Increment the current logging indentation level."""
        self._set_indent_level(self._INCREASE_INDENT_SYMBOL)

    def dedent(self) -> None:
        """Decrement the current logging indentation level."""
        self._set_indent_level(self._DECREASE_INDENT_SYMBOL)

    def _set_indent_level(self, level: int | LiteralString) -> None:
        """Set current logging indentation to *level*.

        If *level* is:
        - `INCREASE_INDENT_SYMBOL` string, indentation is increased
        - `DECREASE_INDENT_SYMBOL` string, indentation is decreased
        - Any integer `>=0`, indentation is set to that value

        For any other value, `ValueError` is raised.

        Not for public usage, use `self.set_indent(level)` instead.
        """
        if level == self._INCREASE_INDENT_SYMBOL:
            self.indent_level += 1
        elif level == self._DECREASE_INDENT_SYMBOL:
            self.indent_level = max(0, self.indent_level - 1)
        elif isinstance(level, int) and level >= 0:
            self.indent_level = level
        else:
            raise ValueError(level)
        self.indentation = self._INDENT_CHAR * self.indent_level

    def config(self, *,  # pylint: disable=too-many-arguments  # ruff: ignore[PLR0913]
        full_log_output: str | Path | None = None,
        main_log_output: str | Path | None = None,
        console: bool = True,
        full_log_format: str = LONG_FORMAT,
        main_log_format: str = SHORT_FORMAT,
        console_format: str = CONSOLE_FORMAT,
    ) -> None:
        """Configure the logger.

        This is an **authoritative, application-level setup call** that
        replaces any existing root logger configuration. It should be
        called **once and early** in the application lifecycle, before
        any other logging setup has been established.

        With the default configuration, the behavior of the logger is as
        follows:
        - **File logging**
            - *full_log_output*: receives *all* messages in a detailed
                format (including a timestamp and some debugging info).
            - *main_log_output*: receives messages which have a severity
                of `logging.INFO` or higher, with a simpler format but
                also timestamped.
            - If a path is `None` or empty, the file is not created.
        - **Console logging** (if *console* is `True`):
            - No timestamps are included in the messages.
            - Messages with a severity of exactly `logging.INFO` go to
                the standard output stream.
            - Messages with a severity of `logging.WARNING` or higher go
                to the standard error stream.
        - If both file paths are `None` (or empty), **and** *console*
            is `False`, then **NO LOGGING OUTPUT IS PRODUCED AT ALL**.

        The default record formats can be overridden with:
        - *full_log_format*: format for the *full_log_output* file.
        - *main_log_format*: format for the *main_log_output* file.
        - *console_format*: format for the console streams.

        The formats are `str.format()`-style (`{`) and can reference any
        standard `logging.LogRecord` attribute plus `indentation`, that
        is, the current indentation string as set by `self.set_indent()`
        or the `self.indent()`/`self.dedent()` methods.

        The respective defaults for these formats are the `LONG_FORMAT`,
        `SHORT_FORMAT` and `CONSOLE_FORMAT` class attributes. They are
        bound when the method is defined, so reassigning the attributes
        does not change the formats used by this method.

        The logging record timestamps, the `{asctime}` placeholder, use
        the format specified by the `TIMESTAMP_FORMAT` class attribute.
        It is read when this method is called.

        The logger is set up by passing the configuration built from the
        arguments to `logging.dictConfig()`, so if the configuration is
        ill-formed, for example because of a non-writeable output path
        or an invalid format string, the standard library function will
        raise an exception.

        **Note**: the previous logging configuration is already cleared
        when an exception is raised by `logging.dictConfig()`, so even
        if those exceptions are caught, the logging system will probably
        not be usable unless configured again.
        """
        formatters: dict[str, Any] = {}
        handlers: dict[str, Any] = {}
        output_config: list[tuple[dict[str, Any], dict[str, Any]]] = []

        file_handler_common_config: dict[str, Any] = {
            'class': logging.FileHandler,
            'mode': 'w',
            'encoding': 'utf-8',
        }
        console_handler_common_config: dict[str, Any] = {
            '()': _LateBindingStreamHandler,
        }

        if full_log_output:
            output_config.append(self._build_output_config('full_log', full_log_format, logging.NOTSET,
                file_handler_common_config | {
                    'filename': full_log_output,
                },
            ))

        if main_log_output:
            output_config.append(self._build_output_config('main_log', main_log_format, logging.INFO,
                file_handler_common_config | {
                    'filename': main_log_output,
                },
            ))

        if console:
            output_config.append(self._build_output_config('stdout', console_format, logging.NOTSET,
                console_handler_common_config | {
                    'stream_name': 'stdout',
                    'filters': [lambda record: cast('logging.LogRecord', record).levelno == logging.INFO],
                },
            ))
            output_config.append(self._build_output_config('stderr', console_format, logging.WARNING,
                console_handler_common_config | {
                    'stream_name': 'stderr',
                },
            ))

        for formatter, handler in output_config:
            formatters.update(formatter)
            handlers.update(handler)

        if not handlers:
            handlers['null_handler'] = {'class': logging.NullHandler}

        dictConfig({
            'version': 1,
            'disable_existing_loggers': False,
            'formatters': formatters,
            'handlers': handlers,
            'loggers': {'': {'level': logging.NOTSET, 'handlers': list(handlers)}},
        })

    def _build_output_config(
        self,
        tag: str,
        format_string: str,
        logging_level: int,
        handler_settings: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Build the formatter and handler configuration for one output.

        The *tag* string is used to build both the name of the formatter
        (`<tag>_formatter`) and the handler (`<tag>_handler`).

        The handler's logging level is set to *logging_level*.

        The *handler_settings* dictionary holds whatever is specific to
        the configuration of the handler type for this output. It does
        **NOT** override other handler settings, like *logging_level* or
        the handler's automatically assigned name.
        """
        formatter_name = f'{tag}_formatter'
        handler_name = f'{tag}_handler'

        formatter = {
            formatter_name: {
                '()': _MultilineLogRecordFormatter,
                'style': self._FORMAT_STYLE,
                'format': format_string,
                'datefmt': self.TIMESTAMP_FORMAT,
            },
        }
        handler = {
            handler_name: {
                **handler_settings,
                'formatter': formatter_name,
                'level': logging_level,
            },
        }
        return formatter, handler


class _LateBindingStreamHandler(logging.StreamHandler[TextIO]):
    """Late-bindable `logging.StreamHandler`."""

    def __init__(self, stream_name: str) -> None:
        """."""
        super().__init__()
        self.stream_name = stream_name
    @property
    def stream(self) -> TextIO:
        """Get the current stream object."""
        return cast('TextIO', getattr(sys, self.stream_name))
    @stream.setter
    def stream(self, _: TextIO) -> None:  # pyright: ignore[reportIncompatibleVariableOverride]
        pass


class _MultilineLogRecordFormatter(logging.Formatter):
    """Simple custom logging formatter with multiline support."""

    def format(self, record: logging.LogRecord) -> str:
        """Format multiline records.

        They are processed so they look like multiple, separate records:
        every line of the formatted record, including tracebacks, gets a
        preamble consisting of any contents the format places before the
        message (timestamp, level, function name, indentation, etc.). If
        there is no such contents, no preamble is added.

        Leading whitespace is kept, but trailing whitespace is stripped
        from every line, and a record with an empty message gives a line
        with just its preamble, also stripped.

        They support the `indentation` format placeholder. Records that
        do not have it, such as foreign ones, get an empty one.
        """
        if not hasattr(record, 'indentation'):
            record.indentation = ''

        preamble = super().format(logging.makeLogRecord({
            **record.__dict__,
            'msg': '',
            'args': None,
            'exc_info': None,
            'exc_text': None,
            'stack_info': None,
        }))

        formatted_record = super().format(record)
        if formatted_record.startswith(preamble):
            body = formatted_record[len(preamble):]
        else:
            preamble = ''
            body = formatted_record
        return '\n'.join(f'{preamble}{line}'.rstrip() for line in body.split('\n'))


def get_logger(name: str) -> LegionLogger:
    """Get a `legion.LegionLogger` instance with the specified *name*.

    Unlike with `logging.getLogger()`, the argument is **not** optional,
    so the root logger is **never** returned by default.

    This function registers `legion.LegionLogger` as the default logger
    class so no matter how many other logger classes are registered, the
    returned logger type is guaranteed to be `legion.LegionLogger`.

    This is a convenience function to avoid having to register the class
    by hand, instantiate the logger, restore the previous class, etc.

    If a logger named *name* already exists in the logging registry, but
    under a different class, it raises `TypeError`. This can happen if,
    for some reason, `logging.getLogger()` (or a different logger class)
    is used to create a logger with the same name *before* this function
    was called. The exception argument in this case is the actual fully
    qualified type of the existing logger.
    """
    previous = logging.getLoggerClass()
    logging.setLoggerClass(LegionLogger)
    logger = None
    try:
        logger = logging.getLogger(name)
    finally:
        logging.setLoggerClass(previous)

    if not isinstance(logger, LegionLogger):
        wrong_type = f'{type(logger).__module__}.{type(logger).__name__}'
        raise TypeError(wrong_type)
    return logger


def excepthook(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_traceback: TracebackType | None,
    *,
    heading: str = 'Unhandled exception',
) -> None:
    """Log diagnostic information about unhandled exceptions.

    Intended for use as the default exception hook via `sys.excepthook`,
    either directly, via `functools.partial()`, or through an equivalent
    mechanism.

    Diagnostic information about the unhandled exception is logged using
    the *exc_type*, *exc_value*, and *exc_traceback* arguments.

    The output is formatted as follows: the first line consists of the
    *heading*. Any remaining information is logged on subsequent lines
    as needed, with a default indentation.

    If no *heading* is provided, a default string is used instead.

    Additional information is taken from the tuple of arguments passed
    to the exception constructor, with one entry per line, including the
    type and the value for each argument.

    For `OSError` (and derived) exceptions these arguments are not very
    informative, so the specific attributes of this exception family are
    logged instead, one per line.

    Finally, a traceback is included if available.

    `KeyboardInterrupt` exceptions are not logged. Instead, the default
    exception hook is called, to keep the keyboard interrupt behavior.
    """
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    chain = _get_exception_chain(exc_value)
    message = ''
    for exc, chain_marker in chain:
        message += _format_exception(exc, chain_marker) + '\n'

    logger = get_logger(__name__)
    logger.error(format_message(heading, message.rstrip()))


def _get_exception_chain(exc: BaseException) -> list[tuple[BaseException, str]]:
    """Get an exception chain from *exc*.

    Return a list with one item per exception in *exc* chain. The chain
    is reversed, so the first element in the returned chain is the last
    exception in *exc* chain, the root cause for the chain. This is so
    the returned chain is expressed in *chronological* order, with the
    cause first, instead of the Python's default *structural* order with
    the effect, the last unhandled exception, appears first.
    """
    chain: list[tuple[BaseException, str]] = []
    seen: set[int] = set()
    cause___marker = ' __cause__ '  # Both markers must have same length.
    context_marker = '__context__'  # Both markers must have same length.

    while id(exc) not in seen:
        seen.add(id(exc))  # Avoids technically 'impossible' cycles.

        if exc.__cause__ is not None:
            chain.append((exc, cause___marker))
            exc = exc.__cause__
        elif exc.__context__ is not None and not exc.__suppress_context__:
            chain.append((exc, context_marker))
            exc = exc.__context__
        else:
            chain.append((exc, ''))
            break

    chain.reverse()
    chain[0] = (chain[0][0], '')  # In a cycle, the first entry still carries a marker.
    return chain


# pylint: disable-next=too-many-locals
def _format_exception(exc: BaseException, chain_marker: str) -> str:
    """Format exception instance *exc* contents.

    Return a multiline string with the following items:
        - The exception type name, preceded by a *chain_marker* if it is
            the `__cause__` or `__context__` of the previous exception,
            and followed by a string representation of the exception.
        - The exception argument values, labelled.
        - The traceback.

    The string does **NOT** end in a newline character, every section is
    properly aligned and indented, and bullet-like markers are used for
    visual separation between items when needed. The actual format used
    is not relevant and no assumptions should be made about it.
    """
    exc_marker = '* '
    exc_indent = ' ' * len(exc_marker)
    tb_marker = '> '
    tb_indent = ' ' * len(tb_marker)
    exc_text = f'{exc}'.strip()

    formatted_exception = exc_marker
    formatted_exception += f'[{chain_marker}] ' if chain_marker else ''
    formatted_exception += type(exc).__name__
    formatted_exception += f': {exc_text}' if exc_text else ''
    formatted_exception += '\n'

    munged_exception_args = _munge_exception_args(exc)
    for label, value in munged_exception_args:
        formatted_exception += f'{exc_indent}{label}: {value}\n'
    formatted_exception += '\n' if munged_exception_args else ''

    current_frame_filename = None
    for filename, line, name, code in _munge_exception_traceback(exc):
        if current_frame_filename != filename:
            formatted_exception += f'{exc_indent}{tb_marker}{filename}:\n'
            current_frame_filename = filename
        formatted_exception += f'{exc_indent}{tb_indent}{line}, {name}{f': {code}' if code else ''}\n'
    return formatted_exception


def _munge_exception_args(exc: BaseException) -> list[tuple[str, str]]:
    """Process arguments from exception instance *exc*.

    Return a list with one item per processed argument. Can be empty if
    the exception instance does not have arguments. Each item is a tuple
    containing a label for the argument and its value, as strings.

    Labels are left-padded with spaces so they all have the same length.
    The labels are the canonical names of the argument types, except for
    `OSError` instances (and subclasses), where the labels are the names
    of the arguments rather than their types.

    Values are the printable representation of the argument objects, as
    returned by `repr()`.
    """
    if isinstance(exc, OSError):
        munged = munge_oserror(exc)
        labels = munged.keys()
        values = munged.values()
    else:
        labels = tuple(type(value).__name__ for value in exc.args)
        values = exc.args

    label_maxlen = max((len(label) for label in labels), default=0)

    munged_args: list[tuple[str, str]] = []
    for label, value in zip(labels, values, strict=True):
        munged_args.append((f'{label:>{label_maxlen}}', repr(value)))

    return munged_args


def _munge_exception_traceback(exc: BaseException) -> list[tuple[str, str, str, str]]:
    """Process traceback from exception instance *exc*.

    Return a list with one item per frame. Can be empty if no traceback
    is present in the exception instance.

    Each item is a tuple containing the frame filename, the line number,
    the function name (or equivalent) and the source code for the frame
    if available (or an empty string if not). All elements are strings,
    including the frame line number.
    """
    munged_traceback: list[tuple[str, str, str, str]] = []
    for frame in tb.extract_tb(exc.__traceback__):
        frame.lineno = frame.lineno or 1
        source_code = ''.join([
            line.strip() for line in linecache.getlines(frame.filename)[frame.lineno-1:frame.end_lineno]
        ])
        munged_traceback.append((frame.filename, str(frame.lineno), frame.name, source_code or frame.line or ''))
    return munged_traceback


def format_message(
    heading: str,
    message: str,
    *,
    indentation: str = ' ',
) -> str:
    """Return a formatted message with an optional heading.

    The *heading* is normalized: trailing whitespace is stripped and any
    internal whitespace sequence is collapsed to a single space; leading
    whitespace is preserved.

    If both *heading* and *message* are non-empty (and do not consist of
    whitespace only), the *message* starts on the next line right after
    the *heading*.

    The *message* may span multiple lines, and each non-blank line is
    indented using *indentation* (a single space by default). Trailing
    whitespace is then removed from each line, while leading whitespace
    is preserved, which allows for custom indentation and spacing. For
    blank lines, trailing ones are removed but leading and internal ones
    are preserved.

    An empty string is returned when both *heading* and *message* are
    empty or whitespace-only.
    """
    output: list[str] = []
    if heading and not heading.isspace():
        output.append(re.sub(r'(?<=\S)(\s+)(?=\S)', ' ', heading.rstrip()))
    if message and not message.isspace():
        stripped_lines = [line.rstrip() for line in message.rstrip().splitlines()]
        output.append(indent('\n'.join(stripped_lines), indentation))
    return '\n'.join(output)


def format_oserror(context: str, exc: OSError) -> str:
    """Stringify `OSError` exception *exc* using *context*.

    *context* is typically used to indicate what exactly the caller was
    doing when the exception was raised.
    """
    munged = munge_oserror(exc)

    # pylint: disable-next=unidiomatic-typecheck
    exc_label = 'OSError' if type(exc) is OSError else f'OS.{type(exc).__name__}'
    paths = f"'{munged['filename1']}'{f" -> '{munged['filename2']}'" if munged['filename2'] else ''}"
    return f'{exc_label} [{munged['errcodes']}] {context} {paths}.\n{munged['strerror']}.'


def munge_oserror(exc: OSError) -> dict[str, str | None]:
    """Process `OSError` exception *exc*.

    Handle *exc*, an instance of `OSError` or of a subclass, and return
    a dictionary with the attributes obtained from the instance.

    The keys and descriptions of the retrieved attributes are:
    - `errcodes: str`: the `errno` and `winerror` codes
    - `strerror: str`: the error message string, normalized (see below)
    - `filename1: str`: the first filename involved in the exception
    - `filename2: str`: the second filename involved in the exception

    Attributes are not guaranteed to exist, and in that case, the stored
    value will be `None`, to make the dictionary easier to process, for
    example when replacing missing values with a marker, etc.

    **Note**: the `errno` and `winerror` codes are combined with a slash
    character if both are present.

    **Note**: the returned error message is normalized if present. The
    first letter is uppercased and the final period (if any) is removed.

    **Note**: there may be zero, one, or two paths involved depending on
    the operation which caused the exception to be raised.
    """
    exc_errno = None
    exc_winerror = None
    exc_errorcodes = None
    exc_message = None

    with contextlib.suppress(AttributeError):
        exc_winerror = f'WinError{exc.winerror}' if exc.winerror else ''

    with contextlib.suppress(KeyError):
        exc_errno = errorcode[exc.errno or -1]

    if exc_errno and exc_winerror:
        exc_errorcodes = f'{exc_errno}/{exc_winerror}'
    exc_errorcodes = exc_errorcodes or exc_errno or exc_winerror or None

    if exc.strerror and (normalized_message := exc.strerror.rstrip('.')):
        exc_message = f'{normalized_message[0].upper()}{normalized_message[1:]}'

    return {
        'errcodes': exc_errorcodes,
        'strerror': exc_message,
        'filename1': fsdecode(exc.filename) if isinstance(exc.filename, bytes) else exc.filename,
        'filename2': fsdecode(exc.filename2) if isinstance(exc.filename2, bytes) else exc.filename2,
    }


def docs() -> str:
    """Return this module's docs rendered in Markdown format."""
    if __doc__ is None:
        raise RuntimeError

    docs_collector = _APIDocsCollector()
    docs_collector.visit(ast.parse(getsource(sys.modules[__name__])))

    return _unwrap_markdown(__doc__).format(VERSION, REPOSITORY, docs_collector.get_collected_docs())


class _APIDocsCollector(ast.NodeVisitor):
    """AST visitor for collecting API documentation data.

    It gets the data by calling its `visit()` method on a parsed tree as
    returned by `ast.parse()`.

    Its `get_collected_docs()` method generates the documentation which
    has been collected so far.
    """

    def __init__(self) -> None:
        """Initialize."""
        self._import_mapping: dict[str, str] = {}
        self._function_docrecords: list[_FunctionDocRecord] = []
        self._class_docrecords: list[_ClassDocRecord] = []
        self._current_class_docrecord: _ClassDocRecord | None = None

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # pylint: disable=invalid-name
        """Visit Import node."""
        if node.level:
            return

        for alias in node.names:
            self._import_mapping[alias.asname or alias.name] = f'{node.module}.{alias.name}'

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # pylint: disable=invalid-name
        """Visit ClassDef node."""
        if node.name.startswith('_') or node.name not in __all__ or self._current_class_docrecord is not None:
            return

        self._current_class_docrecord = _ClassDocRecord(
            name=node.name,
            type_parameters=[self._qualify_names(parameter) for parameter in node.type_params],
            docstring=ast.get_docstring(node) or '',
            attributes=self._collect_class_attributes(node),
        )

        self._class_docrecords.append(self._current_class_docrecord)
        self.generic_visit(node)
        self._current_class_docrecord = None

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:  # pylint: disable=invalid-name
        """Visit FunctionDef node."""
        if node.name.startswith('_') or (node.name not in __all__ and self._current_class_docrecord is None):
            return

        decorators = {ast.unparse(decorator).rpartition('.')[2] for decorator in node.decorator_list}

        if decorators & {'setter', 'deleter'}:
            return

        if self._current_class_docrecord is not None and 'staticmethod' not in decorators:
            positional_arguments = node.args.posonlyargs or node.args.args
            if positional_arguments:
                positional_arguments.pop(0)  # Remove 'self' and 'cls' when appropriate.

        kind = _FunctionKind.PLAIN
        if 'property' in decorators:
            kind = _FunctionKind.PROPERTY
        elif isinstance(node, ast.AsyncFunctionDef):
            kind = _FunctionKind.ASYNC

        function_docrecord = _FunctionDocRecord(
            kind=kind,
            name=node.name,
            type_parameters=[self._qualify_names(parameter) for parameter in node.type_params],
            arguments=self._digest_arguments(node.args),
            return_annotation=self._qualify_names(node.returns),
            docstring=ast.get_docstring(node) or '',
        )

        if self._current_class_docrecord is None:
            self._function_docrecords.append(function_docrecord)
        else:
            self._current_class_docrecord.methods.append(function_docrecord)

    visit_AsyncFunctionDef = visit_FunctionDef  # ruff: ignore[N815]

    def get_collected_docs(self) -> str:
        """Get the docs retrieved so far."""
        function_docrecords = sorted(self._function_docrecords, key=lambda function_docrecord: function_docrecord.name)
        return ''.join(docrecord.to_markdown() for docrecord in self._class_docrecords + function_docrecords)

    def _collect_class_attributes(self, node: ast.ClassDef) -> list[_AttributeDocRecord]:
        """Collect the public attributes for the class in *node*."""
        if (class_object := globals().get(node.name)) is None:
            return []

        attribute_docrecords: list[_AttributeDocRecord] = []

        for statement, next_statement in pairwise([*node.body, None]):
            match statement:
                case ast.Assign(targets=[ast.Name(id=name)], value=value):
                    annotation = None
                case ast.AnnAssign(target=ast.Name(id=name), annotation=annotation, value=value):
                    pass
                case _:
                    continue

            if name.startswith('_'):
                continue

            match next_statement:
                case ast.Expr(value=ast.Constant(value=str() as text)) if text.strip():
                    pass
                case _:
                    msg = f'{node.name}.{name} has no docstring'
                    raise ValueError(msg)

            attribute_docrecords.append(_AttributeDocRecord(
                name=name,
                annotation=self._qualify_names(annotation),
                value= '' if value is None else repr(getattr(class_object, name)),
                docstring=cleandoc(text),
            ))

        return attribute_docrecords

    def _digest_arguments(self, arguments: ast.arguments) -> list[tuple[str, str, str]]:
        """Get digested information for all *arguments*.

        Return a list of tuples containing the name, type annotation and
        default value for all *arguments*. Both the type annotation and
        the default value are qualified.

        The returned values are strings, but they are not formatted. The
        only *synthetic* content is the `/` separator of positional only
        arguments, and prepending `*` to `args` and `**` to `kwargs`.
        """
        digested: list[tuple[str, str, str]] = []

        positional_arguments = arguments.posonlyargs + arguments.args
        positional_defaults = [None] * (len(positional_arguments) - len(arguments.defaults)) + arguments.defaults
        for position, argument in enumerate(zip(positional_arguments, positional_defaults, strict=True), 1):
            digested.append(self._digest_argument(*argument))
            if position == len(arguments.posonlyargs):
                digested.append(('/', '', ''))

        if arguments.vararg or arguments.kwonlyargs:
            name, annotation, default_value = self._digest_argument(arguments.vararg)
            digested.append((f'*{name}', annotation, default_value))

        for argument_node, default_expression_node in zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True):
            digested.append(self._digest_argument(argument_node, default_expression_node))

        if arguments.kwarg:
            name, annotation, default_value = self._digest_argument(arguments.kwarg)
            digested.append((f'**{name}', annotation, default_value))

        return digested

    def _digest_argument(self,
        argument: ast.arg | None,
        default_value_expression: ast.expr | None = None,
    ) -> tuple[str, str, str]:
        """Get digested information of a single function argument.

        The argument name and its type annotation are obtained from the
        *argument* node, and its default value comes from the expression
        in the *default_value_expression* node.

        Returns a tuple containing three strings with the digested name,
        annotation and default value for the argument, but they are not
        formatted.

        The annotation and default value are qualified, though.
        """
        if argument is None:
            return '', '', ''
        return argument.arg, self._qualify_names(argument.annotation), self._qualify_names(default_value_expression)

    def _qualify_names(self, expression: ast.expr | ast.type_param | None) -> str:
        """Unparse *expression* with all names fully qualified."""
        if expression is None:
            return ''

        for node in ast.walk(expression):
            if isinstance(node, ast.Name):
                node.id = self._import_mapping.get(node.id, node.id)

        return ast.unparse(expression)


class _FunctionKind(IntEnum):
    """Kind of function being documented."""  # ruff: ignore[D204]
    PLAIN = auto()
    ASYNC = auto()
    PROPERTY = auto()


@dataclass
class _FunctionDocRecord:
    """Function documentation record."""  # ruff: ignore[D204]
    kind: _FunctionKind
    name: str
    type_parameters: list[str]
    docstring: str
    arguments: list[tuple[str, str, str]]
    return_annotation: str

    def to_markdown(self) -> str:
        """Format the function documentation record to Markdown."""
        argument_subfragments: list[str] = []
        for name, annotation, default_value in self.arguments:
            annotation_fragment = f': {annotation}' if annotation else ''
            default_fragment = f' = {default_value}' if default_value else ''
            argument_subfragments.append(f'`{_indent_markdown(f'{name}{annotation_fragment}{default_fragment}')}')

        parameters_fragment = (
            (f'[{', '.join(self.type_parameters)}]' if self.type_parameters else '') +
            (f'(`\\\n{',`\\\n'.join(argument_subfragments)}`\\\n`)' if argument_subfragments else '()') +
            (f' -> {self.return_annotation}' if self.return_annotation else '')
        )
        property_marker = ''
        async_marker = ''
        match self.kind:
            case _FunctionKind.PLAIN:
                pass
            case _FunctionKind.ASYNC:
                async_marker = 'async '
            case _FunctionKind.PROPERTY:
                parameters_fragment = f': {self.return_annotation}' if self.return_annotation else ''
                property_marker = ' *[property]*'
            case _:
                pass

        signature = f'`{async_marker}{self.name}{parameters_fragment}`{property_marker}'
        docstring = f'\\\n{_unwrap_markdown(self.docstring)}' if self.docstring else ''
        return f'- {_indent_markdown(signature + docstring).lstrip()}\n'


@dataclass
class _AttributeDocRecord:
    """Class attribute documentation record."""  # ruff: ignore[D204]
    name: str
    annotation: str
    value: str
    docstring: str

    def to_markdown(self) -> str:
        """Format the attribute documentation record to Markdown."""
        annotation_fragment = f': {self.annotation}' if self.annotation else ''
        value_fragment = f' = {self.value}' if self.value else ''
        docstring_fragment = f'\\\n{_unwrap_markdown(self.docstring)}' if self.docstring else ''

        markdown = f'`{self.name}{annotation_fragment}{value_fragment}`{docstring_fragment}'

        return f'- {_indent_markdown(markdown).lstrip()}\n'


@dataclass
class _ClassDocRecord:
    """Class documentation record."""  # ruff: ignore[D204]
    name: str
    type_parameters: list[str]
    docstring: str
    attributes: list[_AttributeDocRecord] = field(default_factory=list[_AttributeDocRecord])
    methods: list[_FunctionDocRecord] = field(default_factory=list[_FunctionDocRecord])

    def to_markdown(self) -> str:
        """Format the class documentation record to Markdown."""
        return (
            f'- `{f'{self.name}[{', '.join(self.type_parameters)}]' if self.type_parameters else self.name}`' +
            (f'\\\n{_indent_markdown(_unwrap_markdown(self.docstring))}\n' if self.docstring else '\n') +
            ''.join(f'{_indent_markdown(member.to_markdown())}\n' for member in (*self.attributes, *self.methods))
        )


def _unwrap_markdown(markdown: str) -> str:  # ruff: ignore[C901]
    """Unwrap *markdown* formatted text.

    Remove line breaks from *markdown*, preserving Markdown formatting
    where possible, including lists, hard line breaks, paragraphs, etc.
    """
    unwrapped: list[str] = []
    paragraph = ''
    lines = iter(markdown.splitlines())
    for line in lines:
        rstripped_line = line.rstrip()

        if not rstripped_line:
            paragraph = f'{paragraph}{'\n' if paragraph else ''}'
            unwrapped.append(paragraph)
            paragraph = ''
        elif rstripped_line.endswith('<br>'):
            paragraph = f'{f'{paragraph}\n' if paragraph else ''}{rstripped_line.replace('<br>', '\\')}'
            unwrapped.append(paragraph)
            paragraph = ''
        elif rstripped_line.lstrip().startswith('- '):
            if paragraph:
                unwrapped.append(paragraph)
            paragraph = rstripped_line
        elif rstripped_line.lstrip().startswith('```'):
            if paragraph:
                unwrapped.append(paragraph)
            unwrapped.append(rstripped_line)
            stripped_fence = rstripped_line.lstrip()
            fence_length = len(stripped_fence) - len(stripped_fence.lstrip('`'))
            for quotedline in lines:
                rstripped_quoted_line = quotedline.rstrip()
                unwrapped.append(rstripped_quoted_line)
                closing = rstripped_quoted_line.lstrip()
                if len(closing) >= fence_length and not closing.strip('`'):
                    break
            paragraph = ''
        elif rstripped_line.startswith(('# ', '## ', '> ')):
            paragraph = f'{paragraph}{'\n' if paragraph else ''}{rstripped_line}'
            unwrapped.append(paragraph)
            paragraph = ''
        elif paragraph:
            paragraph += f'{' ' if paragraph else ''}{rstripped_line.lstrip()}'
        else:
            paragraph = rstripped_line
    unwrapped.append(paragraph)

    return '\n'.join(unwrapped).rstrip()


def _indent_markdown(markdown: str) -> str:
    """Indent all lines in *markdown* by 4 spaces.

    The indentation is four spaces as per Markdown specification.

    Lines which only contain whitespace after indenting are stripped.
    """
    indentation = ' ' * 4  # Markdown spec requirement.
    return '\n'.join(f'{indentation}{line}'.rstrip() for line in markdown.splitlines())


def ensure_utf8_output[**P, R](f: Callable[P, R]) -> Callable[P, R]:
    """Ensure UTF-8 encoding on output streams for the wrapped function.

    Reconfigure the standard output streams so they use UTF-8 encoding
    even if they are redirected to a file when running the program from
    the command line. This is particularly useful on the win32 platform,
    where the encoding is locale-dependent and may not be UTF-8.
    """
    @functools.wraps(f)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
            cast('TextIOWrapper', sys.stdout).reconfigure(encoding='utf-8')
        if sys.stderr and hasattr(sys.stderr, 'reconfigure'):
            cast('TextIOWrapper', sys.stderr).reconfigure(encoding='utf-8')
        return f(*args, **kwargs)
    return wrapper


# ruff: ignore[B008]
def get_credentials(credentials_path: Path = Path.home() / '.credentials') -> dict[str, Any] | None:
    """Read credentials from *credentials_path*.

    If *credentials_path* is not provided, then a default path is used:
    a `.credentials` file in the user's home directory.

    The credentials are returned as a simple dictionary. The dictionary
    has two levels: the first one groups credentials into sections, and
    the second contains the actual `key-value` pairs.

    Each credential is a `key-value` string pair, where the `key` is an
    identifier for the credential, and the `value` is the corresponding
    credential.

    If *credentials_path* cannot be read, has syntax errors or encoding
    problems, `None` is returned. If it is empty, an empty dictionary is
    returned.
    """
    try:
        with credentials_path.open('rb') as credentials_file:
            return tomllib.load(credentials_file)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None


def get_desktop_path() -> Path | None:
    """Get the platform-specific path for the desktop directory.

    If the directory cannot be determined, `None` is returned.

    Even if the directory can be determined, it **may not** exist.
    """
    if sys.platform == 'win32':
        class GUID(Structure):  # pylint: disable=missing-class-docstring
            _fields_ = [('Data1', DWORD), ('Data2', WORD), ('Data3', WORD), ('Data4', BYTE * 8)]

        folder_id = GUID()
        windll.ole32.CLSIDFromString('{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}', byref(folder_id))
        path = LPWSTR()
        try:
            flags = 0
            access_token = None
            windll.shell32.SHGetKnownFolderPath(byref(folder_id), flags, access_token, byref(path))
            if path.value is not None:
                return Path(path.value)
        finally:
            windll.ole32.CoTaskMemFree(path)

    if sys.platform.startswith('linux') or sys.platform == 'darwin':
        with contextlib.suppress(KeyError):
            return Path(environ['XDG_DESKTOP_DIR'])
        return Path.home() / 'Desktop'

    return None


def get_project_metadata(eval_prefix: str = '!!') -> dict[str, Any] | None:
    """Get all available project metadata as a dictionary.

    The meaning of *eval_prefix* is explained below.

    The metadata is obtained from the contents of the `pyproject.toml`
    file, so the returned dictionary mimics the key and value structure
    within that file, as parsed by `tomllib`.

    The returned dictionary is **multilevel**. This means that it needs
    to be deep-copied and deep-merged, since the union operator, shallow
    copies and shallow merges will not work as expected.

    Additional metadata is available under the following top-level keys:
    - `project_root` (`pathlib.Path`): resolved repository root dir.
    - `version` (`dict[str, str]`): the project's version metadata.
    - `local` (`dict[str, Any]`): the project's local metadata.

    The `version` dictionary contains the following keys:
    - `release`: the version number for public releases, an empty string
        otherwise (for development or non-public releases, for example).
    - `tag`: the most recent version tag, without a leading `v`.
    - `distance`: the number of commits since the `tag`.
    - `branch`: the current branch name, but lowercased and sanitized,
        so it only contains characters in the `[a-z0-9]` set. Any other
        characters are replaced by `xxx`. For repositories in a detached
        `HEAD` state, then it is an empty string.
    - `detached`: the `detached` string for repositories in a detached
        `HEAD` state, otherwise it is an empty string.
    - `rev`: the abbreviated commit hash, without a leading `g`.
    - `dirty`: the `.dirty` string when the working tree has uncommitted
        changes, otherwise an empty string.

    `local` is a resolved copy of the `tool.<project name>` table, if it
    is present. Otherwise it is an empty dictionary. Format placeholders
    in string values are resolved against the full metadata dictionary,
    so values like `'{project[name]}'` are expanded automatically. Any
    values starting with *eval_prefix* are considered Python expressions
    and are evaluated as such. For example, if the default *eval_prefix*
    is used, then `'!!timestamp()'` will be replaced by the return value
    of the `timestamp()` function.

    `None` is returned in any of these situations:
    - the project root cannot be determined.
    - the `pyproject.toml` file cannot be loaded (it is not found, it is
        not readable, it has syntax errors, etc.).
    - the project version cannot be resolved.

    **Note**: This function requires access to the project's source tree
    and VCS metadata. It will return `None`, instead of valid metadata,
    in environments where neither the source tree nor the VCS repository
    is available, like installed modules, frozen executables, etc. There
    is an alternative for such environments: to serialize the necessary
    metadata to a file at build or commit time using, for example, a VCS
    hook or similar, and read it back at runtime.
    """
    if (project_root := _git_repository_root()) is None:
        return None

    try:
        if (project_metadata := _load_pyproject(project_root)) is None:
            return None
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None

    if (version_metadata := _get_version_metadata(project_root / 'CHANGELOG.md')) is None:
        return None

    project_metadata['version'] = version_metadata
    project_metadata['project_root'] = project_root
    try:
        project_metadata['local'] = project_metadata['tool'][project_metadata['project']['name']]
    except KeyError:
        project_metadata['local'] = {}

    return _resolve_metadata(project_metadata, eval_prefix)


def _git_repository_root() -> Path | None:
    """Return the root directory of a Git repository.

    The lookup is performed relative to the current working directory.

    This function runs `git rev-parse --show-toplevel` and returns the
    fully resolved path of the repository root if the command succeeds,
    or `None` otherwise.
    """
    try:
        result = run(['git', 'rev-parse', '--show-toplevel'], cwd=Path.cwd(), encoding='utf-8')
    except FileNotFoundError:
        return None
    return None if result.returncode else Path(result.stdout.strip()).resolve()


def _load_pyproject(directory: Path) -> dict[str, Any] | None:
    """Load and parse `pyproject.toml` from *directory*.

    The file is assumed to be in `TOML` syntax.

    If it exists and can be read, and its syntax is correct, then return
    a dictionary containing a representation of its contents, according
    to the `tomllib` parser. `TOMLDecodeError` is raised if the syntax
    of the `TOML` document is invalid.

    If the file does not exist or cannot be read, return `None`.
    """
    pyproject_toml_path = directory.resolve() / 'pyproject.toml'
    with contextlib.suppress(PermissionError, FileNotFoundError):
        return tomllib.loads(pyproject_toml_path.read_text(encoding='utf-8'))
    return None


def _get_version_metadata(changelog_path: Path | None = None) -> dict[str, str] | None:
    """Get version metadata from repository current state.

    Return a dictionary containing version metadata, which is built from
    VCS information reflecting the current state of the repository. All
    version metadata values are fully compliant with the
    [`PyPA` version scheme](https://packaging.python.org/en/latest/specifications/version-specifiers/#version-scheme).

    Optionally, if *changelog_path* is provided, and it points to a file
    which exists and can be read, release information is retrieved from
    its contents, from the **FIRST** level two heading, if any. If that
    heading contains a **bracketed** release version number, as defined
    by `PyPA` above, optionally preceded by `v` or `V`, it is stored on
    the returned metadata, without the brackets nor the `v`/`V`. If the
    heading contains several bracketed release version numbers, only the
    first one is considered.

    `None` is returned if no version metadata can be found, e.g. if the
    current working directory is not a repository, or it has no tags.

    Refer to `get_project_metadata()` documentation for a description of
    the returned keys.
    """
    release = ''
    if changelog_path is not None:
        with contextlib.suppress(UnicodeDecodeError, FileNotFoundError, PermissionError):
            for line in changelog_path.read_text(encoding='utf-8').splitlines():
                if not line.startswith('## '):
                    continue
                if match := re.search(r'\[[vV]?(?P<release>(?:0|[1-9][0-9]*+)(?:\.(?:0|[1-9][0-9]*+))*)\]', line):
                    value = match.group('release')
                    release = value
                break

    detached_head_marker = 'detached'

    try:
        result = run(['git', 'describe', '--long', '--dirty'])
    except FileNotFoundError:
        return None
    if result.returncode:
        return None

    components = result.stdout.strip().split('-')

    dirty = '.dirty' if components[-1] == 'dirty' else ''
    tag, distance, rev = components[0:3]

    detached = ''
    branch = ''
    if not (result := run(['git', 'symbolic-ref', '--quiet', '--short', 'HEAD'])).returncode:
        branch = re.sub(r'[^a-z0-9]', 'xxx', result.stdout.strip().lower())
    else:
        detached = detached_head_marker

    return {
        'release': release,
        'tag': tag.removeprefix('v'),
        'distance': distance,
        'branch': branch,
        'detached': detached,
        'rev': rev.removeprefix('g'),
        'dirty': dirty,
    }


def _resolve_metadata(metadata: dict[str, Any], eval_prefix: str) -> dict[str, Any]:
    """Resolve *metadata['local']*, returning a resolved copy.

    Only the `metadata['local']` table is modified. Format placeholders
    in string values are replaced with values from the entire *metadata*
    dictionary, and values starting with *eval_prefix* are evaluated as
    Python expressions.

    The original *metadata* is left unchanged.
    """
    def _resolve(value: object) -> object:
        """Resolve a single *value*, recursively."""
        if isinstance(value, list):
            value = cast('list[object]', value)
            for i, v in enumerate(value):
                value[i] = _resolve(v)
        elif isinstance(value, dict):
            value = cast('dict[str, object]', value)
            for k, v in value.items():
                value[k] = _resolve(v)
        elif isinstance(value, str):
            resolved_value = value.format_map(resolved)
            if eval_prefix and resolved_value.startswith(eval_prefix):
                return eval(resolved_value.removeprefix(eval_prefix))  # pylint: disable=eval-used  # ruff: ignore[S307]
            return resolved_value
        return value

    resolved = deepcopy(metadata)
    _resolve(resolved['local'])
    return resolved


def run(command: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:  # ruff: ignore[ANN401]
    """Run *command* with convenient defaults.

    It is a simple helper around `subprocess.run()` which uses *kwargs*
    as arguments.

    For that reason, the keyword arguments accepted in *kwargs* and the
    return value are the same ones used by `subprocess.run()` itself.
    """
    kwargs.setdefault('capture_output', True)
    kwargs.setdefault('check', False)

    if kwargs.get('capture_output'):
        kwargs.setdefault('text', True)
        kwargs.setdefault('errors', 'replace')

    if sys.platform == 'win32' and 'creationflags' not in kwargs:
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW

    # pylint: disable=subprocess-run-check
    return cast('subprocess.CompletedProcess[str]', subprocess.run(command, **kwargs))  # ruff: ignore[S603,PLW1510]


def timestamp(template: str = '%Y%m%d_%H%M%S') -> str:
    """Produce a timestamp string from the current local date and time.

    The function is a simple alias for `strftime()`, but using a default
    common *template* for the formatting string. Any valid `strftime()`
    compatible formatting string can be used.
    """
    return strftime(template)


def wait_for_keypress(prompt: str = '\nPress any key to continue...') -> None:
    """Wait for a keypress to continue in particular circumstances.

    If `sys.stdout` is attached to a transient console, then the string
    in *prompt* will be printed, indicating that the program will pause
    until a key is pressed. If no *prompt* is provided as an argument,
    a default string (in English) is used instead.

    It is usually a good idea to include a leading newline character in
    the *prompt* message to ensure it is clearly separated from previous
    output from the program.

    On platforms other than `win32`, `NotImplementedError` is raised.

    **Note**: there is no standard method of knowing whether a console
    is transient or not, so determining console transience is entirely
    based on heuristics.
    """
    if sys.platform == 'win32':
        if _has_attached_console() and _is_attached_console_transient():
            sys.stdout.write(prompt)
            sys.stdout.flush()
            getch()
    else:
        raise NotImplementedError


if sys.platform == 'win32':
    def _has_attached_console() -> bool:
        """Predicate for `wait_for_keypress()`.

        Return `True` if there is a real console attached to the file
        descriptor of the `sys.stdout` file object, `False` otherwise.
        """
        # Since 'sys.stdout.isatty()' returns 'True' under Windows when
        # the 'sys.stdout' stream is redirected to 'NUL', another check,
        # a bit more complicated, is needed here. The test below has
        # been adapted from https://stackoverflow.com/a/33168697
        return bool(windll.kernel32.GetConsoleMode(get_osfhandle(sys.stdout.fileno()), byref(c_uint())))


    def _is_attached_console_transient() -> bool:
        """Predicate for `wait_for_keypress()`.

        Return `True` if the console which is attached to `sys.stdout`
        is actually transient.
        """
        # Determining if a console is transient is not easy as there is
        # no bulletproof method available for every possible situation.
        #
        # There are TWO main runtime scenarios to consider, though: one
        # is a frozen executable and the other is a `.py` file. In both
        # cases the console title has to be obtained first.
        #
        # If the console title cannot be determined, then consider that
        # the console is NOT transient.
        buffer_size = _MAX_PATH_LEN + 1
        console_title = create_unicode_buffer(buffer_size)
        if not windll.kernel32.GetConsoleTitleW(console_title, buffer_size):
            return False

        # For a frozen executable, if the console title is not equal to
        # `sys.executable`, then the console is NOT transient.
        #
        # For a script, module or package, this is more complicated, but
        # if the console title contains the invocation name, then it is
        # reasonable to consider that the console is NOT transient.
        #
        # An empty invocation name, for example in a Python interactive
        # session, is contained in any title so the console is marked as
        # not transient.
        if getattr(sys, 'frozen', False):
            if console_title.value != sys.executable:
                return False
        elif _get_invocation_name() in console_title.value:
            return False
        return True


    def _get_invocation_name() -> str:
        """Return the invocation name for the current execution.

        Possible return values:
        - For `python -m package_name`:
            `__spec__.name` without `.__main__` suffix.
        - For `python -m package_name.module_name`:
            `__spec__.name`.
        - For `python -m module_name`:
            `__spec__.name`
        - For any other invocation:
            `pathlib.Path(sys.argv[0]).name`

        Helper for `_is_attached_console_transient()`.
        """
        main = sys.modules['__main__']
        spec = getattr(main, '__spec__', None)

        if spec is not None:
            return spec.name.removesuffix('.__main__')

        return Path(sys.argv[0]).name
