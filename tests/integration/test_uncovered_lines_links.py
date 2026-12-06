"""
Integration tests: the uncovered changed lines of the changed-files table, their head-commit links, and the outputs.

The scenario is the changed-lines one (tests/data/changed_lines): Covered.java has changed lines 10-15 with
instruction lines 11, 13 and others missed; Excluded.java has no PR patch. The head commit comes from the mocked
pull-request API (INPUT_PR_NUMBER is set by make_env_base), unless a test overrides it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

import main as jacoco_main
from jacoco_report.utils.enums import CommentLevelEnum
from tests.integration.helpers import (
    DATA_DIR,
    ActionResult,
    capture_run,
    make_env_base,
    mock_github_offline,
)

_CHANGED_LINES_GLOB = str(DATA_DIR / "changed_lines" / "**" / "jacoco.xml")
_CHANGED_FILES = ["com/example/changed/Covered.java", "com/example/changed/Excluded.java"]
_CHANGED_LINES_BY_FILE = {
    "com/example/changed/Covered.java": frozenset({10, 11, 12, 13, 14, 15}),
    "com/example/changed/Excluded.java": None,
}
_HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
_TABLE_HEADER = "| File Path | Coverage | Changed lines | Uncovered lines |"
_UNKNOWN_HEAD_WARNING = "Head commit of PR #1 is unknown"
# A link to an uncovered range: "[L11](...)". Matches the text the cell renders for a linked range.
_LINK = re.compile(r"\[(L\d+(?:–L\d+)?)\]\([^)]*\)")


@dataclass
class _Run:
    """What one action run produced: the posted bodies, the outputs, the captured result and the head-SHA mock."""

    bodies: list[str]
    outputs: dict[str, str]
    json_outputs: dict[str, str]
    result: ActionResult
    head_sha: MagicMock


def _record_outputs(mocker: MockerFixture, name: str) -> list[tuple[str, str]]:
    """Record the (name, value) calls of an action-output writer, which still writes. Safe to call once per run."""
    calls: list[tuple[str, str]] = []
    writer = getattr(jacoco_main, name)

    def _write(output_name: str, value: str) -> None:
        calls.append((output_name, value))
        return writer(output_name, value)

    mocker.patch.object(jacoco_main, name, side_effect=_write)
    return calls


def _run(
    mocker: MockerFixture,
    head_sha: str | None = _HEAD_SHA,
    comment_level: str = CommentLevelEnum.FULL,
    fail_on_threshold: str = "changed-lines",
    **overrides: str,
) -> _Run:
    """Run the action on the changed-lines scenario with the head-SHA API answering head_sha."""
    bodies = mock_github_offline(mocker, _CHANGED_FILES, _CHANGED_LINES_BY_FILE)
    head = mocker.patch("jacoco_report.utils.github.GitHub.get_pull_request_head_sha", return_value=head_sha)
    outputs = _record_outputs(mocker, "set_action_output")
    json_outputs = _record_outputs(mocker, "set_action_output_text")

    env = make_env_base(
        **{
            "INPUT_PATHS": _CHANGED_LINES_GLOB,
            "INPUT_COMMENT_LEVEL": comment_level,
            "INPUT_SKIP_UNCHANGED": "false",
            "INPUT_FAIL_ON_THRESHOLD": fail_on_threshold,
            **overrides,
        }
    )
    result = capture_run(env)
    return _Run(
        bodies=bodies,
        outputs=dict(outputs),
        json_outputs=dict(json_outputs),
        result=result,
        head_sha=head,
    )


def _cell_links(body: str) -> list[str]:
    return _LINK.findall(body)


def test_unknown_head_sha_lists_the_ranges_without_links_and_keeps_the_result(mocker: MockerFixture) -> None:
    """The head SHA is unknown: the ranges stay as plain text, the run's outputs match the linked run, one warning."""
    linked = _run(mocker)
    unknown = _run(mocker, head_sha=None)

    assert linked.result.exit_code == 0, linked.result.stdout
    assert unknown.result.exit_code == 0, unknown.result.stdout
    assert linked.outputs["coverage-changed-lines"] == "63.64"
    assert unknown.outputs == linked.outputs
    assert unknown.json_outputs == linked.json_outputs

    (body,) = unknown.bodies
    assert "[L11](" not in body
    assert "L11" in body
    (linked_body,) = linked.bodies
    assert body == _LINK.sub(r"\1", linked_body)

    assert unknown.result.stdout.count(_UNKNOWN_HEAD_WARNING) == 1
    assert "the API gave no valid head.sha" in unknown.result.stdout
    assert _UNKNOWN_HEAD_WARNING not in linked.result.stdout


def test_comment_and_job_summary_resolve_the_head_sha_once(mocker: MockerFixture, tmp_path: Path) -> None:
    """report-target both builds the report once for the comment and the summary: one API call."""
    summary = tmp_path / "step_summary.md"

    run = _run(mocker, INPUT_REPORT_TARGET="both", GITHUB_STEP_SUMMARY=str(summary))

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_sha.call_count == 1
    (body,) = run.bodies
    summary_text = summary.read_text(encoding="utf-8")
    assert f"[L11](https://github.com/owner/repo/blob/{_HEAD_SHA}/" in body
    assert f"[L11](https://github.com/owner/repo/blob/{_HEAD_SHA}/" in summary_text


def test_comment_and_job_summary_warn_once_for_an_unknown_head_sha(mocker: MockerFixture, tmp_path: Path) -> None:
    """report-target both with an unknown head SHA: one API call and exactly one warning for both outputs."""
    summary = tmp_path / "step_summary.md"

    run = _run(mocker, head_sha=None, INPUT_REPORT_TARGET="both", GITHUB_STEP_SUMMARY=str(summary))

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_sha.call_count == 1
    assert run.result.stdout.count(_UNKNOWN_HEAD_WARNING) == 1
    (body,) = run.bodies
    assert _cell_links(body) == []
    assert _cell_links(summary.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "comment_level",
    [CommentLevelEnum.FULL, CommentLevelEnum.CHANGED, CommentLevelEnum.FAILED, CommentLevelEnum.FAILED_OR_CHANGED],
)
def test_levels_with_a_changed_files_table_show_the_uncovered_column(mocker: MockerFixture, comment_level: str) -> None:
    """A changed-files table at these levels has the Uncovered lines column and its links."""
    # Every file fails its per-file threshold, so the failed levels keep the table too.
    run = _run(mocker, comment_level=comment_level, INPUT_REPORT_THRESHOLDS_DEFAULT="0*0*99")

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_sha.call_count == 1
    (body,) = run.bodies
    assert _TABLE_HEADER in body
    assert _cell_links(body)
    assert f"[L11](https://github.com/owner/repo/blob/{_HEAD_SHA}/com/example/changed/Covered.java#L11)" in body


@pytest.mark.parametrize("comment_level", [CommentLevelEnum.MINIMAL, CommentLevelEnum.NONE])
def test_levels_without_a_changed_files_table_make_no_head_sha_call(mocker: MockerFixture, comment_level: str) -> None:
    """minimal and none show no changed-files table, so no range is rendered and the head SHA is not read."""
    run = _run(mocker, comment_level=comment_level, INPUT_REPORT_THRESHOLDS_DEFAULT="0*0*99")

    assert run.result.exit_code == 0, run.result.stdout
    assert run.head_sha.call_count == 0
    assert all("Uncovered lines" not in body for body in run.bodies)


def test_outputs_carry_no_uncovered_ranges_or_links(mocker: MockerFixture) -> None:
    """The JSON outputs keep their contract: no uncovered ranges, no links, in reports-coverage or groups-coverage."""
    run = _run(mocker)

    assert run.result.exit_code == 0, run.result.stdout
    for name in ("reports-coverage", "groups-coverage"):
        assert "uncovered" not in run.json_outputs[name], name
        assert "L11" not in run.json_outputs[name], name
        assert "/blob/" not in run.json_outputs[name], name
    assert all("](" not in value for value in run.outputs.values())
