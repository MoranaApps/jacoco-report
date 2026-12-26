"""
Unit tests for align_with_built_commit: the changed lines and link commit when the built commit is known.

The checkout is a real `.git/HEAD` in a temporary workspace (GITHUB_WORKSPACE); the GitHub client is mocked.
"""

from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from jacoco_report.evaluator.built_commit import align_with_built_commit
from jacoco_report.model.pull_request_files import BuiltCommit, PullRequestFiles
from jacoco_report.utils.github import GitHub

_HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
_BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
_MERGE_SHA = "1111111111111111111111111111111111111111"


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout whose HEAD is the merge commit, set as GITHUB_WORKSPACE; GITHUB_SHA names it too."""
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text(_MERGE_SHA + "\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("GITHUB_SHA", _MERGE_SHA)
    return tmp_path


def test_unknown_head_does_not_request_the_built_commit(mocker: MockerFixture, workspace: Path) -> None:
    """Without the PR head nothing can be compared: the PR's lines are kept and the links have no commit."""
    gh = mocker.Mock(spec=GitHub)
    gh.get_commit.return_value = BuiltCommit(parents=(_BASE_SHA, _HEAD_SHA), changed_lines={"a.py": frozenset({15})})
    pr_files = PullRequestFiles(filenames=["a.py"], changed_lines={"a.py": frozenset({10})})

    result, link_sha = align_with_built_commit(gh, 1, pr_files, ["jacoco.xml"], head=lambda: None)

    gh.get_commit.assert_not_called()
    assert result is pr_files
    assert link_sha() is None


def test_file_missing_from_the_built_commit_has_unknown_lines(mocker: MockerFixture, workspace: Path) -> None:
    """A PR file the merge commit's file list lacks has unknown lines, not an empty set; the other files keep theirs."""
    gh = mocker.Mock(spec=GitHub)
    gh.get_commit.return_value = BuiltCommit(
        parents=(_BASE_SHA, _HEAD_SHA),
        changed_lines={"a.py": frozenset({15})},
    )
    pr_files = PullRequestFiles(
        filenames=["a.py", "b.py"],
        changed_lines={"a.py": frozenset({10}), "b.py": frozenset({3})},
    )

    result, link_sha = align_with_built_commit(gh, 1, pr_files, ["jacoco.xml"], head=lambda: _HEAD_SHA)

    assert result.filenames == ["a.py", "b.py"]
    assert result.changed_lines == {"a.py": frozenset({15}), "b.py": None}
    assert link_sha() == _MERGE_SHA
