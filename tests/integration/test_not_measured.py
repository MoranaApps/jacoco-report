"""
End-to-end checks for changed files whose diff holds no executable line (not measured).

The report has Commented.java at 0 % whole-file coverage and Tested.java covered; the baseline has both at other
coverage. A PR that only touches comment lines of Commented.java must not fail the per-file check.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

import main as jacoco_main
from tests.integration.helpers import ActionResult, capture_run, make_env_base, mock_github_offline

FIXTURES_DIR = Path(__file__).parent / "fixtures"
_GLOB = str(FIXTURES_DIR / "not_measured" / "**" / "jacoco.xml")
_BASELINE_GLOB = str(FIXTURES_DIR / "not_measured_baseline" / "**" / "jacoco.xml")
_COMMENTED = "com/example/notmeasured/Commented.java"
_TESTED = "com/example/notmeasured/Tested.java"
_PR_FILES = [_COMMENTED, _TESTED]
# Lines 2 and 3 of Commented.java are comments (no <line> entry); line 5 of Tested.java is covered.
_COMMENT_ONLY: dict[str, frozenset[int] | None] = {_COMMENTED: frozenset({2, 3}), _TESTED: frozenset({5})}
_NOT_MEASURED_WARNING = (
    "Changed-files coverage skipped 1 changed file(s) (the diff has no executable lines, so they are left out of "
    f"the average and the per-file check): {_COMMENTED}."
)


def _run(
    mocker: MockerFixture,
    changed_files: list[str],
    changed_lines: dict[str, frozenset[int] | None],
    **overrides: str,
) -> tuple[str, dict[str, str], dict[str, str], ActionResult]:
    """Run the action on the not-measured scenario; return the comment, the outputs, the JSON outputs and the result."""
    captured = mock_github_offline(mocker, changed_files, changed_lines)
    set_output = mocker.spy(jacoco_main, "set_action_output")
    set_output_text = mocker.spy(jacoco_main, "set_action_output_text")

    env = make_env_base(
        INPUT_PATHS=_GLOB,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
        INPUT_REPORT_THRESHOLDS_DEFAULT="0.0*0.0*60.0",
        INPUT_FAIL_ON_THRESHOLD="per-changed-file",
    )
    env.update(overrides)
    result = capture_run(env)

    assert len(captured) == 1, f"Expected exactly one comment posted, got {len(captured)}.\nstdout:\n{result.stdout}"
    outputs = {call.args[0]: call.args[1] for call in set_output.call_args_list}
    json_outputs = {call.args[0]: call.args[1] for call in set_output_text.call_args_list}
    return captured[0], outputs, json_outputs, result


def test_comment_only_file_does_not_fail_the_per_file_check(mocker: MockerFixture) -> None:
    body, _, json_outputs, result = _run(mocker, _PR_FILES, _COMMENT_ONLY)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Commented.java" not in body
    assert "Tested.java" in body
    assert _COMMENTED not in json_outputs["reports-coverage"]
    assert _NOT_MEASURED_WARNING in result.stdout


def test_executable_changed_line_keeps_the_per_file_check(mocker: MockerFixture) -> None:
    # Control: line 10 of Commented.java holds an uncovered instruction, so the file is checked and fails at 60 %.
    changed_lines: dict[str, frozenset[int] | None] = {_COMMENTED: frozenset({10}), _TESTED: frozenset({5})}

    body, _, json_outputs, result = _run(mocker, _PR_FILES, changed_lines)

    assert result.exit_code == 1, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Commented.java" in body
    (report,) = json.loads(json_outputs["reports-coverage"]).values()
    assert report["changed_files_passed"] == {_COMMENTED: False, _TESTED: True}
    assert "Changed-files coverage skipped" not in result.stdout


def test_changed_files_delta_leaves_the_not_measured_file_out_of_both_sides(mocker: MockerFixture) -> None:
    # Run: Tested.java only, 75 %. Baseline: Tested.java only, 25 %. Δ = 50. Keeping Commented.java on both sides
    # would give 37.5 % against 37.5 %, a Δ of 0.
    _, outputs, _, result = _run(mocker, _PR_FILES, _COMMENT_ONLY, INPUT_BASELINE_PATHS=_BASELINE_GLOB)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert outputs["coverage-changed-files"] == "75.0"
    assert outputs["coverage-changed-files-delta"] == "50.0"


def test_comment_only_pr_has_no_changed_lines_coverage_and_passes_the_gate(mocker: MockerFixture) -> None:
    _, outputs, _, result = _run(
        mocker,
        [_COMMENTED],
        {_COMMENTED: frozenset({2, 3})},
        INPUT_CHANGED_LINES_THRESHOLD="80",
        INPUT_FAIL_ON_THRESHOLD="changed-lines",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert outputs["coverage-changed-lines"] == ""


def test_pr_where_every_changed_file_is_comment_only_passes_the_changed_files_average(mocker: MockerFixture) -> None:
    _, outputs, _, result = _run(
        mocker,
        [_COMMENTED],
        {_COMMENTED: frozenset({2, 3})},
        INPUT_GLOBAL_THRESHOLDS="0.0*80.0",
        INPUT_FAIL_ON_THRESHOLD="changed-files-average",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert outputs["coverage-changed-files"] == "0.0"
    assert outputs["coverage-changed-files-passed"] == "True"


# Gap tests: comment levels, mixed skip-unchanged runs, no-decrease, groups, partial baseline, deletion-only PRs.
_OTHER_GLOB = str(FIXTURES_DIR / "not_measured_other" / "**" / "jacoco.xml")
_PARTIAL_BASELINE_GLOB = str(FIXTURES_DIR / "not_measured_baseline_partial" / "**" / "jacoco.xml")
_TWO_REPORTS = f"{_GLOB}\n{_OTHER_GLOB}"
_NOT_MEASURED_PREFIX = "Changed-files coverage skipped"
_COMMENT_ONLY_ONLY: dict[str, frozenset[int] | None] = {_COMMENTED: frozenset({2, 3})}
_GROUP_80 = f"- name: g1\n  paths:\n    - {_GLOB}\n  thresholds: '0*80*0'\n"
_GROUP_70 = f"- name: g1\n  paths:\n    - {_GLOB}\n  thresholds: '0*70*0'\n"


def _line_with(body: str, name: str) -> str:
    """Return the comment line that names the file."""
    return next(line for line in body.splitlines() if name in line)


@pytest.mark.parametrize("comment_level", ["full", "changed", "failed-or-changed", "failed"])
def test_comment_only_pr_shows_no_row_for_the_file_at_any_comment_level(
    mocker: MockerFixture, comment_level: str
) -> None:
    body, _, _, result = _run(mocker, [_COMMENTED], _COMMENT_ONLY_ONLY, INPUT_COMMENT_LEVEL=comment_level)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Commented.java" not in body
    assert "Not Measured Report" not in body


@pytest.mark.parametrize("comment_level", ["full", "changed", "failed-or-changed", "failed"])
def test_comment_only_report_row_stays_when_it_fails_a_fixed_threshold(
    mocker: MockerFixture, comment_level: str
) -> None:
    body, _, _, result = _run(
        mocker,
        [_COMMENTED],
        _COMMENT_ONLY_ONLY,
        INPUT_COMMENT_LEVEL=comment_level,
        INPUT_REPORT_THRESHOLDS_DEFAULT="50.0*0.0*60.0",
        INPUT_FAIL_ON_THRESHOLD="overall",
    )

    assert result.exit_code == 1, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "`Not Measured Report`" in body
    assert "Commented.java" not in body


def test_skip_unchanged_without_evaluate_unchanged_leaves_the_other_report_out_and_warns_once(
    mocker: MockerFixture,
) -> None:
    body, outputs, _, result = _run(
        mocker,
        _PR_FILES,
        _COMMENT_ONLY,
        INPUT_PATHS=_TWO_REPORTS,
        INPUT_SKIP_UNCHANGED="true",
        INPUT_EVALUATE_UNCHANGED="false",
        INPUT_REPORT_THRESHOLDS_DEFAULT="30.0*0.0*60.0",
        INPUT_FAIL_ON_THRESHOLD="overall,per-changed-file",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Other Report" not in body
    assert outputs["coverage-changed-files"] == "75.0"
    assert result.stdout.count(_NOT_MEASURED_PREFIX) == 1


def test_fail_unchanged_checks_the_other_report_and_keeps_the_not_measured_file_out(mocker: MockerFixture) -> None:
    _, outputs, _, result = _run(
        mocker,
        _PR_FILES,
        _COMMENT_ONLY,
        INPUT_PATHS=_TWO_REPORTS,
        INPUT_SKIP_UNCHANGED="true",
        INPUT_EVALUATE_UNCHANGED="true",
        INPUT_REPORT_THRESHOLDS_DEFAULT="30.0*0.0*60.0",
        INPUT_FAIL_ON_THRESHOLD="per-changed-file,fail-unchanged",
    )

    assert result.exit_code == 1, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "::error::Report 'Other Report' overall coverage 10.0 is below the threshold 30.0." in result.stdout
    assert outputs["coverage-changed-files"] == "75.0"
    assert result.stdout.count(_NOT_MEASURED_PREFIX) == 1


def test_no_decrease_passes_for_a_comment_only_pr_against_the_baseline(mocker: MockerFixture) -> None:
    _, _, _, result = _run(
        mocker,
        [_COMMENTED],
        _COMMENT_ONLY_ONLY,
        INPUT_BASELINE_PATHS=_BASELINE_GLOB,
        INPUT_FAIL_ON_THRESHOLD="no-decrease",
        INPUT_MAX_DECREASE="0.0",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "dropped from" not in result.stdout


def test_group_with_only_a_comment_only_file_passes_its_changed_files_average(mocker: MockerFixture) -> None:
    _, _, json_outputs, result = _run(
        mocker,
        [_COMMENTED],
        _COMMENT_ONLY_ONLY,
        INPUT_REPORT_GROUPS=_GROUP_80,
        INPUT_FAIL_ON_THRESHOLD="changed-files-average",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    group = json.loads(json_outputs["groups-coverage"])["g1"]
    assert group["had_changed_files_before_filtering"] is True
    assert _COMMENTED not in json_outputs["groups-coverage"]


def test_passing_group_with_a_comment_only_report_and_a_measured_report_keeps_its_row(mocker: MockerFixture) -> None:
    # The Not Measured Report's only change is comment lines; line 5 of Other.java is executable and covered.
    other = "com/example/other/Other.java"
    group_of_both = f"- name: g1\n  paths:\n    - {_GLOB}\n    - {_OTHER_GLOB}\n  thresholds: '0*0*0'\n"

    body, _, json_outputs, result = _run(
        mocker,
        [_COMMENTED, other],
        {_COMMENTED: frozenset({2, 3}), other: frozenset({5})},
        INPUT_PATHS=_TWO_REPORTS,
        INPUT_REPORT_GROUPS=group_of_both,
        INPUT_REPORT_THRESHOLDS_DEFAULT="0.0*0.0*0.0",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "| `g1` |" in body
    assert "Other.java" in body
    group = json.loads(json_outputs["groups-coverage"])["g1"]
    assert group["had_changed_files_before_filtering"] is False
    assert list(group["changed_files_coverage_reached"]) == [other]


def test_group_average_and_json_leave_the_not_measured_file_out(mocker: MockerFixture) -> None:
    # With the file in the average the group would be 37.5 %, below 70; without it the group is 75 % and passes.
    _, _, json_outputs, result = _run(
        mocker,
        _PR_FILES,
        _COMMENT_ONLY,
        INPUT_REPORT_GROUPS=_GROUP_70,
        INPUT_FAIL_ON_THRESHOLD="changed-files-average",
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    group = json.loads(json_outputs["groups-coverage"])["g1"]
    assert group["changed_files_coverage_reached"] == {_TESTED: 75.0}
    assert group["avg_changed_files_coverage_reached"] == 75.0
    assert _COMMENTED not in json_outputs["groups-coverage"]


def test_partial_baseline_gives_the_delta_of_the_shared_file_only(mocker: MockerFixture) -> None:
    body, outputs, _, result = _run(mocker, _PR_FILES, _COMMENT_ONLY, INPUT_BASELINE_PATHS=_PARTIAL_BASELINE_GLOB)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert outputs["coverage-changed-files-delta"] == "50.0"
    assert "Commented.java" not in body
    assert "+50.0%" in _line_with(body, "Tested.java")


def test_full_table_with_baseline_shows_the_shared_file_delta_and_no_row_for_the_not_measured_file(
    mocker: MockerFixture,
) -> None:
    body, _, _, result = _run(mocker, _PR_FILES, _COMMENT_ONLY, INPUT_BASELINE_PATHS=_BASELINE_GLOB)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Commented.java" not in body
    assert "+50.0%" in _line_with(body, "Tested.java")


def test_deletion_only_pr_exits_zero_and_the_warning_names_the_file(mocker: MockerFixture) -> None:
    body, _, _, result = _run(mocker, [_COMMENTED], {_COMMENTED: frozenset()})

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "Commented.java" not in body
    assert _NOT_MEASURED_WARNING in result.stdout


def test_mixed_pr_changed_lines_hold_only_the_executable_file(mocker: MockerFixture) -> None:
    _, outputs, json_outputs, result = _run(mocker, _PR_FILES, _COMMENT_ONLY)

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert outputs["coverage-changed-lines"] == "100.0"
    (report,) = json.loads(json_outputs["reports-coverage"]).values()
    assert report["changed_lines"]["files_coverage_reached"] == {_TESTED: 100.0}
