# legion

*`v3.0.6.post0` · [GitHub](https://github.com/DervishD/legion)*

> 'What is your name?'\
> 'My name is Legion,' he replied, 'for we are many.'

Since this is many, it's *legion*. This package (currently, a single module) contains miscellaneous functions and constants used in some of the maintenance scripts of my private system. It is shared publicly in case the code is useful to others.

## API reference
- `LegionLogger`\
    Highly opinionated, extended logger.

    Drop-in replacement for `logging.Logger` with indentation support, multiline records and a simple but powerful configuration helper.

    It is intentionally opinionated about how logging should work, and although it provides a convenient configuration helper, it enforces a specific application-level logging model. For this reason, it is generally not suitable for reusable library modules. Its intended audience is applications, where authoritative logging configuration and consistent output are desirable.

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
    - `TIMESTAMP_FORMAT = '%Y%m%d_%H%M%S'`\
        `strftime()` format for `{asctime}` in log records.
    - `SHORT_FORMAT = '{asctime} {indentation}{message}'`\
        Default logging record format for the main log file.
    - `CONSOLE_FORMAT = '{indentation}{message}'`\
        Default logging record format for console output.
    - `LONG_FORMAT = '{asctime}.{msecs:04.0f} {levelname:8} | {indentation}{funcName}() {message}'`\
        Default logging record format for the full log file.
    - `makeRecord(`\
        `    *args: typing.Any,`\
        `    **kwargs: typing.Any`\
        `) -> logging.LogRecord`\
        Create a new logging record with indentation.

        Used internally by logger objects, but it can be called manually if needed, too.
    - `set_indent(`\
        `    level: int`\
        `) -> None`\
        Set the current logging indentation to *level*.

        *level* can be any positive integer or zero.

        For any other value, `ValueError` is raised.
    - `indent() -> None`\
        Increment the current logging indentation level.
    - `dedent() -> None`\
        Decrement the current logging indentation level.
    - `config(`\
        `    *,`\
        `    full_log_output: str | pathlib.Path | None = None,`\
        `    main_log_output: str | pathlib.Path | None = None,`\
        `    console: bool = True,`\
        `    full_log_format: str = LONG_FORMAT,`\
        `    main_log_format: str = SHORT_FORMAT,`\
        `    console_format: str = CONSOLE_FORMAT`\
        `) -> None`\
        Configure the logger.

        This is an **authoritative, application-level setup call** that replaces any existing root logger configuration. It should be called **once and early** in the application lifecycle, before any other logging setup has been established.

        With the default configuration, the behavior of the logger is as follows:
        - **File logging**
            - *full_log_output*: receives *all* messages in a detailed format (including a timestamp and some debugging info).
            - *main_log_output*: receives messages which have a severity of `logging.INFO` or higher, with a simpler format but also timestamped.
            - If a file path is `None` or empty the file is not created.
        - **Console logging** (if *console* is `True`):
            - No timestamps are included in the messages.
            - Messages with a severity of exactly `logging.INFO` go to the standard output stream.
            - Messages with a severity of `logging.WARNING` or higher go to the standard error stream.
        - If both file paths are `None` (or empty), **and** *console* is `False`, then **NO LOGGING OUTPUT IS PRODUCED AT ALL**.

        The default record formats can be overridden with:
        - *full_log_format*: format for the *full_log_output* file.
        - *main_log_format*: format for the *main_log_output* file.
        - *console_format*: format for the console streams.

        The formats use `str.format()`-style (`{`) and can reference any standard `logging.LogRecord` attribute plus `indentation`, that is, the current indentation string as set by `self.set_indent()` or the `self.indent()`/`self.dedent()` methods.

        The respective defaults for these formats are the `LONG_FORMAT`, `SHORT_FORMAT` and `CONSOLE_FORMAT` class attributes. They are bound when the method is defined, so reassigning the attributes does not change the formats used by this function.

        The logging record timestamps, the `{asctime}` placeholder, use the format specified by the `TIMESTAMP_FORMAT` class attribute. This is bound at runtime, so changing it effectively changes the timestamp format.

        The logger is set up by passing the configuration built from the arguments to `logging.dictConfig()`, so if the configuration is ill-formed, for example because of a non-writeable output path, or an invalid format string, the standard library function will raise an exception.

        **Note**: the previous logging configuration is already cleared when an exception is raised by `logging.dictConfig()`, so even if those exceptions are caught, the logging system will probably not be usable unless configured again.
- `docs() -> str`\
    Return this module's docs rendered in Markdown format.
- `ensure_utf8_output[**P, R](`\
    `    f: collections.abc.Callable[P, R]`\
    `) -> collections.abc.Callable[P, R]`\
    Ensure UTF-8 encoding on output streams for the wrapped function.

    Reconfigure the standard output streams so they use UTF-8 encoding even if they are redirected to a file when running the program from the command line. This is particularly useful on the win32 platform, where the encoding is locale-dependent and may not be UTF-8.
- `excepthook(`\
    `    exc_type: type[BaseException],`\
    `    exc_value: BaseException,`\
    `    exc_traceback: types.TracebackType | None,`\
    `    *,`\
    `    heading: str = 'Unhandled exception'`\
    `) -> None`\
    Log diagnostic information about unhandled exceptions.

    Intended for use as the default exception hook via `sys.excepthook`, either directly, via `functools.partial()`, or through an equivalent mechanism.

    Diagnostic information about the unhandled exception is logged using the *exc_type*, *exc_value*, and *exc_traceback* arguments.

    The output is formatted as follows: the first line consists of the *heading*. Any remaining information is logged on subsequent lines as needed, and with a default indentation.

    If no *heading* is provided, a default string is used instead.

    Additional information is taken from the tuple of arguments passed to the exception constructor, with one entry per line including the type and the value for each argument.

    For `OSError` (and derived) exceptions these arguments are not very informative, so the specific attributes of this exception family are logged instead, one per line.

    Finally, a traceback is included if available.

    `KeyboardInterrupt` exceptions are not logged. Instead, the default exception hook is called to preserve keyboard interrupt behavior.
- `format_message(`\
    `    heading: str,`\
    `    message: str,`\
    `    *,`\
    `    indentation: str = ' '`\
    `) -> str`\
    Return a formatted message with an optional heading.

    The *heading* is normalized: trailing whitespace is stripped and any internal whitespace sequence is collapsed to a single space; leading whitespace is preserved.

    If both *heading* and *message* are non-empty (and do not consist on whitespace only), the *message* starts on the next line right after the *heading*.

    The *message* may span multiple lines, and each non-blank line is indented using *indentation* (a single space by default). Trailing whitespace is then removed from each line, while leading whitespace is preserved, which allows for custom indentation and spacing. For blank lines, trailing ones are removed but leading and internal ones are preserved.

    An empty string is returned when both *heading* and *message* are empty or whitespace-only.
- `format_oserror(`\
    `    context: str,`\
    `    exc: OSError`\
    `) -> str`\
    Stringify `OSError` exception *exc* using *context*.

    *context* is typically used to indicate what exactly the caller was doing when the exception was raised.
- `get_credentials(`\
    `    credentials_path: pathlib.Path = pathlib.Path.home() / '.credentials'`\
    `) -> dict[str, typing.Any] | None`\
    Read credentials from *credentials_path*.

    If *credentials_path* is not provided, a default path is used, to be precise, a `.credentials` file in the user's home directory.

    The credentials are returned as a simple dictionary. The dictionary has two levels: the first one groups credentials into sections, and the second contains the actual `key-value` pairs.

    Each credential is a `key-value` string pair, where the `key` is an identifier for the credential, and the `value` is the corresponding credential.

    If *credentials_path* cannot be read, has syntax errors or encoding problems, `None` is returned. If it is empty, an empty dictionary is returned.
- `get_desktop_path() -> pathlib.Path | None`\
    Get platform-specific path for the desktop directory.

    If the directory cannot be determined, `None` is returned.

    Even if the directory can be determined, it **may not** exist.
- `get_logger(`\
    `    name: str`\
    `) -> LegionLogger`\
    Get a `legion.LegionLogger` instance with the specified *name*.

    Unlike with `logging.getLogger()`, the argument is **not** optional, so the root logger is **never** returned by default.

    This function temporarily registers the `legion.LegionLogger` as the default logger class so the returned logger type is guaranteed to be `legion.LegionLogger`, no matter how many other logger classes are registered.

    This is a convenience function to avoid having to register the class by hand, instantiate the logger, restore the previous class, etc.

    If a logger named *name* already exists in the logging registry, but under a different class, it raises `TypeError`. This can happen if, for some reason, `logging.getLogger()` (or a different logger class) is used to create a logger with the same name *before* the function was called. The exception argument in this case is the actual fully qualified type of the existing logger.
- `get_project_metadata(`\
    `    eval_prefix: str = '!!'`\
    `) -> dict[str, typing.Any] | None`\
    Get all available project metadata as a dictionary.

    The meaning of *eval_prefix* is explained below.

    The metadata is obtained from the contents of the `pyproject.toml` file, so the returned dictionary mimics the key and value structure within that file, as parsed by `tomllib`.

    The returned dictionary is multilevel. This means that shallow copy, shallow merge and the union operator will not work as expected. This dictionary needs to be deep-copied and deep-merged instead.

    Additional metadata is available under the following top-level keys:
    - `project_root` (`pathlib.Path`): resolved repository root dir.
    - `version` (`dict[str, str]`): the project's version metadata.
    - `local` (`dict[str, Any]`): the project's local metadata.

    The `version` dictionary contains the following keys:
    - `release`: the version number for public releases, an empty string otherwise (for development or non-public releases, for example).
    - `tag`: the most recent version tag, without a leading `v`.
    - `distance`: the number of commits since the `tag`.
    - `branch`: the current branch name, but lowercased and sanitized, so it only contains characters in the `[a-z0-9]` set. Any other characters are replaced by `xxx`. For repositories in detached `HEAD` state, then it is an empty string.
    - `detached`: the `detached` string if the repository is in detached `HEAD` state, otherwise it is an empty string.
    - `rev`: the abbreviated commit hash, without a leading `g`.
    - `dirty`: the `.dirty` string when the working tree has uncommitted changes, otherwise an empty string.

    `local` is a resolved copy of the `tool.<project name>` table, if it is present. Otherwise it is an empty dictionary. Format placeholders in string values are resolved against the full metadata dictionary, so values like `'{project[name]}'` are expanded automatically. Any values starting with *eval_prefix* are considered Python expressions and are evaluated as such. For example, if the default *eval_prefix* is used, then `'!!timestamp()'` will be replaced by the return value of the `timestamp()` function.

    `None` is returned in any of these situations:
    - the project root cannot be determined.
    - the `pyproject.toml` file cannot be loaded (it is not found, it is not readable, it has syntax errors, etc.).
    - the project version cannot be resolved.

    **Note**: This function requires access to the project's source tree and VCS metadata. It will return `None`, instead of valid metadata, in environments where neither the source tree nor the VCS repository is available, like installed modules, frozen executables, etc. There is an alternative for such environments: to serialize the necessary metadata to a file at build or commit time using, for example, a VCS hook or similar, and read it back at runtime.
- `munge_oserror(`\
    `    exc: OSError`\
    `) -> dict[str, str | None]`\
    Process `OSError` exception *exc*.

    Process *exc*, an instance of OSError or of a subclass and return a dictionary with the attributes obtained from the instance.

    The keys and descriptions of the retrieved attributes are:
    - `errcodes: str`: the `errno` and `winerror` codes
    - `strerror: str`: the error message string, normalized (see below)
    - `filename1: str`: the first filename involved in the exception
    - `filename2: str`: the second filename involved in the exception

    Attributes are not guaranteed to exist, and in that case, the stored value will be `None`, to make the dictionary easier to process, for example, for replacing missing values with a marker, etc.

    **Note**: the `errno` and `winerror` codes are combined with a slash character if both are present.

    **Note**: the returned error message is normalized if present. The first letter is uppercased and the final period (if any) is removed.

    **Note**: there may be zero, one, or two paths involved depending on the operation which caused the exception to be raised.
- `run(`\
    `    command: collections.abc.Sequence[str],`\
    `    **kwargs: typing.Any`\
    `) -> subprocess.CompletedProcess[str]`\
    Run *command* with convenient defaults.

    It is a simple helper around `subprocess.run()` which uses *kwargs* as arguments and provides convenient defaults.

    For that reason, the keyword arguments accepted in *kwargs* and the return value are the same ones used by `subprocess.run()` itself.
- `timestamp(`\
    `    template: str = '%Y%m%d_%H%M%S'`\
    `) -> str`\
    Produce a timestamp string from the current local date and time.

    The function is a simple alias for `strftime()`, but using a default common *template* for the formatting string. Any valid `strftime()` compatible formatting string can be used.
- `wait_for_keypress(`\
    `    prompt: str = '\nPress any key to continue...'`\
    `) -> None`\
    Wait for a keypress to continue in particular circumstances.

    If `sys.stdout` is attached to a transient console then the function prints a *prompt* message indicating that the program will be paused until a key is pressed. If no *prompt* is provided as an argument, a default string (in English) is used instead.

    It is usually a good idea to include a leading newline character in the *prompt* message to ensure it is clearly separated from previous output from the program.

    On platforms other than `win32`, `NotImplementedError` is raised.

    **Note**: there is no standard method of knowing if a console is transient or not, so determining console transience is entirely based on heuristics.
