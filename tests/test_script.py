"""Test suite for running the package as a script."""
from pathlib import Path
import runpy
import sys
from typing import Any

import pytest

import legion

from .helpers import CallableSpy, stub_returning


class Collaborators:
    """Spies installed in place of the functions `legion.__main__` uses.

    The values the spies return are plain attributes which are read at
    call time, so units can tweak them before running the module.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch, project_root: Path) -> None:
        """."""
        self.docs = 'Mock documentation for the project.'
        self.metadata: dict[str, Any] = {'project_root': project_root, 'project': {'readme': 'README.md'}}
        self.metadata_available = True

        self.docs_spy = CallableSpy(self._get_docs)
        self.get_project_metadata_spy = CallableSpy(self._get_metadata)
        monkeypatch.setattr(legion, 'docs', self.docs_spy)
        monkeypatch.setattr(legion, 'get_project_metadata', self.get_project_metadata_spy)

    def _get_docs(self) -> str:
        return self.docs

    def _get_metadata(self) -> dict[str, Any] | None:
        return self.metadata if self.metadata_available else None


def run_main_module() -> SystemExit:
    """Run `legion` as a script and return its SystemExit value."""
    mod_name = legion.__package__

    assert mod_name is not None

    with pytest.raises(SystemExit) as exc:
        runpy.run_module(mod_name)
    return exc.value


@pytest.fixture(autouse=True)
# pylint: disable-next=unused-variable
def restore_excepthook_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Restore `sys.excepthook` to a sane default after each unit."""
    monkeypatch.setattr(sys, 'excepthook', sys.excepthook)


@pytest.fixture(name='collaborators', autouse=True)
# pylint: disable-next=unused-variable
def collaborators_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Collaborators:
    """Replace `legion` collaborators with spies."""
    return Collaborators(monkeypatch, tmp_path)


# pylint: disable-next=unused-variable
def test_main_ensures_utf8_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """."""
    replacement_main = stub_returning(None)
    decorator_spy = CallableSpy(stub_returning(replacement_main))
    monkeypatch.setattr(legion, 'ensure_utf8_output', decorator_spy)

    run_main_module()

    assert decorator_spy.call_count == 1
    _, args, kwargs = decorator_spy.calls[0]
    assert [function.__name__ for function in args] == ['main']
    assert kwargs == {}


# pylint: disable-next=unused-variable
def test_main_returns_none_on_success() -> None:
    """."""
    assert run_main_module().code is None


# pylint: disable-next=unused-variable
def test_main_installs_excepthook() -> None:
    """."""
    run_main_module()

    assert sys.excepthook is legion.excepthook


# pylint: disable-next=unused-variable
def test_main_gets_metadata_and_generates_docs(collaborators: Collaborators) -> None:
    """."""
    run_main_module()

    assert collaborators.get_project_metadata_spy.calls == [(collaborators.metadata, (), {})]
    assert collaborators.docs_spy.calls == [(collaborators.docs, (), {})]


@pytest.mark.parametrize('relative_path', ['IN_PROJECT_ROOT.md', 'docs/IN_SUBDIRECTORY.md'])
# pylint: disable-next=unused-variable
def test_main_writes_docs_to_configured_readme_path(
    tmp_path: Path,
    collaborators: Collaborators,
    relative_path: str,
) -> None:
    """."""
    collaborators.metadata['project']['readme'] = relative_path
    readme_path = tmp_path / relative_path
    readme_path.parent.mkdir(exist_ok=True)

    run_main_module()

    assert readme_path.read_text(encoding='utf-8') == collaborators.docs


# pylint: disable-next=unused-variable
def test_readme_is_replaced_on_each_run(tmp_path: Path, collaborators: Collaborators) -> None:
    """."""
    collaborators.metadata = {'project_root': tmp_path, 'project': {'readme': 'OVERWRITTEN_README.md'}}
    collaborators.docs = 'New, shorter contents.'
    readme_path = collaborators.metadata['project_root'] / collaborators.metadata['project']['readme']
    readme_path.write_text('Old contents which are longer than the new ones.', encoding='utf-8')

    run_main_module()

    assert readme_path.read_text(encoding='utf-8') == collaborators.docs


# pylint: disable-next=unused-variable
def test_main_writes_readme_as_utf8_with_lf_newlines(
    monkeypatch: pytest.MonkeyPatch,
    collaborators: Collaborators,
) -> None:
    """."""
    write_text_spy = CallableSpy(stub_returning(0))
    monkeypatch.setattr(Path, 'write_text', write_text_spy)

    run_main_module()

    assert write_text_spy.calls == [(0, (collaborators.docs,), {'encoding': 'utf-8', 'newline': '\n'})]


# pylint: disable-next=unused-variable
def test_missing_metadata_raises_runtime_error(collaborators: Collaborators) -> None:
    """If metadata is missing, `main()` behavior changes.

    It should not generate the documentation (in short, `docs()` should
    not be called) and it should raise a `RuntimeError` which should not
    be turned into `SystemExit`.

    Finally, the exception hook should be installed anyway.
    """
    collaborators.metadata_available = False

    with pytest.raises(RuntimeError):
        run_main_module()

    assert not collaborators.docs_spy.called
    assert sys.excepthook is legion.excepthook
