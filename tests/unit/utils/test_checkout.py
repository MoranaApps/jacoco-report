import os

import pytest

from jacoco_report.utils.checkout import read_built_commit

SHA = "a" * 40
OTHER_SHA = "b" * 40
REF = "refs/heads/feature"


def _make_git_dir(directory, head: str) -> str:
    git_dir = directory / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "HEAD").write_text(head + "\n", encoding="utf-8")
    return str(git_dir)


def _report(workspace, relative: str = "jacoco.xml") -> str:
    path = workspace / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("<report/>", encoding="utf-8")
    return str(path)


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    return ws


def test_detached_head_returns_its_sha(workspace):
    _make_git_dir(workspace, SHA)
    assert read_built_commit([_report(workspace)], str(workspace)) == SHA


def test_symbolic_head_resolves_loose_ref(workspace):
    git_dir = _make_git_dir(workspace, f"ref: {REF}")
    os.makedirs(os.path.join(git_dir, "refs", "heads"))
    with open(os.path.join(git_dir, "refs", "heads", "feature"), "w", encoding="utf-8") as f:
        f.write(SHA + "\n")
    assert read_built_commit([_report(workspace)], str(workspace)) == SHA


def test_symbolic_head_resolves_packed_ref(workspace):
    _make_git_dir(workspace, f"ref: {REF}")
    (workspace / ".git" / "packed-refs").write_text(
        f"# pack-refs with: peeled fully-peeled sorted\n{OTHER_SHA} refs/heads/main\n{SHA} {REF}\n^{OTHER_SHA}\n",
        encoding="utf-8",
    )
    assert read_built_commit([_report(workspace)], str(workspace)) == SHA


def test_symbolic_head_without_ref_returns_none(workspace):
    _make_git_dir(workspace, f"ref: {REF}")
    assert read_built_commit([_report(workspace)], str(workspace)) is None


def test_report_in_subdirectory_uses_checkout_root(workspace):
    _make_git_dir(workspace, SHA)
    assert read_built_commit([_report(workspace, "module/target/jacoco.xml")], str(workspace)) == SHA


def test_no_git_directory_returns_none(workspace):
    assert read_built_commit([_report(workspace)], str(workspace)) is None


def test_git_file_returns_none(workspace):
    (workspace / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
    assert read_built_commit([_report(workspace)], str(workspace)) is None


@pytest.mark.parametrize("head", ["not-a-sha", "a" * 39, "g" * 40, "ref: refs/../../etc/passwd", "ref: HEAD"])
def test_invalid_head_returns_none(workspace, head):
    _make_git_dir(workspace, head)
    assert read_built_commit([_report(workspace)], str(workspace)) is None


def test_two_checkouts_with_different_heads_return_none(workspace):
    _make_git_dir(workspace, SHA)
    _make_git_dir(workspace / "nested", OTHER_SHA)
    reports = [_report(workspace), _report(workspace, "nested/jacoco.xml")]
    assert read_built_commit(reports, str(workspace)) is None


def test_two_checkouts_with_equal_heads_return_the_sha(workspace):
    _make_git_dir(workspace, SHA)
    _make_git_dir(workspace / "nested", SHA)
    reports = [_report(workspace), _report(workspace, "nested/jacoco.xml")]
    assert read_built_commit(reports, str(workspace)) == SHA


def test_git_directory_above_workspace_is_not_used(tmp_path, workspace):
    _make_git_dir(tmp_path, SHA)
    assert read_built_commit([_report(workspace)], str(workspace)) is None


def test_report_outside_workspace_is_ignored(tmp_path, workspace):
    _make_git_dir(workspace, SHA)
    outside = _report(tmp_path, "outside/jacoco.xml")
    assert read_built_commit([outside], str(workspace)) == SHA


def test_no_reports_inside_workspace_uses_workspace_root(workspace):
    _make_git_dir(workspace, SHA)
    assert read_built_commit([], str(workspace)) == SHA


@pytest.mark.parametrize("workspace_value", [None, ""])
def test_unset_workspace_returns_none(workspace_value, workspace):
    _make_git_dir(workspace, SHA)
    assert read_built_commit([_report(workspace)], workspace_value) is None


def test_loose_ref_takes_precedence_over_a_stale_packed_ref(workspace):
    _make_git_dir(workspace, f"ref: {REF}")
    git_dir = workspace / ".git"
    os.makedirs(git_dir / "refs" / "heads")
    (git_dir / "refs" / "heads" / "feature").write_text(SHA + "\n", encoding="utf-8")
    (git_dir / "packed-refs").write_text(f"{OTHER_SHA} {REF}\n", encoding="utf-8")
    assert read_built_commit([_report(workspace)], str(workspace)) == SHA


def test_ref_with_a_nul_character_returns_none(workspace):
    _make_git_dir(workspace, "ref: refs/heads/bad\x00name")
    assert read_built_commit([_report(workspace)], str(workspace)) is None
