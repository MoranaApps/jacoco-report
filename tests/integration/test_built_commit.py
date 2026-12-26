"""
Integration tests: changed lines and their links follow the commit that was built (the checkout's HEAD), not the PR head.

The report is a Shift.java whose line 10 is covered and line 15 is missed. The PR changed line 10 in its head; a base
that moved above the PR shifted the change to line 15 in the merge commit, the commit the job built. The built commit is
read from the checkout's `.git/HEAD` in a temporary workspace (GITHUB_WORKSPACE); its files come from a mocked
commits API.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

import main as jacoco_main
from jacoco_report.model.pull_request_files import BuiltCommit
from jacoco_report.utils.github import GitHub
from tests.integration.helpers import ActionResult, capture_run, make_env_base, mock_github_offline

_PR_FILE = "com/example/shift/Shift.java"
_PR_LINES = frozenset({10})
_HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
_BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
_MERGE_SHA = "1111111111111111111111111111111111111111"
_SHIFTED_LINES = frozenset({15})
_UNKNOWN_BUILT_LOG = "The checked-out commit is unknown; changed lines assume the head of PR #1 was built."

_SHIFT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<report name="Shift Report">
    <package name="com/example/shift">
        <sourcefile name="Shift.java">
            <line nr="10" mi="0" ci="2" mb="0" cb="0"/>
            <line nr="15" mi="1" ci="0" mb="0" cb="0"/>
            <line nr="20" mi="0" ci="3" mb="0" cb="0"/>
            <counter type="INSTRUCTION" missed="1" covered="5"/>
            <counter type="BRANCH" missed="0" covered="0"/>
            <counter type="LINE" missed="1" covered="2"/>
            <counter type="COMPLEXITY" missed="0" covered="1"/>
            <counter type="METHOD" missed="0" covered="1"/>
            <counter type="CLASS" missed="0" covered="1"/>
        </sourcefile>
    </package>
    <counter type="INSTRUCTION" missed="1" covered="5"/>
    <counter type="BRANCH" missed="0" covered="0"/>
    <counter type="LINE" missed="1" covered="2"/>
    <counter type="COMPLEXITY" missed="0" covered="1"/>
    <counter type="METHOD" missed="0" covered="1"/>
    <counter type="CLASS" missed="0" covered="1"/>
</report>
"""

_MERGE_PARENTS = (_BASE_SHA, _HEAD_SHA)
_OTHER_BRANCH_SHA = "2222222222222222222222222222222222222222"
_NESTED_SHA = "3333333333333333333333333333333333333333"
_GROUP_NAME = "shift"


def _workspace(root: Path, head: str | None) -> Path:
    """A workspace with the Shift report and, when head is given, a checkout whose HEAD is that commit."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "jacoco.xml").write_text(_SHIFT_XML, encoding="utf-8")
    if head is not None:
        (root / ".git").mkdir()
        (root / ".git" / "HEAD").write_text(head + "\n", encoding="utf-8")
    return root


def _record_outputs(mocker: MockerFixture, name: str) -> dict[str, str]:
    """Record the (name, value) calls of an action-output writer; the writer still runs."""
    calls: dict[str, str] = {}
    writer = getattr(jacoco_main, name)

    def _write(output_name: str, value: str) -> None:
        calls[output_name] = value
        return writer(output_name, value)

    mocker.patch.object(jacoco_main, name, side_effect=_write)
    return calls


class _Run:
    """The outcome of one offline run: exit code, stdout, the posted body, the outputs and the commit mock."""

    def __init__(self, result: ActionResult, body: str, outputs: dict[str, str], commit_mock, head_mock) -> None:
        self.result = result
        self.body = body
        self.outputs = outputs
        self.commit_mock = commit_mock
        self.head_mock = head_mock


def _run(
    mocker: MockerFixture,
    reports: Path,
    workspace: Path | None,
    commit: BuiltCommit | None = None,
    head_sha: str | None = _HEAD_SHA,
    pr_merge_sha: str | None = None,
    event_pr_number: int = 1,
    **overrides: str,
) -> _Run:
    """
    Run the action on the reports under `reports`. GITHUB_WORKSPACE is `workspace` (unset when None). The built
    commit answers `commit` (None: unreadable). GITHUB_SHA is the merge commit, as on a pull_request event, unless
    overridden; `pr_merge_sha` is the merge commit the API names for the PR. The event is for
    PR `event_pr_number`; the run is for PR 1.
    """
    bodies = mock_github_offline(mocker, [_PR_FILE], {_PR_FILE: _PR_LINES})
    head_mock = mocker.patch.object(GitHub, "get_pull_request_head_sha", return_value=head_sha)
    commit_mock = mocker.patch.object(GitHub, "get_commit", return_value=commit)
    mocker.patch.object(GitHub, "get_pull_request_merge_sha", return_value=pr_merge_sha, create=True)
    outputs = _record_outputs(mocker, "set_action_output")

    event = reports.parent / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": event_pr_number, "head": {"sha": _HEAD_SHA}}}), encoding="utf-8"
    )
    env = make_env_base(
        **{
            "GITHUB_EVENT_PATH": str(event),
            "INPUT_PATHS": str(reports / "**" / "jacoco.xml"),
            "GITHUB_SHA": _MERGE_SHA,
            **overrides,
        }
    )
    if workspace is not None:
        env["GITHUB_WORKSPACE"] = str(workspace)
    result = capture_run(env)
    return _Run(
        result=result,
        body=bodies[0] if bodies else "",
        outputs=dict(outputs),
        commit_mock=commit_mock,
        head_mock=head_mock,
    )


def test_changed_lines_and_links_follow_the_built_merge_commit(mocker: MockerFixture, tmp_path: Path) -> None:
    """The merge commit moved the change to line 15: the coverage and the range use line 15, linked to the merge."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(mocker, workspace, workspace, commit)

    assert run.result.exit_code == 0, run.result.stdout
    assert float(run.outputs["coverage-changed-lines"]) == 0.0
    assert f"[L15](https://github.com/owner/repo/blob/{_MERGE_SHA}/{_PR_FILE}" in run.body
    assert "[L10]" not in run.body
    run.commit_mock.assert_called_once_with(_MERGE_SHA)


def test_built_commit_with_the_pr_lines_gives_the_run_it_gives_without_a_checkout(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """The merge changed the same lines as the PR: the run's outputs and comment equal a run with no checkout."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    same = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _PR_LINES})

    with_checkout = _run(mocker, workspace, workspace, same)
    without_checkout = _run(mocker, _workspace(tmp_path / "plain", head=None), None)

    assert with_checkout.result.exit_code == 0, with_checkout.result.stdout
    assert with_checkout.outputs == without_checkout.outputs
    assert with_checkout.body == without_checkout.body


def test_built_head_commit_is_used_without_a_commit_request(mocker: MockerFixture, tmp_path: Path) -> None:
    """A checkout of the PR head needs no commit request: the lines and the links are the head's."""
    workspace = _workspace(tmp_path / "ws", head=_HEAD_SHA)

    run = _run(mocker, workspace, workspace, commit=None)

    assert run.result.exit_code == 0, run.result.stdout
    run.commit_mock.assert_not_called()
    assert float(run.outputs["coverage-changed-lines"]) == 100.0


def test_built_commit_that_is_neither_head_nor_its_merge_skips_changed_lines(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """A local commit after the PR head: no wrong numbers are shown, the run warns once and does not fail."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    unrelated = BuiltCommit(parents=(_BASE_SHA,), changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(mocker, workspace, workspace, unrelated)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.result.stdout.count("::warning::Changed lines are not computed") == 1
    assert "neither the head of PR #1 nor its merge commit" in run.result.stdout
    assert "[L15]" not in run.body
    assert "[L10]" not in run.body
    assert "/blob/" not in run.body


@pytest.mark.parametrize("commit", [BuiltCommit(parents=(_BASE_SHA,)), None], ids=["neither", "unreadable"])
def test_skipped_changed_lines_give_one_warning_and_the_real_reason(
    mocker: MockerFixture, tmp_path: Path, commit: BuiltCommit | None
) -> None:
    """A run-wide skip is one annotation, and the comment does not blame a missing patch or missing line data."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)

    run = _run(mocker, workspace, workspace, commit)

    assert run.result.stdout.count("::warning::") == 1, run.result.stdout
    assert "no patch from GitHub" not in run.body
    assert "the checked-out commit could not be matched to this pull request" in run.body
    assert _PR_FILE in run.body


def test_merge_of_the_head_into_another_branch_skips_changed_lines(mocker: MockerFixture, tmp_path: Path) -> None:
    """A merge of the PR head that GitHub did not make for this PR can hold other branches' changes: it is not used."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(
        mocker,
        workspace,
        workspace,
        commit,
        pr_merge_sha=_OTHER_BRANCH_SHA,
        GITHUB_SHA="4444444444444444444444444444444444444444",
    )

    assert run.result.exit_code == 0, run.result.stdout
    assert "neither the head of PR #1 nor its merge commit" in run.result.stdout
    assert run.outputs["coverage-changed-lines"] == ""


def test_merge_commit_of_another_pr_with_the_same_head_is_not_used(mocker: MockerFixture, tmp_path: Path) -> None:
    """pr-number selects PR 1, the event is PR 2 of the same head into another base: GITHUB_SHA is PR 2's merge."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(mocker, workspace, workspace, commit, pr_merge_sha=_OTHER_BRANCH_SHA, event_pr_number=2)

    assert run.result.exit_code == 0, run.result.stdout
    assert "neither the head of PR #1 nor its merge commit" in run.result.stdout
    assert run.outputs["coverage-changed-lines"] == ""


def test_merge_commit_named_by_the_api_is_used(mocker: MockerFixture, tmp_path: Path) -> None:
    """A checkout of refs/pull/N/merge can be newer than GITHUB_SHA; the PR's merge commit from the API proves it."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(mocker, workspace, workspace, commit, pr_merge_sha=_MERGE_SHA, GITHUB_SHA=_OTHER_BRANCH_SHA)

    assert float(run.outputs["coverage-changed-lines"]) == 0.0
    assert "[L15]" in run.body


def test_unknown_head_keeps_the_pr_lines_and_logs_it(mocker: MockerFixture, tmp_path: Path) -> None:
    """Without the PR head the built commit cannot be checked: the PR's lines stay and the job log says so."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)

    run = _run(mocker, workspace, workspace, head_sha=None)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.outputs["coverage-changed-lines"] == "100.0"
    assert "The head of PR #1 is unknown; changed lines assume it was built." in run.result.stdout
    run.commit_mock.assert_not_called()


def test_unreadable_built_commit_skips_changed_lines(mocker: MockerFixture, tmp_path: Path) -> None:
    """The commit's files cannot be read: the changed lines are unknown and one warning names the commit."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)

    run = _run(mocker, workspace, workspace, commit=None)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.result.stdout.count("::warning::Changed lines are not computed") == 1
    assert "could not be read from GitHub" in run.result.stdout
    assert "[L10]" not in run.body
    assert "[L15]" not in run.body


def test_undeterminable_built_commit_keeps_the_pr_lines_and_logs_once(mocker: MockerFixture, tmp_path: Path) -> None:
    """No checkout to read: today's PR-head lines and links, one job-log warning and no annotation."""
    workspace = _workspace(tmp_path / "ws", head=None)

    run = _run(mocker, workspace, workspace, commit=None)

    assert run.result.exit_code == 0, run.result.stdout
    run.commit_mock.assert_not_called()
    assert run.result.stdout.count(_UNKNOWN_BUILT_LOG) == 1
    assert "::warning::Changed lines are not computed" not in run.result.stdout
    assert float(run.outputs["coverage-changed-lines"]) == 100.0


def test_no_workspace_keeps_the_pr_lines_and_logs_once(mocker: MockerFixture, tmp_path: Path) -> None:
    """GITHUB_WORKSPACE unset (a run outside the action): the same fallback as an undeterminable commit."""
    run = _run(mocker, _workspace(tmp_path / "plain", head=None), None, commit=None)

    assert run.result.exit_code == 0, run.result.stdout
    run.commit_mock.assert_not_called()
    assert run.result.stdout.count(_UNKNOWN_BUILT_LOG) == 1


def test_pr_number_unset_reads_the_head_from_the_event_payload(mocker: MockerFixture, tmp_path: Path) -> None:
    """Without pr-number the head comes from the event payload; the merge commit is still the one built."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})
    event = tmp_path / "event.json"
    event.write_text(
        json.dumps({"pull_request": {"number": 1, "head": {"sha": _HEAD_SHA}}}),
        encoding="utf-8",
    )

    run = _run(mocker, workspace, workspace, commit, INPUT_PR_NUMBER="", GITHUB_EVENT_PATH=str(event))

    assert run.result.exit_code == 0, run.result.stdout
    assert float(run.outputs["coverage-changed-lines"]) == 0.0
    assert f"[L15](https://github.com/owner/repo/blob/{_MERGE_SHA}/{_PR_FILE}" in run.body


def test_merge_of_another_branch_is_not_taken_for_the_head_merge(mocker: MockerFixture, tmp_path: Path) -> None:
    """A merge whose second parent is not the PR head has other changed lines: they are not shown as the PR's."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    other_merge = BuiltCommit(parents=(_BASE_SHA, _OTHER_BRANCH_SHA), changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(mocker, workspace, workspace, other_merge)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.result.stdout.count("::warning::Changed lines are not computed") == 1
    assert "[L15]" not in run.body
    assert "[L10]" not in run.body


def test_changed_lines_gate_uses_the_built_merge_commit_numbers(mocker: MockerFixture, tmp_path: Path) -> None:
    """The merge commit's change is missed (0%), so a 50% gate fails the run; the PR's own line (100%) would pass."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(
        mocker,
        workspace,
        workspace,
        commit,
        INPUT_CHANGED_LINES_THRESHOLD="50",
        INPUT_FAIL_ON_THRESHOLD="changed-lines",
    )

    assert run.result.exit_code == 1, run.result.stdout
    assert "Global changed-lines coverage 0.0 is below the threshold 50.0." in run.result.stdout


def test_changed_lines_gate_does_not_fail_the_run_when_the_lines_are_unknown(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """Unknown changed lines are not measured: the 50% gate passes instead of failing on a made-up 0%."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    unrelated = BuiltCommit(parents=(_BASE_SHA,), changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(
        mocker,
        workspace,
        workspace,
        unrelated,
        INPUT_CHANGED_LINES_THRESHOLD="50",
        INPUT_FAIL_ON_THRESHOLD="changed-lines",
    )

    assert run.result.exit_code == 0, run.result.stdout
    assert "below the threshold" not in run.result.stdout


def _write_report(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_SHIFT_XML, encoding="utf-8")


def _group_yaml(glob: str) -> str:
    return f"- name: {_GROUP_NAME}\n  paths:\n    - {glob}\n"


def test_report_listed_only_in_a_report_group_uses_the_built_merge_commit(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """The only report is in a group: its uncovered changed line is the merge commit's L15, linked to the merge."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    _write_report(workspace / "group" / "jacoco.xml")
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})

    run = _run(
        mocker,
        workspace / "none",
        workspace,
        commit,
        INPUT_REPORT_GROUPS=_group_yaml(str(workspace / "group" / "**" / "jacoco.xml")),
    )

    assert run.result.exit_code == 0, run.result.stdout
    assert float(run.outputs["coverage-changed-lines"]) == 0.0
    assert f"[L15](https://github.com/owner/repo/blob/{_MERGE_SHA}/{_PR_FILE}" in run.body
    assert "[L10]" not in run.body


def test_report_group_in_a_nested_checkout_with_another_head_makes_the_built_commit_unknown(
    mocker: MockerFixture, tmp_path: Path
) -> None:
    """A group report in a nested checkout holding another commit: the built commit is unknown, the PR lines stay."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    _write_report(workspace / "group" / "jacoco.xml")
    nested = workspace / "group"
    (nested / ".git").mkdir()
    (nested / ".git" / "HEAD").write_text(_NESTED_SHA + "\n", encoding="utf-8")

    run = _run(
        mocker,
        workspace,
        workspace,
        commit=None,
        INPUT_PATHS=str(workspace / "jacoco.xml"),
        INPUT_REPORT_GROUPS=_group_yaml(str(workspace / "group" / "**" / "jacoco.xml")),
    )

    assert run.result.exit_code == 0, run.result.stdout
    run.commit_mock.assert_not_called()
    assert run.result.stdout.count(_UNKNOWN_BUILT_LOG) == 1
    assert float(run.outputs["coverage-changed-lines"]) == 100.0


def test_job_summary_links_the_built_merge_commit(mocker: MockerFixture, tmp_path: Path) -> None:
    """report-target summary: the job summary's links point at the merge commit, as the changed lines do."""
    workspace = _workspace(tmp_path / "ws", head=_MERGE_SHA)
    commit = BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES})
    summary = tmp_path / "summary.md"

    run = _run(
        mocker,
        workspace,
        workspace,
        commit,
        INPUT_REPORT_TARGET="summary",
        GITHUB_STEP_SUMMARY=str(summary),
    )

    assert run.result.exit_code == 0, run.result.stdout
    assert run.body == ""
    text = summary.read_text(encoding="utf-8")
    assert f"[L15](https://github.com/owner/repo/blob/{_MERGE_SHA}/{_PR_FILE}" in text
    assert f"/blob/{_HEAD_SHA}/" not in text


@pytest.mark.parametrize(
    ("built", "commit"),
    [
        pytest.param(_HEAD_SHA, None, id="built-is-the-head"),
        pytest.param(
            _MERGE_SHA, BuiltCommit(parents=_MERGE_PARENTS, changed_lines={_PR_FILE: _SHIFTED_LINES}), id="merge"
        ),
    ],
)
def test_head_is_read_from_the_api_once_per_run(
    mocker: MockerFixture, tmp_path: Path, built: str, commit: BuiltCommit | None
) -> None:
    """The head SHA is requested once, for the comparison and the links, when the built commit is known."""
    workspace = _workspace(tmp_path / "ws", head=built)

    run = _run(mocker, workspace, workspace, commit)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_mock.call_count == 1


def test_head_is_read_at_most_once_when_the_built_commit_is_unknown(mocker: MockerFixture, tmp_path: Path) -> None:
    """With no checkout the links need the head, and it is still requested only once."""
    run = _run(mocker, _workspace(tmp_path / "plain", head=None), None, commit=None)

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_mock.call_count <= 1
