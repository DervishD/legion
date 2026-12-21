"""Test units for `get_project_metadata()` function and helpers."""
from copy import deepcopy
import os
from pathlib import Path
import re
import tomllib
from typing import TYPE_CHECKING

import pytest

from legion import (
    _get_version_metadata,  # pyright: ignore[reportPrivateUsage]
    _git_repository_root,  # pyright: ignore[reportPrivateUsage]
    _load_pyproject,  # pyright: ignore[reportPrivateUsage]
    _resolve_metadata,  # pyright: ignore[reportPrivateUsage]
    get_project_metadata,
    run,
)

from .helpers import CallableSpy, stub_raising, stub_returning

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any, NoReturn


class MockCompletedProcess:
    """Mock implementation of `subprocess.CompletedProcess`."""  # ruff: ignore[D204]
    def __init__(self, returncode: int, stdout: str) -> None:
        """."""
        self.returncode = returncode
        self.stdout = stdout


def mock_run_factory(results: list[MockCompletedProcess]) -> Callable[..., MockCompletedProcess]:
    """Produce `legion.run()` replacements.

    Return a closure that returns the next result of the *results* queue
    on every invocation.
    """
    queue = iter(results)
    def mock_run(*_args: object, **_keywords: object) -> MockCompletedProcess:
        return next(queue)
    return mock_run


@pytest.fixture(name='git')
# pylint: disable-next=unused-variable
def git_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., str]:
    """Create a real repository with a single commit in *tmp_path*.

    Make *tmp_path* the working directory.

    Return a function that runs `git` commands inside it.
    """
    isolated_environment = {
        'GIT_CONFIG_GLOBAL': os.devnull,
        'GIT_CONFIG_SYSTEM': os.devnull,
        'GIT_AUTHOR_NAME': 'Example',
        'GIT_AUTHOR_EMAIL': 'example@example.com',
        'GIT_COMMITTER_NAME': 'Example',
        'GIT_COMMITTER_EMAIL': 'example@example.com',
    }
    for name, value in isolated_environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(tmp_path)

    def run_git(*arguments: str) -> str:
        return run(['git', *arguments], cwd=tmp_path, check=True).stdout

    run_git('init')
    run_git('commit', '--allow-empty', '--message', 'first')
    return run_git


@pytest.mark.parametrize('function', [
    pytest.param(_git_repository_root, id='_git_repository_root'),
    pytest.param(_get_version_metadata, id='_get_version_metadata'),
])
# pylint: disable-next=unused-variable
def test_git_executable_not_found(monkeypatch: pytest.MonkeyPatch, function: Callable[[], object]) -> None:
    """Test that the `git` helpers return `None` when they should.

    To wit, when `git` is not installed.
    """
    monkeypatch.setattr('legion.run', stub_raising(FileNotFoundError))

    assert function() is None


@pytest.mark.parametrize(('retval', 'stdout', 'expected'), [
    pytest.param(
        0,
        'example_repo',
        Path('example_repo').resolve(),
        id='baseline',
    ),
    pytest.param(
        0,
        'example_repo\n\n',
        Path('example_repo').resolve(),
        id='with_newlines',
    ),
    pytest.param(
        1,
        '',
        None,
        id='root_not_found',
    ),
])
# pylint: disable-next=unused-variable
def test__git_repository_root(
    monkeypatch: pytest.MonkeyPatch,
    retval: int,
    stdout: str,
    expected: Path | None,
) -> None:
    """Test `_git_repository_root()` helper."""
    run_spy = CallableSpy(mock_run_factory([MockCompletedProcess(retval, stdout)]))
    monkeypatch.setattr('legion.run', run_spy)

    result = _git_repository_root()

    assert result == expected
    assert run_spy.call_count == 1
    _, args, kwargs = run_spy.calls[0]
    assert args == (['git', 'rev-parse', '--show-toplevel'],)
    assert kwargs == {'cwd': Path.cwd(), 'encoding': 'utf-8'}


# pylint: disable-next=unused-variable
def test__git_repository_root_not_in_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Test `_git_repository_root()` outside any repository.

    It uses a real `git` call, to check the expected contract.

    To make sure `git` behavior is correct it must **not** chdir() up to
    find a repository root, because it is not impossible for *tmp_path*
    to sit somewhere deep inside a repository, the environment variable
    `GIT_CEILING_DIRECTORIES` is set to the parent of *tmp_path*.
    """
    monkeypatch.setenv('GIT_CEILING_DIRECTORIES', str(tmp_path.parent))
    monkeypatch.chdir(tmp_path)

    assert _git_repository_root() is None


# pylint: disable-next=unused-variable
def test__load_pyproject_baseline(tmp_path: Path) -> None:
    """Test `_load_pyproject()` baseline."""
    project_name = 'a_project_name'
    project_version = '42.73.137'
    (tmp_path / 'pyproject.toml').write_text(
        '[project]\n'
        f'    name = {project_name!r}\n'
        f'    version = {project_version!r}\n',
        encoding='utf-8',
    )

    result = _load_pyproject(tmp_path)

    assert result == {'project': {'name': project_name, 'version': project_version}}


# pylint: disable-next=unused-variable
def test__load_pyproject_not_found(tmp_path: Path) -> None:
    """Test `_load_pyproject()` when the file does not exist."""
    pyproject_path = tmp_path / 'pyproject.toml'
    pyproject_path.write_text('')
    pyproject_path.unlink()

    assert _load_pyproject(tmp_path) is None


# pylint: disable-next=unused-variable
def test__load_pyproject_directory_not_found(tmp_path: Path) -> None:
    """Test `_load_pyproject()` when the directory does not exist."""
    directory = tmp_path / 'example_directory'
    directory.mkdir()
    directory.rmdir()

    assert _load_pyproject(directory) is None


# pylint: disable-next=unused-variable
def test__load_pyproject_permission_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Test `_load_pyproject()` when the file cannot be read."""
    (tmp_path / 'pyproject.toml').write_text('', encoding='utf-8')
    monkeypatch.setattr(Path, 'read_text', stub_raising(PermissionError))

    assert _load_pyproject(tmp_path) is None


@pytest.mark.parametrize(('contents', 'expected_error'), [
    pytest.param(
        b'this is : not [ valid toml',
        tomllib.TOMLDecodeError,
        id='invalid_toml',
    ),
    pytest.param(
        b'[project]\n'
        b'    name = "\xff"\n',
        UnicodeDecodeError,
        id='invalid_utf8',
    ),
])
# pylint: disable-next=unused-variable
def test__load_pyproject_invalid_contents(tmp_path: Path, contents: bytes, expected_error: type[Exception]) -> None:
    """Test `_load_pyproject()` handles invalid syntax or encoding."""
    (tmp_path / 'pyproject.toml').write_bytes(contents)
    with pytest.raises(expected_error):
        _load_pyproject(tmp_path)


@pytest.mark.parametrize(('changelog_contents', 'expected_release'), [
    pytest.param(
        '## [42.137] 1992-01-12 00:00:00.0 HAL is activated!',
        '42.137',
        id='baseline',
    ),
    pytest.param(
        '## []',
        '',
        id='no_match',
    ),
    pytest.param(
        '',
        '',
        id='empty',
    ),
    pytest.param(
        '## [2.0]\n'
        '\n'
        'Latest version.\n'
        '\n'
        '## [1.0]\n'
        '\n'
        'Older version.\n',
        '2.0',
        id='first_heading_wins',
    ),
    pytest.param(
        '## Unreleased\n'
        '\n'
        'Pending changes.\n'
        '\n'
        '## [1.0]\n'
        '\n'
        'Older changes.\n',
        '',
        id='first_heading_without_version_ends_search',
    ),
    pytest.param(
        '# Changelog\n'
        '\n'
        '### [666.666]\n'
        '\n'
        '## [42.137]\n'
        '\n'
        '## [1.0]\n',
        '42.137',
        id='other_heading_levels_ignored',
    ),
    pytest.param(
        'Notes for version [3.14].\n'
        '\n'
        '## [2.71] New release\n',
        '2.71',
        id='text_before_first_heading_ignored',
    ),
    pytest.param(
        '##[3.14] No space after the marks, will not match!\n'
        '\n'
        '## [1.21] Gigawatts!\n',
        '1.21',
        id='heading_without_space_ignored',
    ),
    pytest.param(
        '## Unreleased 1997-08-30 After Judgement Day!\n'
        '\n'
        '## [2.71]\n',
        '',
        id='date_without_version',
    ),
    pytest.param(
        '## Python 42, Answer to the Ultimate Question of Life, the Universe, and Everything\n',
        '',
        id='bare_integer_without_brackets',
    ),
    pytest.param(
        '## 6.22.0 Bye DOS!\n',
        '',
        id='version_without_brackets',
    ),
    pytest.param(
        '## [88] MPH\n',
        '88',
        id='bracketed_bare_integer',
    ),
    pytest.param(
        '## 2016-01-08 [6.0] Roy Batty is activated!\n',
        '6.0',
        id='date_before_version',
    ),
    pytest.param(
        '## [v0.99.15]\n',
        '0.99.15',
        id='leading_lowercase_v',
    ),
    pytest.param(
        '## [V0.99.15]\n',
        '0.99.15',
        id='leading_uppercase_v',
    ),
    pytest.param(
        '## [vv0.99.15]\n',
        '',
        id='repeated_v',
    ),
])
# pylint: disable-next=unused-variable
def test__get_version_metadata_changelog(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    changelog_contents: str,
    expected_release: str,
) -> None:
    """Test `_get_version_metadata()` changelog handling."""
    mock_tag = '2.7.18'     # Python 2 last release tag.
    mock_distance = '7138'  # Python 2 lifespan, in days.
    mock_hash = '8d21aa2'   # Python 2 last commit hash.
    mock_branch = 'goodbye2'
    changelog = tmp_path / 'example_CHANGELOG.md'
    changelog.write_text(changelog_contents, encoding='utf-8')
    monkeypatch.setattr('legion.run', mock_run_factory([
        MockCompletedProcess(0, f'v{mock_tag}-{mock_distance}-g{mock_hash}\n'),
        MockCompletedProcess(0, f'{mock_branch}\n'),
    ]))

    result = _get_version_metadata(changelog)

    assert result == {
        'release': expected_release,
        'tag': mock_tag,
        'distance': mock_distance,
        'branch': mock_branch,
        'detached': '',
        'rev': mock_hash,
        'dirty': '',
    }


@pytest.mark.parametrize('read_text_stub', [
    pytest.param(
        stub_raising(FileNotFoundError),
        id='missing',
    ),
    pytest.param(
        stub_raising(PermissionError),
        id='permission_error',
    ),
    pytest.param(
        stub_raising(UnicodeDecodeError('utf-8', b'', 0, 1, '')),
        id='invalid_utf8',
    ),
])
# pylint: disable-next=unused-variable
def test__get_version_metadata_changelog_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    read_text_stub: Callable[..., NoReturn],
) -> None:
    """Test `_get_version_metadata()` with an unavailable changelog."""
    mock_tag = '2.7.18'     # Python 2 last release tag.
    mock_distance = '7138'  # Python 2 lifespan, in days.
    mock_hash = '8d21aa2'   # Python 2 last commit hash.
    mock_branch = 'goodbye2'

    monkeypatch.setattr(Path, 'read_text', read_text_stub)
    monkeypatch.setattr('legion.run', mock_run_factory([
        MockCompletedProcess(0, f'v{mock_tag}-{mock_distance}-g{mock_hash}\n'),
        MockCompletedProcess(0, f'{mock_branch}\n'),
    ]))

    result = _get_version_metadata(tmp_path / 'unavailable_CHANGELOG.md')

    assert result == {
        'release': '',
        'tag': mock_tag,
        'distance': mock_distance,
        'branch': mock_branch,
        'detached': '',
        'rev': mock_hash,
        'dirty': '',
    }


@pytest.mark.parametrize(('results', 'expected'), [
    pytest.param(
        [MockCompletedProcess(1, '')],
        None,
        id='no_metadata',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, 'v2.7.18-7138-g8d21aa2\n'),
            MockCompletedProcess(0, 'branchname\n'),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138', 'branch': 'branchname',
            'detached': '', 'rev': '8d21aa2', 'dirty': '',
        },
        id='baseline_clean',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, 'v2.7.18-7138-g8d21aa2-dirty\n'),
            MockCompletedProcess(0, 'branchname\n'),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138', 'branch': 'branchname',
            'detached': '', 'rev': '8d21aa2', 'dirty': '.dirty',
        },
        id='baseline_dirty',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, '2.7.18-7138-8d21aa2\n'),
            MockCompletedProcess(0, 'branchname\n'),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138', 'branch': 'branchname',
            'detached': '', 'rev': '8d21aa2', 'dirty': '',
        },
        id='neither_v_nor_g',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, 'v2.7.18-7138-g8d21aa2\n'),
            MockCompletedProcess(1, ''),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138', 'branch': '',
            'detached': 'detached', 'rev': '8d21aa2', 'dirty': '',
        },
        id='detached_head',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, 'v2.7.18-7138-g8d21aa2\n'),
            MockCompletedProcess(0, 'branch with,text_and/extra-separators\n'),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138',
            'branch': 'branchxxxwithxxxtextxxxandxxxextraxxxseparators',
            'detached': '', 'rev': '8d21aa2', 'dirty': '',
        },
        id='sanitize_branch',
    ),
    pytest.param(
        [
            MockCompletedProcess(0, 'v2.7.18-7138-g8d21aa2\n'),
            MockCompletedProcess(0, 'branchwithUPPERCASEand/MOREUPPER\n'),
        ],
        {
            'release': '', 'tag': '2.7.18', 'distance': '7138', 'branch': 'branchwithuppercaseandxxxmoreupper',
            'detached': '', 'rev': '8d21aa2', 'dirty': '',
        },
        id='lowercase_branch',
    ),
])
# pylint: disable-next=unused-variable
def test__get_version_metadata_git(
    monkeypatch: pytest.MonkeyPatch,
    results: list[MockCompletedProcess],
    expected: dict[str, str] | None,
) -> None:
    """Test `_get_version_metadata()` `git` output handling."""
    monkeypatch.setattr('legion.run', mock_run_factory(results))

    assert _get_version_metadata() == expected


# pylint: disable-next=unused-variable
def test__get_version_metadata_git_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test the git commands run by `_get_version_metadata()`."""
    run_spy = CallableSpy(mock_run_factory([
        MockCompletedProcess(0, 'v0.42.73-137-ge8c47d1\n'),
        MockCompletedProcess(0, 'main\n'),
    ]))
    monkeypatch.setattr('legion.run', run_spy)

    _get_version_metadata()

    assert [args for _, args, _ in run_spy.calls] == [
        (['git', 'describe', '--long', '--dirty'],),
        (['git', 'symbolic-ref', '--quiet', '--short', 'HEAD'],),
    ]


# pylint: disable-next=unused-variable
def test__resolve_metadata_baseline() -> None:
    """Test `_resolve_metadata()` baseline with default eval prefix."""
    default_eval_prefix = '!!'  # Default value for now…
    original = {
        'toplevel_string': 'There was a button. I pushed it.',
        'toplevel_dict': {'example_key': 'example_value'},
        'local': {
            'string': 'example_string',
            'int': 42,
            'float': 73.137,
            'bool': False,
            'eval': f'{default_eval_prefix}len({{local[string]!r}})',
            'eval_type_preserve': f'{default_eval_prefix}[42, 73, 137]',
            'simple_interpolation': '{local[eval]}/{toplevel_string}',
            'chained_interpolation': '{local[simple_interpolation]}/{toplevel_dict[example_key]}',
            'list': [
                42,
                'example_string_in_list',
                {'int_in_dict_in_list': 42, 'string_in_dict_in_list': 'example_string_in_dict_in_list'},
            ],
            'dict': {
                'int_in_dict': 42,
                'string_in_dict': 'example_string_in_dict',
                'list_in_dict': [42, 'examples_string_in_list_in_dict'],
            },
            'empty_list': [],
            'empty_dict': {},
        },
    }
    pristine_copy = deepcopy(original)

    assert _resolve_metadata(original, default_eval_prefix) == {
        'toplevel_string': 'There was a button. I pushed it.',
        'toplevel_dict': {'example_key': 'example_value'},
        'local': {
            'string': 'example_string',
            'int': 42,
            'float': 73.137,
            'bool': False,
            'eval': 14,
            'eval_type_preserve': [42, 73, 137],
            'simple_interpolation': '14/There was a button. I pushed it.',
            'chained_interpolation': '14/There was a button. I pushed it./example_value',
            'list': [
                42,
                'example_string_in_list',
                {'int_in_dict_in_list': 42, 'string_in_dict_in_list': 'example_string_in_dict_in_list'},
            ],
            'dict': {
                'int_in_dict': 42,
                'string_in_dict': 'example_string_in_dict',
                'list_in_dict': [42, 'examples_string_in_list_in_dict'],
            },
            'empty_list': [],
            'empty_dict': {},
        },
    }
    assert pristine_copy == original


# pylint: disable-next=unused-variable
def test__resolve_metadata_unresolvable_placeholder() -> None:
    """Test that unresolvable placeholders raise `KeyError`."""
    unresolvable_key = 'unresolvable'
    metadata = {'local': {'a_key': f'{{{unresolvable_key}[placeholder]}}'}}
    with pytest.raises(KeyError, match=unresolvable_key):
        _resolve_metadata(metadata, '')


@pytest.mark.parametrize(('eval_prefix', 'sample_metadata', 'expected_metadata'), [
    pytest.param(
        '@@',
        {'local': {'value': '@@6 * 7'}},
        {'local': {'value': 42}},
        id='custom_prefix_baseline',
    ),
    pytest.param(
        '@@',
        {'local': {'value': '!!6 * 7'}},
        {'local': {'value': '!!6 * 7'}},
        id='custom_prefix_other_prefix_ignored',
    ),
    pytest.param(
        '@@',
        {'local': {'value': 'x@@6 * 7'}},
        {'local': {'value': 'x@@6 * 7'}},
        id='prefix_must_be_at_the_start',
    ),
    pytest.param(
        '@@',
        {'name': 'a_name', 'local': {'value': '@@len({name!r})'}},
        {'name': 'a_name', 'local': {'value': 6}},
        id='placeholders_are_resolved_before_evaluation',
    ),
    pytest.param(
        '',
        {'local': {'value': '6 * 7'}},
        {'local': {'value': '6 * 7'}},
        id='empty_prefix_disables_evaluation',
    ),
])
# pylint: disable-next=unused-variable
def test__resolve_metadata_eval_prefix(
    eval_prefix: str,
    sample_metadata: dict[str, Any],
    expected_metadata: dict[str, Any],
) -> None:
    """Test `_resolve_metadata()` eval prefix handling."""
    assert _resolve_metadata(sample_metadata, eval_prefix) == expected_metadata


# pylint: disable-next=unused-variable
def test_get_project_metadata_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test `get_project_metadata()` baseline."""
    mock_project_root = Path('/example/mock/project_root')
    mock_tag = '2.7.18'
    monkeypatch.setattr('legion._git_repository_root', stub_returning(mock_project_root))
    monkeypatch.setattr('legion._load_pyproject', stub_returning({
        'project': {'name': 'a_project_name'},
        'tool': {'a_project_name': {'name_key': '{project[name]}', 'tag_key': '{version[tag]}'}},
    }))
    monkeypatch.setattr('legion._get_version_metadata', stub_returning({'tag': mock_tag}))

    result = get_project_metadata()

    assert result == {
        'project': {'name': 'a_project_name'},
        'tool': {'a_project_name': {'name_key': 'a_project_name', 'tag_key': mock_tag}},
        'project_root': mock_project_root,
        'version': {'tag': mock_tag},
        'local': {'name_key': 'a_project_name', 'tag_key': mock_tag},
    }


@pytest.mark.parametrize('pyproject_contents', [
    pytest.param(
        {'project': {'name': 'a_project_name'}},
        id='no_local_table',
    ),
    pytest.param(
        {'project': {'name': 'a_project_name'}, 'tool': {'other_project': {'other_key': 'other_value'}}},
        id='no_local_for_project',
    ),
    pytest.param(
        {'project': {}, 'tool': {'a_project_name': {'local_key': 'local_value'}}},
        id='no_project_name',
    ),
    pytest.param(
        {'tool': {'a_project_name': {'local_key': 'local_value'}}},
        id='no_project_table',
    ),
])
# pylint: disable-next=unused-variable
def test_get_project_metadata_empty_local(
    monkeypatch: pytest.MonkeyPatch,
    pyproject_contents: dict[str, Any],
) -> None:
    """Test `get_project_metadata()` missing `local` table handling."""
    mock_project_root = Path('/example/mock/project_root')
    mock_tag = '2.7.18'
    monkeypatch.setattr('legion._git_repository_root', stub_returning(mock_project_root))
    monkeypatch.setattr('legion._load_pyproject', stub_returning(deepcopy(pyproject_contents)))
    monkeypatch.setattr('legion._get_version_metadata', stub_returning({'tag': mock_tag}))

    result = get_project_metadata()

    assert result == pyproject_contents | {
        'project_root': mock_project_root,
        'version': {'tag': mock_tag},
        'local': {},
    }


@pytest.mark.parametrize(('call_keywords', 'expected_prefix'), [
    pytest.param(
        {},
        '!!',  # Default eval prefix, hardcoded on purpose.
        id='default_prefix',
    ),
    pytest.param(
        {'eval_prefix': '@@'},
        '@@',
        id='custom_prefix',
    ),
])
# pylint: disable-next=unused-variable
def test_get_project_metadata_forwards_eval_prefix(
    monkeypatch: pytest.MonkeyPatch,
    call_keywords: dict[str, str],
    expected_prefix: str,
) -> None:
    """Test that `get_project_metadata()` forwards *eval_prefix*."""
    mock_project_root = Path('/example/mock/project_root')
    mock_pyproject_contents: dict[str, str] = {}
    mock_version: dict[str, str] = {}
    resolved_metadata = {'resolved_metadata_called': True}
    resolve_spy = CallableSpy(stub_returning(resolved_metadata))
    monkeypatch.setattr('legion._git_repository_root', stub_returning(mock_project_root))
    monkeypatch.setattr('legion._load_pyproject', stub_returning(mock_pyproject_contents))
    monkeypatch.setattr('legion._get_version_metadata', stub_returning(mock_version))
    monkeypatch.setattr('legion._resolve_metadata', resolve_spy)

    result = get_project_metadata(**call_keywords)

    assert result == resolved_metadata
    assert resolve_spy.call_count == 1
    assert resolve_spy.calls[0][1][1] == expected_prefix


@pytest.mark.parametrize('failing_stage', [
    '_git_repository_root',
    '_load_pyproject',
    '_get_version_metadata',
])
# pylint: disable-next=unused-variable
def test_get_project_metadata_returns_none(monkeypatch: pytest.MonkeyPatch, failing_stage: str) -> None:
    """Test `get_project_metadata()` returns `None` when it should.

    Currently it works in stages, so the rows are which stage fails, and
    in which order.
    """
    valid_stages = {
        '_git_repository_root': Path('/example/fake/project_root'),
        '_load_pyproject': {'project': {'name': 'example_project'}},
        '_get_version_metadata': {'tag': '0.0.7'},
    }
    spies: dict[str, CallableSpy[..., object]] = {}
    for stage, value in valid_stages.items():
        spies[stage] = CallableSpy(stub_returning(None if stage == failing_stage else value))
        monkeypatch.setattr(f'legion.{stage}', spies[stage])

    assert get_project_metadata() is None

    stages_reached = [stage for stage, spy in spies.items() if spy.called]
    stage_names = list(valid_stages)
    assert stages_reached == stage_names[:stage_names.index(failing_stage) + 1]


@pytest.mark.parametrize('exception', [
    pytest.param(
        tomllib.TOMLDecodeError('', '', 0),
        id='invalid_toml',
    ),
    pytest.param(
        UnicodeDecodeError('utf-8', b'', 0, 1, ''),
        id='invalid_utf8',
    ),
])
# pylint: disable-next=unused-variable
def test_get_project_metadata_unloadable_pyproject(
    monkeypatch: pytest.MonkeyPatch,
    exception: Exception,
) -> None:
    """Test that `None` is returned when `pyproject.toml` cannot be loaded."""
    version_metadata_spy = CallableSpy(stub_returning(dict[str, str]()))
    monkeypatch.setattr('legion._git_repository_root', stub_returning(Path()))
    monkeypatch.setattr('legion._load_pyproject', stub_raising(exception))
    monkeypatch.setattr('legion._get_version_metadata', version_metadata_spy)

    assert get_project_metadata() is None
    assert not version_metadata_spy.called


# pylint: disable-next=unused-variable,redefined-outer-name
def test_git_output_clean_repo(git: Callable[..., str]) -> None:
    """Test `git` output against a real, clean repository."""
    mock_tag = '0'
    branch = git('branch', '--show-current').strip()

    git('tag', '--annotate', f'v{mock_tag}', '--message', 'release')

    # `changelog_path` must be passed explicitly in this unit!
    metadata = _get_version_metadata(changelog_path=None)
    repo_root = _git_repository_root()

    assert repo_root == Path.cwd().resolve()
    assert metadata is not None
    assert re.fullmatch(r'[0-9a-f]{7,40}', metadata['rev'])
    assert metadata == {
        'release': '',
        'tag': mock_tag,
        'distance': '0',
        'branch': branch,
        'detached': '',
        'rev': metadata['rev'], ''
        'dirty': '',
    }


# pylint: disable-next=unused-variable,redefined-outer-name
def test_git_output_in_dirty_detached_repo(git: Callable[..., str], tmp_path: Path) -> None:
    """Test `git` output against a 'full-featured' repository.

    The repository is in detached state, tagged and dirty.
    """
    new_file = tmp_path / 'new_file.txt'
    mock_tag = '0'

    new_file.write_text('original contents\n', encoding='utf-8')

    git('tag', '--annotate', f'v{mock_tag}', '--message', 'release')
    git('add', new_file.name)
    git('commit', '--all', '--message', 'New file added')
    git('checkout', '--detach')

    new_file.write_text('changed contents\n', encoding='utf-8')

    # `changelog_path` must be passed explicitly in this unit!
    result = _get_version_metadata(changelog_path=None)

    assert result is not None
    assert result['tag'] == mock_tag
    assert result['distance'] == '1'
    assert result['branch'] == ''  # pylint: disable=use-implicit-booleaness-not-comparison-to-string
    assert result['detached'] == 'detached'
    assert result['dirty'] == '.dirty'



@pytest.mark.usefixtures('git')
# pylint: disable-next=unused-variable,redefined-outer-name
def test_git_output_in_untagged_repo() -> None:
    """Test `git` output against an untagged repo."""
    # `changelog_path` must be passed explicitly in this unit!
    assert _get_version_metadata(changelog_path=None) is None


# pylint: disable-next=unused-variable,redefined-outer-name
def test_git_output_in_lightweight_tagged_repo(git: Callable[..., str]) -> None:
    """Test `git` output against a lightweight tagged repo."""
    git('tag', 'lightweight_tag')

    # `changelog_path` must be passed explicitly in this unit!
    assert _get_version_metadata(changelog_path=None) is None
