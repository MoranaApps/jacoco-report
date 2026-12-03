import pytest
from pytest_mock import MockerFixture

from jacoco_report.action_inputs import ActionInputs
from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.generator.pr_comment_generator import PRCommentGenerator, SummaryRow
from jacoco_report.jacoco_report import JaCoCoReport
from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.model.report_group import ReportGroup
from jacoco_report.utils.enums import CommentLevelEnum, FailOnThresholdEnum, MetricTypeEnum
from jacoco_report.utils.github import GitHub

_LINES_A = {
    5: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
    7: LineCoverage(missed_instructions=2, covered_instructions=0, missed_branches=0, covered_branches=0),
}


def _file(name: str, lines=None, changed_lines=None) -> FileCoverage:
    counter = Counter(missed=2, covered=10)
    return FileCoverage(
        file_name=name,
        file_path="com/example",
        instruction=counter,
        branch=counter,
        line=counter,
        complexity=counter,
        method=counter,
        clazz=counter,
        lines=lines,
        changed_lines=changed_lines,
    )


def _report(name: str, group: str, files: dict[str, FileCoverage]) -> ReportFileCoverage:
    counter = Counter(missed=2, covered=10)
    overall = Coverage(counter, counter, counter, counter, counter, counter)
    return ReportFileCoverage(f"{name}.xml", name, overall, files, group)


def _generator(mocker: MockerFixture, reports, metric: str, thresholds=(0.0, 0.0, 0.0), groups=None):
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value=metric)
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_title", return_value="Title")
    evaluator = CoverageEvaluator(
        report_files_coverage=reports,
        global_min_coverage_overall=0.0,
        global_min_coverage_changed_files=0.0,
        report_groups=groups,
        report_thresholds_default=thresholds,
    )
    evaluator.evaluate()
    return PRCommentGenerator(mocker.Mock(spec=GitHub), evaluator, None, 1)


def _one_report_files() -> dict[str, FileCoverage]:
    return {
        # changed lines 5 and 7: 3 covered and 2 missed instructions, 60%
        "com/example/A.java": _file("A.java", _LINES_A, frozenset({5, 7})),
        # changed lines unknown: excluded, shown as a dash
        "com/example/B.java": _file("B.java", _LINES_A, None),
    }


def _table_rows(table: str) -> list[list[str]]:
    """Return the cells of every row of the markdown table, header and separator included."""
    return [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in table.splitlines()]


def _row_starting(table: str, first_cell: str) -> list[str]:
    return next(row for row in _table_rows(table) if row[0] == first_cell)


def test_basic_table_has_a_changed_lines_row_at_minimal_level(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    _, parts = gen._get_comment_content(CommentLevelEnum.MINIMAL)

    assert "| **Changed Lines** | 60.0% | — | — |" in parts.head


def test_basic_table_with_delta_has_a_changed_lines_row(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    table = gen.get_basic_table_with_baseline(
        "✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0), 1, 1
    )

    assert "| **Changed Lines** | 60.0% | — | — | — |" in table


def test_basic_row_shows_a_dash_when_nothing_is_measurable(mocker: MockerFixture):
    files = {"B.java": _file("B.java", None, frozenset({5}))}
    gen = _generator(mocker, [_report("R1", "Unknown", files)], "instruction")

    _, parts = gen._get_comment_content(CommentLevelEnum.MINIMAL)

    assert "| **Changed Lines** | — | — | — |" in parts.head


def test_basic_row_is_hidden_for_a_metric_without_line_mapping(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], MetricTypeEnum.COMPLEXITY)

    _, parts = gen._get_comment_content(CommentLevelEnum.FULL)

    assert "Changed Lines" not in parts.head


def test_groups_table_has_a_changed_lines_column(mocker: MockerFixture):
    report = _report("R1", "g1", _one_report_files())
    gen = _generator(mocker, [report], "instruction", groups=[ReportGroup(name="g1", paths=["**"])])

    table = gen.get_groups_table("✅", "❌")

    header = _table_rows(table)[0]
    assert header == ["Group", "Coverage (O/Ch)", "Changed lines", "Threshold (O/Ch)", "Status (O/Ch)"]
    assert _row_starting(table, "`g1`")[2] == "60.0%"


def test_groups_table_with_baseline_has_a_changed_lines_column(mocker: MockerFixture):
    report = _report("R1", "g1", _one_report_files())
    gen = _generator(mocker, [report], "instruction", groups=[ReportGroup(name="g1", paths=["**"])])
    mocker.patch.object(PRCommentGenerator, "_has_baseline_data", return_value=True)
    mocker.patch.object(PRCommentGenerator, "calculate_baseline_group_diffs", return_value=(0.0, 0.0))

    table = gen.get_groups_table("✅", "❌")

    assert _table_rows(table)[0] == [
        "Group",
        "Coverage (O/Ch)",
        "Changed lines",
        "Threshold (O/Ch)",
        "Δ Coverage (O/Ch)",
        "Status (O/Ch)",
    ]
    assert _row_starting(table, "`g1`")[2] == "60.0%"


def test_reports_table_has_a_changed_lines_column(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    table = gen.get_reports_table("✅", "❌")

    assert _table_rows(table)[0] == ["Report", "Coverage (O/Ch)", "Changed lines", "Threshold (O/Ch)", "Status (O/Ch)"]
    assert _row_starting(table, "`R1`")[2] == "60.0%"


def test_group_without_measurable_changed_lines_shows_a_dash(mocker: MockerFixture):
    files = {"B.java": _file("B.java", None, frozenset({5}))}
    gen = _generator(mocker, [_report("R1", "g1", files)], "instruction", groups=[ReportGroup(name="g1", paths=["**"])])

    table = gen.get_groups_table("✅", "❌")

    assert _row_starting(table, "`g1`")[2] == "—"


def test_changed_files_table_has_a_changed_lines_column_per_file(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    table = gen.generate_changed_files_table_without_baseline("✅", "❌")

    assert _table_rows(table)[0] == ["File Path", "Coverage", "Changed lines", "Threshold", "Status"]
    file_a = next(row for row in _table_rows(table) if row[0].startswith("[A.java]"))
    file_b = next(row for row in _table_rows(table) if row[0].startswith("[B.java]"))
    assert file_a[2] == "60.0%"
    assert file_b[2] == "—"


def test_changed_files_table_with_baseline_has_a_changed_lines_column(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    mocker.patch.object(PRCommentGenerator, "_has_baseline_data", return_value=True)

    table = gen.generate_changed_files_table_with_baseline("✅", "❌")

    assert _table_rows(table)[0] == ["File Path", "Coverage", "Changed lines", "Threshold", "Δ Coverage", "Status"]
    file_a = next(row for row in _table_rows(table) if row[0].startswith("[A.java]"))
    assert file_a[2] == "60.0%"


def test_failed_level_keeps_the_changed_lines_cell_of_failing_files(mocker: MockerFixture):
    gen = _generator(
        mocker, [_report("R1", "Unknown", _one_report_files())], "instruction", thresholds=(0.0, 0.0, 99.0)
    )
    reports = gen.evaluator.evaluated_reports_coverage

    table = gen._get_changed_files_table("✅", "❌", reports, CommentLevelEnum.FAILED)

    file_a = next(row for row in _table_rows(table) if row[0].startswith("[A.java]"))
    assert file_a[2] == "60.0%"


def test_unsupported_metric_keeps_the_existing_table_headers(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], MetricTypeEnum.METHOD)

    assert _table_rows(gen.get_reports_table("✅", "❌"))[0] == [
        "Report",
        "Coverage (O/Ch)",
        "Threshold (O/Ch)",
        "Status (O/Ch)",
    ]
    assert _table_rows(gen.generate_changed_files_table_without_baseline("✅", "❌"))[0] == [
        "File Path",
        "Coverage",
        "Threshold",
        "Status",
    ]
    assert "Changed" not in gen.get_basic_table_for_all("✅", "❌").replace("Changed Files", "")


def _set_changed_lines_threshold(mocker: MockerFixture, threshold: float) -> None:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_changed_lines_threshold", return_value=threshold)


@pytest.mark.parametrize(
    "threshold, status",
    [pytest.param(80.0, "❌", id="below-value-fails"), pytest.param(60.0, "✅", id="equal-to-value-passes")],
)
def test_basic_row_shows_threshold_and_status_when_threshold_is_set(mocker: MockerFixture, threshold, status):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    _set_changed_lines_threshold(mocker, threshold)

    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    assert _row_starting(table, "**Changed Lines**")[1:] == ["60.0%", f"{threshold}%", status]


def test_basic_row_with_delta_shows_threshold_and_status_around_a_dash_delta(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    _set_changed_lines_threshold(mocker, 80.0)

    table = gen.get_basic_table_with_baseline(
        "✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0), 1, 1
    )

    assert _row_starting(table, "**Changed Lines**")[1:] == ["60.0%", "80.0%", "—", "❌"]


def test_basic_row_shows_dashes_for_threshold_and_status_when_threshold_is_zero(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    _set_changed_lines_threshold(mocker, 0.0)

    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    assert _row_starting(table, "**Changed Lines**")[1:] == ["60.0%", "—", "—"]


def test_basic_row_shows_dashes_when_nothing_is_measurable_even_with_a_threshold(mocker: MockerFixture):
    files = {"B.java": _file("B.java", None, frozenset({5}))}
    gen = _generator(mocker, [_report("R1", "Unknown", files)], "instruction")
    _set_changed_lines_threshold(mocker, 80.0)

    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    assert _row_starting(table, "**Changed Lines**")[1:] == ["—", "—", "—"]


@pytest.mark.parametrize("threshold", [60.0, 80.0])
def test_row_status_agrees_with_the_gate_flag(mocker: MockerFixture, threshold: float):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    _set_changed_lines_threshold(mocker, threshold)
    mocker.patch(
        "jacoco_report.action_inputs.ActionInputs.get_fail_on_threshold",
        return_value=[FailOnThresholdEnum.CHANGED_LINES],
    )
    jacoco_report = JaCoCoReport()

    jacoco_report._apply_results(gen.evaluator, None, True)
    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    status = _row_starting(table, "**Changed Lines**")[3]
    assert (status == "✅") is jacoco_report.reached_threshold_changed_lines


def test_basic_row_at_zero_percent_shows_the_value_and_fails_the_threshold(mocker: MockerFixture):
    lines = {5: LineCoverage(missed_instructions=2, covered_instructions=0, missed_branches=0, covered_branches=0)}
    lines[7] = LineCoverage(missed_instructions=2, covered_instructions=0, missed_branches=0, covered_branches=0)
    files = {"A.java": _file("A.java", lines, frozenset({5, 7}))}
    gen = _generator(mocker, [_report("R1", "Unknown", files)], "instruction")
    _set_changed_lines_threshold(mocker, 80.0)

    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    assert _row_starting(table, "**Changed Lines**")[1:] == ["0.0%", "80.0%", "❌"]


def test_basic_row_is_hidden_for_unsupported_metric_even_with_a_threshold(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], MetricTypeEnum.COMPLEXITY)
    _set_changed_lines_threshold(mocker, 80.0)

    _, parts = gen._get_comment_content(CommentLevelEnum.FULL)

    assert "Changed Lines" not in parts.head


@pytest.mark.parametrize("comment_level", [CommentLevelEnum.MINIMAL, CommentLevelEnum.FAILED])
def test_basic_row_threshold_and_status_are_shown_at_each_comment_level(mocker: MockerFixture, comment_level):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    _set_changed_lines_threshold(mocker, 80.0)

    _, parts = gen._get_comment_content(comment_level)

    assert _row_starting(parts.head, "**Changed Lines**")[1:] == ["60.0%", "80.0%", "❌"]


def test_global_row_and_status_ignore_a_group_that_passes(mocker: MockerFixture):
    """Group g1 covers 9 of 10 changed instructions (90 %), the whole run 9 of 15 (60 %): the row shows 60 %."""
    g1_lines = {
        n: LineCoverage(missed_instructions=0, covered_instructions=1, missed_branches=0, covered_branches=0)
        for n in range(1, 10)
    }
    g1_lines[10] = LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0)
    g2_lines = {
        n: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0)
        for n in range(1, 6)
    }
    reports = [
        _report("R1", "g1", {"A.java": _file("A.java", g1_lines, frozenset(range(1, 11)))}),
        _report("R2", "g2", {"B.java": _file("B.java", g2_lines, frozenset(range(1, 6)))}),
    ]
    groups = [ReportGroup(name="g1", paths=["**"]), ReportGroup(name="g2", paths=["**"])]
    gen = _generator(mocker, reports, "instruction", groups=groups)
    _set_changed_lines_threshold(mocker, 80.0)

    table = gen.get_basic_table("✅", "❌", "instruction", SummaryRow(1, True, 0), SummaryRow(1, True, 0))

    assert _row_starting(table, "**Changed Lines**")[1:] == ["60.0%", "80.0%", "❌"]
    assert _row_starting(gen.get_groups_table("✅", "❌"), "`g1`")[2] == "90.0%"
