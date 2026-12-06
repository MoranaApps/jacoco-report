"""
Golden snapshot tests for the full PR comment pipeline.

Each test runs the complete action end-to-end with mocked GitHub API calls and
compares the generated PR comment body to a stored snapshot file.

To regenerate all snapshot files (e.g. after intentional output changes):
    WRITE_SNAPSHOTS=1 pytest tests/integration/test_golden_snapshots.py -v
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

import main as jacoco_main
from tests.integration.helpers import (
    BASELINE_PROJECT_GLOB,
    DATA_DIR,
    TESTS_DIR,
    TEST_PROJECT_GLOB,
    capture_run,
    make_env_base,
    mock_github_offline,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"

_NOTIFICATION_GLOB = str(DATA_DIR / "test_project" / "context" / "notification" / "**" / "jacoco.xml")
_USER_INFO_GLOB = str(DATA_DIR / "test_project" / "context" / "user-info" / "**" / "jacoco.xml")
_USER_INFO_BASELINE_GLOB = str(
    TESTS_DIR / "data_baseline" / "test_project" / "context" / "user-info" / "**" / "jacoco.xml"
)

# Changed files for scenario 1: only module_large reports have changed files
_CHANGED_FILES_NO_GROUPS = [
    "com/example/module_large/MidClass.java",
    "com/example/module_large/BigClass.java",
]

# Changed files for scenario 2: one file per group
_CHANGED_FILES_WITH_GROUPS = [
    "com/example/notification/api/ApiClass.java",
    "com/example/user-info/controller/ControllerClass.java",
]

# Changed files for scenario 3: only module_large; all other reports are filtered by skip-unchanged
_CHANGED_FILES_SKIP_UNCHANGED = [
    "com/example/module_large/MidClass.java",
]

_REPORT_GROUPS_YAML = f"""\
- name: notification
  paths:
    - {_NOTIFICATION_GLOB}
- name: user-info
  paths:
    - {_USER_INFO_GLOB}
"""

# Only user-info has a baseline; notification shows the Δ of a group without one.
_REPORT_GROUPS_WITH_BASELINE_YAML = f"""\
- name: notification
  paths:
    - {_NOTIFICATION_GLOB}
- name: user-info
  paths:
    - {_USER_INFO_GLOB}
  baseline-paths:
    - {_USER_INFO_BASELINE_GLOB}
"""


def _assert_or_write_snapshot(scenario: str, actual: str) -> None:
    """Assert actual matches the stored snapshot, or write it when WRITE_SNAPSHOTS=1."""
    fixture_path = FIXTURES_DIR / f"snapshot_{scenario}.md"
    if os.environ.get("WRITE_SNAPSHOTS") == "1":
        FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
        fixture_path.write_text(actual, encoding="utf-8")
        return
    assert fixture_path.exists(), (
        f"Snapshot '{fixture_path.name}' not found. "
        "Run with WRITE_SNAPSHOTS=1 to generate: "
        "WRITE_SNAPSHOTS=1 pytest tests/integration/test_golden_snapshots.py"
    )
    expected = fixture_path.read_text(encoding="utf-8")
    assert actual == expected, (
        f"PR comment output changed for scenario '{scenario}'. "
        "If this change is intentional, regenerate with: "
        "WRITE_SNAPSHOTS=1 pytest tests/integration/test_golden_snapshots.py"
    )


def test_assert_or_write_snapshot_writes_fixture_when_guard_enabled(monkeypatch, tmp_path: Path) -> None:
    """WRITE_SNAPSHOTS=1 writes the snapshot instead of asserting against existing fixtures."""
    monkeypatch.setenv("WRITE_SNAPSHOTS", "1")
    monkeypatch.setattr("tests.integration.test_golden_snapshots.FIXTURES_DIR", tmp_path)

    _assert_or_write_snapshot("guard_case", "snapshot body")

    written = tmp_path / "snapshot_guard_case.md"
    assert written.exists()
    assert written.read_text(encoding="utf-8") == "snapshot body"


def test_assert_or_write_snapshot_missing_fixture_has_regen_hint(monkeypatch, tmp_path: Path) -> None:
    """Without WRITE_SNAPSHOTS, missing fixture should fail with regeneration guidance."""
    monkeypatch.delenv("WRITE_SNAPSHOTS", raising=False)
    monkeypatch.setattr("tests.integration.test_golden_snapshots.FIXTURES_DIR", tmp_path)

    with pytest.raises(AssertionError, match="WRITE_SNAPSHOTS=1"):
        _assert_or_write_snapshot("missing_case", "snapshot body")


def test_snapshot_no_groups(mocker: MockerFixture) -> None:
    """Full comment: all reports loaded from TEST_PROJECT_GLOB, no groups configured.

    Two files from module_large appear as changed; all other reports have no changed files.
    """
    captured = mock_github_offline(mocker, _CHANGED_FILES_NO_GROUPS)

    env = make_env_base(
        INPUT_PATHS=TEST_PROJECT_GLOB,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    _assert_or_write_snapshot("no_groups", captured[0])


def test_snapshot_with_groups(mocker: MockerFixture) -> None:
    """Full comment: two report groups (notification, user-info), one changed file per group.

    The groups table appears between the global summary and the reports table.
    """
    captured = mock_github_offline(mocker, _CHANGED_FILES_WITH_GROUPS)

    env = make_env_base(
        INPUT_PATHS="",
        INPUT_REPORT_GROUPS=_REPORT_GROUPS_YAML,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    _assert_or_write_snapshot("with_groups", captured[0])


def test_snapshot_skip_unchanged(mocker: MockerFixture) -> None:
    """Full comment with skip-unchanged active.

    Only module_large has a changed file (MidClass.java).  All other eight reports
    are scan-stage filtered; evaluate-unchanged keeps their overall coverage in the
    global summary but hides them from the reports table rows.
    """
    captured = mock_github_offline(mocker, _CHANGED_FILES_SKIP_UNCHANGED)

    env = make_env_base(
        INPUT_PATHS=TEST_PROJECT_GLOB,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="true",
        INPUT_EVALUATE_UNCHANGED="true",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    _assert_or_write_snapshot("skip_unchanged", captured[0])


def test_snapshot_baseline_no_groups(mocker: MockerFixture) -> None:
    """Full comment with a baseline: every table gets the Δ column.

    The baseline holds five of the nine reports; the others show a Δ of 0.0%.
    """
    captured = mock_github_offline(mocker, _CHANGED_FILES_NO_GROUPS)

    env = make_env_base(
        INPUT_PATHS=TEST_PROJECT_GLOB,
        INPUT_BASELINE_PATHS=BASELINE_PROJECT_GLOB,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    _assert_or_write_snapshot("baseline_no_groups", captured[0])


def test_snapshot_baseline_with_groups(mocker: MockerFixture) -> None:
    """Full comment with a per-group baseline for user-info only, which adds the Δ column to the groups table."""
    captured = mock_github_offline(mocker, _CHANGED_FILES_WITH_GROUPS)

    env = make_env_base(
        INPUT_PATHS="",
        INPUT_REPORT_GROUPS=_REPORT_GROUPS_WITH_BASELINE_YAML,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    _assert_or_write_snapshot("baseline_with_groups", captured[0])


def test_ungrouped_reports_warning(mocker: MockerFixture) -> None:
    """Warning section appears when reports found by top-level scan don't match any group.

    Sets up two groups (notification, user-info) with specific paths, but the top-level
    INPUT_PATHS includes all jacoco.xml files. This means module_large and module small
    reports will be found but not matched to any group.

    With global-overall-scope=all, these ungrouped reports should:
    - Be included in global overall coverage
    - Generate a warning section in the PR comment listing them
    """
    captured = mock_github_offline(mocker, _CHANGED_FILES_WITH_GROUPS)

    # Specific group paths (only notification and user-info)
    _REPORT_GROUPS_WITH_SCOPE = f"""\
- name: notification
  paths:
    - {_NOTIFICATION_GLOB}
- name: user-info
  paths:
    - {_USER_INFO_GLOB}
"""

    env = make_env_base(
        INPUT_PATHS=TEST_PROJECT_GLOB,  # Includes all reports (module_large, module small, context/*)
        INPUT_REPORT_GROUPS=_REPORT_GROUPS_WITH_SCOPE,
        INPUT_COMMENT_LEVEL="full",
        INPUT_SKIP_UNCHANGED="false",
        INPUT_GLOBAL_OVERALL_SCOPE="all",
    )
    result = capture_run(env)

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, (
        f"Expected exactly one comment posted, got {len(captured)}.\n" f"stdout:\n{result.stdout}"
    )

    comment_body = captured[0]

    # Verify warning section appears
    assert (
        "Warning:" in comment_body or "warning" in comment_body.lower()
    ), "Expected warning section in PR comment body"
    assert "not assigned to any group" in comment_body, "Expected ungrouped reports hint in warning section"
    assert "global-overall-scope: groups-only" in comment_body, "Expected configuration hint in warning section"
    # Verify that at least one ungrouped report is listed
    assert (
        "module_large" in comment_body or "module small" in comment_body
    ), "Expected ungrouped report name in warning section"


# Changed lines scenario: Covered.java has known changed lines 10-15 (instruction 7 of 11, branch 1 of 4, line 3 of 4),
# Excluded.java has line data in the XML but no PR patch, so it is excluded from the changed-lines coverage.
_CHANGED_LINES_GLOB = str(DATA_DIR / "changed_lines" / "**" / "jacoco.xml")
_CHANGED_LINES_BASELINE_GLOB = str(TESTS_DIR / "data_baseline" / "changed_lines" / "**" / "jacoco.xml")
_CHANGED_LINES_FILES = ["com/example/changed/Covered.java", "com/example/changed/Excluded.java"]
_CHANGED_LINES_BY_FILE = {
    "com/example/changed/Covered.java": frozenset({10, 11, 12, 13, 14, 15}),
    "com/example/changed/Excluded.java": None,
}


def _run_changed_lines(mocker: MockerFixture, **overrides: str):
    """Run the action on the changed-lines scenario; return the comment, the outputs, the JSON outputs and the result."""
    captured = mock_github_offline(mocker, _CHANGED_LINES_FILES, _CHANGED_LINES_BY_FILE)
    set_output = mocker.spy(jacoco_main, "set_action_output")
    set_output_text = mocker.spy(jacoco_main, "set_action_output_text")

    result = capture_run(
        make_env_base(
            INPUT_PATHS=_CHANGED_LINES_GLOB,
            INPUT_COMMENT_LEVEL="full",
            INPUT_SKIP_UNCHANGED="false",
            **overrides,
        )
    )

    assert result.exit_code == 0, (
        f"Action exited with code {result.exit_code}.\n" f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    assert len(captured) == 1, f"Expected exactly one comment posted, got {len(captured)}.\nstdout:\n{result.stdout}"
    outputs = {call.args[0]: call.args[1] for call in set_output.call_args_list}
    json_outputs = {call.args[0]: call.args[1] for call in set_output_text.call_args_list}
    return captured[0], outputs, json_outputs, result


def test_snapshot_changed_lines(mocker: MockerFixture) -> None:
    """Full comment with changed-lines coverage: the Changed lines row, column and note, and the outputs."""
    body, outputs, json_outputs, result = _run_changed_lines(mocker)

    _assert_or_write_snapshot("changed_lines", body)
    assert outputs["coverage-changed-lines"] == "63.64"
    assert (
        "Changed-lines coverage skipped 1 changed file(s) (lines unknown or no line data): "
        "com/example/changed/Excluded.java."
    ) in result.stdout
    (report,) = json.loads(json_outputs["reports-coverage"]).values()
    assert report["changed_lines"] == {
        "coverage_reached": 63.64,
        "coverage": {"missed": 4, "covered": 7},
        "files_coverage_reached": {"com/example/changed/Covered.java": 63.64},
        "excluded_files": ["com/example/changed/Excluded.java"],
    }


def test_snapshot_changed_lines_baseline(mocker: MockerFixture) -> None:
    """With a baseline the changed lines have no Δ: the baseline reports never attach PR lines."""
    body, outputs, json_outputs, _ = _run_changed_lines(mocker, INPUT_BASELINE_PATHS=_CHANGED_LINES_BASELINE_GLOB)

    _assert_or_write_snapshot("changed_lines_baseline", body)
    assert outputs["coverage-changed-lines"] == "63.64"
    (report,) = json.loads(json_outputs["reports-coverage"]).values()
    assert set(report["changed_lines"]) == {"coverage_reached", "coverage", "files_coverage_reached", "excluded_files"}
    assert report["changed_lines"]["excluded_files"] == ["com/example/changed/Excluded.java"]


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        pytest.param("branch", "25.0", id="branch-1-of-4"),
        pytest.param("line", "75.0", id="line-3-of-4"),
        pytest.param("complexity", "", id="complexity-has-no-changed-lines"),
    ],
)
def test_changed_lines_output_per_metric(mocker: MockerFixture, metric: str, expected: str) -> None:
    _, outputs, _, _ = _run_changed_lines(mocker, INPUT_METRIC=metric)

    assert outputs["coverage-changed-lines"] == expected


def _run_changed_lines_gate(mocker: MockerFixture, threshold: str):
    """Run the changed-lines scenario with fail-on-threshold changed-lines; return the comment and the result."""
    captured = mock_github_offline(mocker, _CHANGED_LINES_FILES, _CHANGED_LINES_BY_FILE)

    result = capture_run(
        make_env_base(
            INPUT_PATHS=_CHANGED_LINES_GLOB,
            INPUT_COMMENT_LEVEL="full",
            INPUT_SKIP_UNCHANGED="false",
            INPUT_CHANGED_LINES_THRESHOLD=threshold,
            INPUT_FAIL_ON_THRESHOLD="changed-lines",
        )
    )

    assert len(captured) == 1, f"Expected exactly one comment posted, got {len(captured)}.\nstdout:\n{result.stdout}"
    return captured[0], result


def test_changed_lines_threshold_above_value_fails_the_run(mocker: MockerFixture) -> None:
    """The gate end to end: 63.64 % is below 63.65 %, so the run exits 1 and the comment shows the row as failed."""
    body, result = _run_changed_lines_gate(mocker, "63.65")

    assert result.exit_code == 1, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "::error::Global changed-lines coverage 63.64 is below the threshold 63.65." in result.stdout
    assert "| **Changed Lines** | 63.64% | 63.65% | ❌ |" in body


def test_changed_lines_threshold_at_value_passes_the_run(mocker: MockerFixture) -> None:
    """The twin at 63.64 %: the value reaches the threshold, so the run exits 0 and the row passes."""
    body, result = _run_changed_lines_gate(mocker, "63.64")

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "below the threshold" not in result.stdout
    assert "| **Changed Lines** | 63.64% | 63.64% | ✅ |" in body


def test_snapshot_changed_lines_summary(mocker: MockerFixture, tmp_path: Path) -> None:
    """The job summary lists the same uncovered ranges, linked to the head commit, as the comment."""
    mock_github_offline(mocker, _CHANGED_LINES_FILES, _CHANGED_LINES_BY_FILE)
    summary = tmp_path / "step_summary.md"

    result = capture_run(
        make_env_base(
            INPUT_PATHS=_CHANGED_LINES_GLOB,
            INPUT_COMMENT_LEVEL="full",
            INPUT_SKIP_UNCHANGED="false",
            INPUT_REPORT_TARGET="summary",
            GITHUB_STEP_SUMMARY=str(summary),
        )
    )

    assert result.exit_code == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    _assert_or_write_snapshot("changed_lines_summary", summary.read_text(encoding="utf-8"))


def test_snapshot_changed_lines_cut_comment(mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    """Over the comment limit the last changed-file row is cut whole; the row with its uncovered ranges stays."""
    monkeypatch.setattr("jacoco_report.generator.report_body.MAX_COMMENT_LENGTH", 1_600)

    body, _, _, _ = _run_changed_lines(mocker)

    _assert_or_write_snapshot("changed_lines_cut", body)
    assert "[L11](" in body and "[L13](" in body
    assert "[Excluded.java]" not in body
