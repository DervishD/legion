"""Test units for the logging system."""
from enum import auto, StrEnum
import io
import itertools
import logging
from pathlib import Path
import re
import sys
from typing import NamedTuple, TYPE_CHECKING

import pytest

# ruff: noqa: SLF001
# pylint: disable=protected-access
# pyright: reportPrivateUsage=false
from legion import _LateBindingStreamHandler, get_logger, LegionLogger

if TYPE_CHECKING:
    from collections.abc import Generator
    from typing import Any


class LoggingPaths(NamedTuple):
    """Abstraction of logging file paths.

    To wit, the two logging file paths used by `LegionLogger`, `main`
    for the main logging file, containing end-user logging messages and
    `full`, the tracing logging file, containing everything that was
    logged.
    """

    main: Path
    full: Path


class LoggingFields(StrEnum):
    """Field names of a `ParsedLogfile`."""

    TIMESTAMPS = auto()
    LOGLEVELS = auto()
    INDENTATIONS = auto()
    FUNCNAMES = auto()
    MESSAGES = auto()


type ParsedLogfile = dict[str, list[str]]


PARSE_REGEX = re.compile(rf"""^
    (?:(?P<{LoggingFields.TIMESTAMPS}>\d{{8}}_\d{{6}}(?:\.\d{{4}})?+)(?:\ (?=.))?)
    (?:(?P<{LoggingFields.LOGLEVELS}>[A-Z][A-Z_]*+)\ ++\|(?:\ (?=.))?)?+
    (?P<{LoggingFields.INDENTATIONS}>\ *+)
    (?:(?P<{LoggingFields.FUNCNAMES}>[^\s(]++)\(\)(?:\ (?=.))?)?+
    (?P<{LoggingFields.MESSAGES}>.++)??
$""", re.VERBOSE)


def parse_logfile(logfile: Path) -> ParsedLogfile:
    """Parse the contents of *logfile*.

    Each line is matched against `PARSE_REGEX` and split into the named
    fields defined in `LoggingFields`. The result is a `ParsedLogfile`
    dictionary, mapping each field name to a list of the corresponding
    parsed string values, one entry per line, preserving order. Fields
    that are not present in a line are parsed as empty strings.

    The main log has no function names, so leading whitespace cannot be
    distinguished from indentation and is parsed as such.

    Raises `ValueError` if any line does not match `PARSE_REGEX`. The
    non-matching line is provided as argument to the exception.
    """
    result: ParsedLogfile = {name: [] for name in PARSE_REGEX.groupindex}

    contents = logfile.read_text(encoding='utf-8')

    for line in contents.splitlines():
        match = PARSE_REGEX.match(line)
        if match is None:
            raise ValueError(line)
        match_groups = match.groupdict()
        for name in result:
            result[name].append(match_groups[name] or '')
    return result


@pytest.fixture(autouse=True)
# pylint: disable-next=unused-variable
def restore_logging_state() -> Generator[None]:
    """Restore the global logging state after each test.

    `LegionLogger.config()` replaces the root logger configuration, so
    its handlers, filters, level, disabled flag and the default logger
    class are restored when the test finishes, and the logger shared by
    the tests loses any indentation and level set by them.

    Handlers added during the test are closed, so none of them can write
    to a file after the test is over.
    """
    root_logger = logging.getLogger()
    root_handlers = root_logger.handlers[:]
    root_filters = root_logger.filters[:]
    root_level = root_logger.level
    root_disabled = root_logger.disabled
    original_logger_class = logging.getLoggerClass()

    yield

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
        if handler not in root_handlers:
            handler.close()
    for handler in root_handlers:
        root_logger.addHandler(handler)
    root_logger.filters[:] = root_filters
    root_logger.setLevel(root_level)
    root_logger.disabled = root_disabled
    logging.setLoggerClass(original_logger_class)

    custom_shared_logger = get_logger(__name__)
    custom_shared_logger.set_indent(0)
    custom_shared_logger.setLevel(logging.NOTSET)


@pytest.fixture(name='logging_paths')
# pylint: disable-next=unused-variable
def logging_paths_fixture(tmp_path: Path) -> Generator[LoggingPaths]:
    """Generate temporary paths for logging files in *tmp_path*."""
    logging_paths = LoggingPaths(main=tmp_path / 'log.txt', full=tmp_path / 'trace.txt')

    yield logging_paths

    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename) in logging_paths:
            root_logger.removeHandler(handler)
            handler.close()

    for path in logging_paths:
        path.unlink(missing_ok=True)


@pytest.fixture(name='logger')
# pylint: disable-next=unused-variable
def logger_fixture(logging_paths: LoggingPaths) -> LegionLogger:
    """Set up and return a logger, configured using *logging_paths*."""
    logger_instance = get_logger(__name__)

    logger_instance.config(main_log_output=logging_paths.main, full_log_output=logging_paths.full)

    return logger_instance


# pylint: disable-next=unused-variable
def test_get_logger_raises() -> None:
    """Test that `get_logger()` raises `TypeError` when it should."""
    name = '__logger_name_to_force_get_logger_to_raise_TypeError__'
    logger = logging.getLogger(name)

    with pytest.raises(TypeError) as excinfo:
        get_logger(name)

    assert excinfo.value.args[0] == f'{type(logger).__module__}.{type(logger).__name__}'


@pytest.mark.parametrize('raises', [
    pytest.param(
        False,
        id='on_return',
    ),
    pytest.param(
        True,
        id='on_raise',
    ),
])
# pylint: disable-next=unused-variable
def test_get_logger_restores_logger_class(raises: bool) -> None:  # ruff: ignore[FBT001]
    """Test that `get_logger()` restores the previous logger class."""
    class _ForeignLogger(logging.Logger):
        """Logger class registered as default to check restoration."""

    name = f'__logger_name_to_check_logger_class_restoration_{raises}__'
    logging.setLoggerClass(_ForeignLogger)

    if raises:
        logging.getLogger(name)
        with pytest.raises(TypeError):
            get_logger(name)
    else:
        assert isinstance(get_logger(name), LegionLogger)

    assert logging.getLoggerClass() is _ForeignLogger


# pylint: disable-next=unused-variable
def test_logging_paths_creation(logging_paths: LoggingPaths) -> None:
    """Test that the logging paths are created properly."""
    assert not logging_paths.main.is_file()
    assert not logging_paths.full.is_file()

    logger = get_logger(__name__)
    logger.config(main_log_output=logging_paths.main, full_log_output=logging_paths.full)

    assert logging_paths.main.is_file()
    assert logging_paths.full.is_file()


# pylint: disable-next=unused-variable
def test_console_only_handlers() -> None:
    """Test that proper handlers exist in console-only mode."""
    get_logger(__name__).config()
    handlers = logging.getLogger().handlers

    stream_names: set[str] = set()
    for handler in handlers:
        assert isinstance(handler, _LateBindingStreamHandler)
        stream_names.add(handler.stream_name)

    assert len(handlers) == 2  # ruff: ignore[PLR2004]
    assert stream_names == {'stdout', 'stderr'}


@pytest.mark.parametrize('path', [
    pytest.param(
        None,
        id='none_paths',
    ),
    pytest.param(
        '',
        id='empty_paths',
    ),
])
# pylint: disable-next=unused-variable
def test_no_handlers(path: str | None) -> None:
    """Test that only `NullHandler` exist in muted mode."""
    get_logger(__name__).config(main_log_output=path, full_log_output=path, console=False)

    handlers = logging.getLogger().handlers
    assert len(handlers) == 1
    assert isinstance(handlers[0], logging.NullHandler)


# pylint: disable-next=unused-variable
def test_logging_to_files_only(capsys: pytest.CaptureFixture[str], logging_paths: LoggingPaths) -> None:
    """Test that nothing is written to the console if it is disabled."""
    message = 'A warning message'
    logger = get_logger(__name__)
    logger.config(main_log_output=logging_paths.main, full_log_output=logging_paths.full, console=False)
    logger.warning(message)

    captured = capsys.readouterr()

    assert (captured.out, captured.err) == ('', '')
    assert parse_logfile(logging_paths.main)[LoggingFields.MESSAGES] == [message]
    assert parse_logfile(logging_paths.full)[LoggingFields.MESSAGES] == [message]


@pytest.mark.parametrize(('logging_function_name', 'expects_main_log', 'expects_stdout', 'expects_stderr'), [
    pytest.param(
        'debug',
        False,
        False,
        False,
        id='debug',
    ),
    pytest.param(
        'info',
        True,
        True,
        False,
        id='info',
    ),
    pytest.param(
        'warning',
        True,
        False,
        True,
        id='warning',
    ),
    pytest.param(
        'error',
        True,
        False,
        True,
        id='error',
    ),
    pytest.param(
        'critical',
        True,
        False,
        True,
        id='critical',
    ),
])
# pylint: disable-next=unused-variable,too-many-arguments,too-many-positional-arguments
def test_logging_functions(  # ruff: ignore[PLR0913,PLR0917]
    request: pytest.FixtureRequest,
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    logging_paths: LoggingPaths,
    logging_function_name: str,
    expects_main_log: bool,  # noqa: FBT001
    expects_stdout: bool,  # noqa: FBT001
    expects_stderr: bool,  # noqa: FBT001
) -> None:
    """Test all logging functions."""
    levelname = logging_function_name.upper()
    funcname = request.function.__name__

    message = 'This is a multiline\nwith some extra newlines\n\nlogging message.\n\n'
    expected = message.split('\n')

    getattr(logger, logging_function_name)(message)

    parsed_main_logfile = parse_logfile(logging_paths.main)
    parsed_full_logfile = parse_logfile(logging_paths.full)

    assert '' not in parsed_main_logfile[LoggingFields.TIMESTAMPS]
    assert '' not in parsed_full_logfile[LoggingFields.TIMESTAMPS]

    assert set(parsed_main_logfile[LoggingFields.FUNCNAMES]) == ({''} if expects_main_log else set())
    assert set(parsed_full_logfile[LoggingFields.FUNCNAMES]) == {funcname}

    assert parsed_main_logfile[LoggingFields.MESSAGES] == (expected if expects_main_log else [])
    assert parsed_full_logfile[LoggingFields.MESSAGES] == expected

    assert set(parsed_main_logfile[LoggingFields.LOGLEVELS]) == ({''} if expects_main_log else set())
    assert set(parsed_full_logfile[LoggingFields.LOGLEVELS]) == {levelname}

    captured = capsys.readouterr()

    assert captured.out.splitlines() == (expected if expects_stdout else [])
    assert captured.err.splitlines() == (expected if expects_stderr else [])


# pylint: disable-next=unused-variable
def test_intermediate_logging_level(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    logging_paths: LoggingPaths,
) -> None:
    """Test that a level between `INFO` and `WARNING` skips the console.

    The standard output stream only receives messages with severity of
    exactly `logging.INFO` and the standard error stream only receives
    `logging.WARNING` or higher ones, so the message ends up in neither.
    """
    level = (logging.INFO + logging.WARNING) // 2
    level_name = 'CUSTOM_LEVEL_NAME'
    message = 'A logging message'

    monkeypatch.setitem(logging._levelToName, level, level_name)

    logger.log(level, message)

    captured = capsys.readouterr()

    assert (captured.out, captured.err) == ('', '')
    assert parse_logfile(logging_paths.main)[LoggingFields.MESSAGES] == [message]
    assert parse_logfile(logging_paths.full)[LoggingFields.LOGLEVELS] == [level_name]


@pytest.mark.parametrize('message', [
    pytest.param(
        'No leading or trailing whitespace.',
        id='no_whitespace',
    ),
    pytest.param(
        '   Leading whitespace.',
        id='leading_whitespace',
    ),
    pytest.param(
        '\nLeading newline.',
        id='leading_newline',
    ),
    pytest.param(
        'Trailing newline.\n',
        id='trailing_newline',
    ),
    pytest.param(
        '\nBoth leading and trailing newlines.\n',
        id='both_newlines',
    ),
])
# pylint: disable-next=unused-variable
def test_whitespace_honoring(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    message: str,
) -> None:
    """Test whether whitespace is honored where it should."""
    terminator = '<TERMINATOR>'
    monkeypatch.setattr(logging.StreamHandler, 'terminator', terminator)

    logger.info(message)

    assert capsys.readouterr().out == message + terminator


@pytest.mark.parametrize(('message', 'expected'), [
    pytest.param(
        'Trailing spaces   ',
        ['Trailing spaces'],
        id='trailing_spaces',
    ),
    pytest.param(
        'Trailing tabs\t\t\t',
        ['Trailing tabs'],
        id='trailing_tabs',
    ),
    pytest.param(
        'First line   \nSecond line   \t\nLast line.',
        ['First line', 'Second line', 'Last line.'],
        id='trailing_inner_lines',
    ),
    pytest.param(
        'Next line is whitespace-only\n  \t   \nPrevious line is whitespace-only',
        ['Next line is whitespace-only', '', 'Previous line is whitespace-only'],
        id='whitespace_only_line',
    ),
    pytest.param(
        'Trailing spaces before the newline character   \n',
        ['Trailing spaces before the newline character', ''],
        id='spaces_before_newline',
    ),
])
# pylint: disable-next=unused-variable
def test_trailing_whitespace_stripped(
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    logging_paths: LoggingPaths,
    message: str,
    expected: list[str],
) -> None:
    """Test that trailing whitespace is **always** stripped."""
    logger.info(message)

    assert capsys.readouterr().out.splitlines() == expected
    assert parse_logfile(logging_paths.main)[LoggingFields.MESSAGES] == expected
    assert parse_logfile(logging_paths.full)[LoggingFields.MESSAGES] == expected


# pylint: disable-next=unused-variable
def test_indentation(logger: LegionLogger) -> None:
    """Test that logging requested indentation is honored."""
    indentation_level = 3

    assert logger.indentation == ''  # pylint: disable=use-implicit-booleaness-not-comparison-to-string

    logger.indent()
    assert logger.indentation == LegionLogger._INDENT_CHAR
    for _ in range(indentation_level):
        logger.indent()
    assert logger.indentation == LegionLogger._INDENT_CHAR * (indentation_level + 1)

    logger.dedent()
    assert logger.indentation == LegionLogger._INDENT_CHAR * indentation_level
    for _ in range(indentation_level):
        logger.dedent()
    assert logger.indentation == ''  # pylint: disable=use-implicit-booleaness-not-comparison-to-string

    logger.dedent()
    logger.indent()
    assert logger.indentation == LegionLogger._INDENT_CHAR

    logger.set_indent(indentation_level)
    assert logger.indentation == LegionLogger._INDENT_CHAR * indentation_level

    logger.set_indent(0)
    assert logger.indentation == ''  # pylint: disable=use-implicit-booleaness-not-comparison-to-string


@pytest.mark.parametrize('invalid_level',
    [
        -42,
        137.036,
        '+',
        '-',
        None,
        True,
    ],
    ids=repr,
)
# pylint: disable-next=unused-variable
def test_invalid_indentation(logger: LegionLogger, invalid_level: Any) -> None:  # ruff: ignore[ANN401]
    """Test that `set_indent()` raises on invalid levels.

    It should not change indentation in that case.
    """
    indentation_level = 3
    logger.set_indent(indentation_level)

    with pytest.raises(ValueError, match=re.escape(str(invalid_level))) as excinfo:
        logger.set_indent(invalid_level)

    assert excinfo.value.args == (invalid_level,)
    assert logger.indentation == LegionLogger._INDENT_CHAR * indentation_level


# pylint: disable-next=unused-variable
def test_indentation_in_output(
    request: pytest.FixtureRequest,
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    logging_paths: LoggingPaths,
) -> None:
    """Test that the indentation is applied to every output."""
    message = 'An informational message'
    indentation_level = 3
    indentation = LegionLogger._INDENT_CHAR * indentation_level

    for _ in range(indentation_level):
        logger.indent()
    logger.info(message)

    parsed_main_logfile = parse_logfile(logging_paths.main)
    parsed_full_logfile = parse_logfile(logging_paths.full)

    assert parsed_main_logfile[LoggingFields.INDENTATIONS] == [indentation]
    assert parsed_main_logfile[LoggingFields.MESSAGES] == [message]
    assert parsed_full_logfile[LoggingFields.INDENTATIONS] == [indentation]
    assert parsed_full_logfile[LoggingFields.FUNCNAMES] == [request.function.__name__]
    assert parsed_full_logfile[LoggingFields.MESSAGES] == [message]
    assert capsys.readouterr().out.splitlines() == [f'{indentation}{message}']


# pylint: disable-next=unused-variable
def test_indentation_default_value() -> None:
    """Test that `indentation` gets a default value if not present.

    For foreign records, it will not exist, so it gets a default value,
    to wit, an empty string.
    """
    message = 'An informational message'

    get_logger(__name__).config(console=True)
    handlers = logging.getLogger().handlers

    foreign_record = logging.makeLogRecord({
        'name': 'third_party_logger',
        'levelno': logging.INFO,
        'levelname': logging.getLevelName(logging.INFO),
        'msg': message,
    })
    assert not hasattr(foreign_record, 'indentation')

    formatted_outputs = [handler.format(foreign_record) for handler in handlers]

    assert len(handlers) == 2  # ruff: ignore[PLR2004]
    assert formatted_outputs == [message] * len(handlers)
    assert isinstance(vars(foreign_record)['indentation'], str)
    assert not vars(foreign_record)['indentation']


# pylint: disable-next=unused-variable
def test_custom_formats(capsys: pytest.CaptureFixture[str], logging_paths: LoggingPaths) -> None:
    """Test that custom formats are used, including `indentation`."""
    message = 'An informational message'
    logger = get_logger(__name__)

    logger.config(
        main_log_output=logging_paths.main,
        full_log_output=logging_paths.full,
        main_log_format='MAIN {levelname} {indentation}{message}',
        full_log_format='FULL {levelname} {indentation}{message}',
        console_format='CONSOLE {indentation}{message}',
    )

    logger.indent()
    logger.info(message)

    levelname = logging.getLevelName(logging.INFO)
    assert logging_paths.main.read_text(encoding='utf-8').splitlines() == [f'MAIN {levelname}  {message}']
    assert logging_paths.full.read_text(encoding='utf-8').splitlines() == [f'FULL {levelname}  {message}']
    assert capsys.readouterr().out.splitlines() == [f'CONSOLE  {message}']


# pylint: disable-next=unused-variable
def test_format_with_text_after_message(capsys: pytest.CaptureFixture[str]) -> None:
    """Test that there is no preamble if text follows the message."""
    logger = get_logger(__name__)
    logger.config(console_format='{message} [{levelname}]')

    logger.info('First line\nSecond line')

    levelname = logging.getLevelName(logging.INFO)
    assert capsys.readouterr().out.splitlines() == ['First line', f'Second line [{levelname}]']


# pylint: disable-next=unused-variable
def test_reconfiguration(capsys: pytest.CaptureFixture[str], logger: LegionLogger, logging_paths: LoggingPaths) -> None:
    """Test that a new configuration replaces the previous one."""
    first_message = 'A first informational message'
    second_message = 'A second informational message'

    logger.info(first_message)

    logger.config(main_log_output=logging_paths.main, full_log_output=logging_paths.full)

    assert len(logging.getLogger().handlers) == 4  # ruff: ignore[PLR2004]
    assert not logging_paths.main.read_text(encoding='utf-8')
    assert not logging_paths.full.read_text(encoding='utf-8')

    logger.info(second_message)

    assert parse_logfile(logging_paths.main)[LoggingFields.MESSAGES] == [second_message]
    assert parse_logfile(logging_paths.full)[LoggingFields.MESSAGES] == [second_message]
    assert capsys.readouterr().out.splitlines() == [first_message, second_message]


# pylint: disable-next=unused-variable
def test_late_bound_streams(monkeypatch: pytest.MonkeyPatch, logger: LegionLogger) -> None:
    """Test that console handlers streams are bound at emit time."""
    message = 'An informational message'

    for handler in logging.getLogger().handlers:
        if isinstance(handler, _LateBindingStreamHandler):
            handler.filters.clear()
            handler.setLevel(logging.NOTSET)

    monkeypatch.setattr(sys, 'stdout', stdout_stream := io.StringIO())
    monkeypatch.setattr(sys, 'stderr', stderr_stream := io.StringIO())

    logger.info(message)

    assert stdout_stream.getvalue() == f'{message}\n'
    assert stderr_stream.getvalue() == f'{message}\n'


# pylint: disable-next=unused-variable
def test_exception_traceback(
    request: pytest.FixtureRequest,
    capsys: pytest.CaptureFixture[str],
    logger: LegionLogger,
    logging_paths: LoggingPaths,
) -> None:
    """Test that tracebacks are formatted with one record per line."""
    value_error_message = 'A ValueError exception was raised'
    log_message = 'An exception log message'

    try:
        raise ValueError(value_error_message)  # ruff: ignore[TRY301]
    except ValueError:
        logger.exception(log_message)

    parsed_full_logfile = parse_logfile(logging_paths.full)
    parsed_main_logfile = parse_logfile(logging_paths.main)
    messages = parsed_full_logfile[LoggingFields.MESSAGES]

    assert messages[0] == log_message
    assert len(messages) > 1
    assert value_error_message in '\n'.join(messages[1:])
    assert '' not in parsed_full_logfile[LoggingFields.TIMESTAMPS]
    assert '' not in parsed_main_logfile[LoggingFields.TIMESTAMPS]
    assert set(parsed_full_logfile[LoggingFields.LOGLEVELS]) == {logging.getLevelName(logging.ERROR)}
    assert set(parsed_full_logfile[LoggingFields.FUNCNAMES]) == {request.function.__name__}
    assert parsed_main_logfile[LoggingFields.MESSAGES] == [message.strip() for message in messages]
    assert capsys.readouterr().err.splitlines() == messages


# Every combination of fields, each one present or absent, except those
# that cannot survive the formatter stripping trailing whitespace, that
# is, lines that would end with an indentation and nothing else.
MATRIX_ROWS = [
    pytest.param(
        (timestamp, levelname, indentation, funcname, message),
        id=(
            f'{'msec' if '.' in timestamp else 'nomsec'}-'
            f'level{len(levelname)}-'
            f'indent{len(indentation)}-'
            f'{'func' if funcname else 'nofunc'}-'
            f'{'message' if message else 'nomessage'}'
        ),
    )
    for timestamp, levelname, indentation, funcname, message in itertools.product(
        # Timestamps.
        ('99999999_999999', '99999999_999999.9999'),
        # Level names.
        ('', 'L', 'LL', 'L' * LegionLogger._LEVELNAME_MAX_LEN, 'L_' + 'L' * LegionLogger._LEVELNAME_MAX_LEN),
        # Indentations.
        ('', ' ', '   '),
        # Function names.
        ('', 'a_function_name'),
        # Messages.
        ('', 'A logging messsage'),
    )
    if funcname or message or not indentation
]


SPECIAL_ROWS = [
    pytest.param(('99999999_999999', 'LVL', '', 'f', 'a | b'),                id='message_with_separator'),
    pytest.param(('99999999_999999', 'LVL', '', 'f', '|'),                    id='message_that_is_a_separator'),
    pytest.param(('99999999_999999', 'LVL', '', 'f', 'ERROR | not a level'),  id='message_looks_like_a_level'),
    pytest.param(('99999999_999999', 'LVL', '', 'f', 'bar() baz'),            id='message_with_parens'),
    pytest.param(('99999999_999999', 'LVL', '', 'f', '(parenthesized) text'), id='message_starting_with_parens'),
    pytest.param(('99999999_999999', 'LVL', '', 'f', ' leading space'),       id='message_with_leading_space'),
    pytest.param(('99999999_999999', '',    '', '',  'call foo() now'),       id='message_with_parens_inside'),
]


@pytest.mark.parametrize('row', [*MATRIX_ROWS, *SPECIAL_ROWS])
# pylint: disable-next=unused-variable
def test_parse_logfile(tmp_path: Path, row: tuple[str, ...]) -> None:
    """Test `parse_logfile()` helper.

    Each row holds the fields of a line, in the order of `LoggingFields`
    and the line is built from them and written to the log file.

    Reading the log file gets that line and parsing it **must** give the
    same fields back.

    Lines are stripped as the logging formatter does.
    """
    fields = dict(zip(LoggingFields, row, strict=True))

    timestamp = fields[LoggingFields.TIMESTAMPS]
    levelname = fields[LoggingFields.LOGLEVELS]
    funcname = fields[LoggingFields.FUNCNAMES]

    log_file = tmp_path / 'log.txt'

    contents = timestamp
    contents += f' {levelname:{LegionLogger._LEVELNAME_MAX_LEN}}' if levelname else ''
    contents += f' {LegionLogger._LEVELNAME_SEPARATOR}' if levelname else ''
    contents += fields[LoggingFields.INDENTATIONS]
    contents += f' {funcname}()' if funcname else ''
    contents += f' {fields[LoggingFields.MESSAGES]}'
    log_file.write_text(contents.rstrip(), encoding='utf-8')

    parsed = parse_logfile(log_file)

    assert parsed == {field: [value] for field, value in ({LoggingFields.TIMESTAMPS: timestamp} | fields).items()}


# pylint: disable-next=unused-variable
def test_parse_logfile_invalid_contents(tmp_path: Path) -> None:
    """Test that `parse_logfile()` raises on lines that do not match."""
    invalid_content = 'This does not match because it does not start with a digit'
    log_file = tmp_path / 'log.txt'
    log_file.write_text(invalid_content, encoding='utf-8')
    with pytest.raises(ValueError, match=invalid_content):
        parse_logfile(log_file)
