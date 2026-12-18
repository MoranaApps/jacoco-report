import pytest
from pytest_mock import MockerFixture

from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.generator.pr_comment_generator import PRCommentGenerator
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage, ReportThresholds

# A name, and the code span it renders as: the fence is one backtick longer than the name's longest backtick run.
_NAME_SPANS = [
    pytest.param("plain-name", "`plain-name`", id="no-backtick"),
    pytest.param("a`[x](https://e)", "``a`[x](https://e)``", id="single-backtick"),
    pytest.param("a``b @someone", "```a``b @someone```", id="double-backtick"),
    pytest.param("`a", "`` `a ``", id="starts-with-backtick"),
    pytest.param("a`", "`` a` ``", id="ends-with-backtick"),
]


@pytest.fixture
def generator(mocker: MockerFixture) -> PRCommentGenerator:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_baseline_paths", return_value=[])
    evaluator = CoverageEvaluator(
        report_files_coverage=[], global_min_coverage_overall=80.0, global_min_coverage_changed_files=80.0
    )
    return PRCommentGenerator(mocker.Mock(), evaluator, None, 1)


def _row(name: str) -> EvaluatedReportCoverage:
    ev = EvaluatedReportCoverage(name)
    ev.overall_coverage_reached = 85.0
    ev.avg_changed_files_coverage_reached = 80.0
    ev.thresholds = ReportThresholds(overall=75.0, changed_files=70.0)
    ev.overall_passed = True
    ev.avg_changed_files_passed = True
    return ev


@pytest.mark.parametrize("name, span", _NAME_SPANS)
def test_groups_table_renders_the_group_name_as_a_code_span(generator, name, span):
    table = generator.get_groups_table("✅", "❌", {name: _row(name)})

    assert table.split("\n")[2].startswith(f"| {span} | 85.0% / 80.0% |")


@pytest.mark.parametrize("name, span", _NAME_SPANS)
def test_reports_table_renders_the_report_name_as_a_code_span(generator, name, span):
    table = generator.get_reports_table("✅", "❌", {"report-key": _row(name)})

    assert table.split("\n")[2].startswith(f"| {span} | 85.0% / 80.0% |")


@pytest.mark.parametrize("name, span", _NAME_SPANS)
def test_ungrouped_warning_renders_each_path_as_a_code_span(generator, name, span):
    generator.ungrouped_reports = [name, "other/jacoco.xml"]

    warning = generator._get_ungrouped_reports_warning()

    assert f"\n- {span}\n- `other/jacoco.xml`\n" in warning


_PIPE_NAME = "a | [x](https://e) | b"
_PIPE_CELL = r"| `a \| [x](https://e) \| b` | 85.0% / 80.0% |"


def test_groups_table_escapes_a_pipe_in_the_group_name_so_it_stays_one_cell(generator):
    table = generator.get_groups_table("✅", "❌", {_PIPE_NAME: _row(_PIPE_NAME)})

    assert table.split("\n")[2].startswith(_PIPE_CELL)


def test_reports_table_escapes_a_pipe_in_the_report_name_so_it_stays_one_cell(generator):
    table = generator.get_reports_table("✅", "❌", {"report-key": _row(_PIPE_NAME)})

    assert table.split("\n")[2].startswith(_PIPE_CELL)


def test_groups_table_escapes_a_pipe_after_a_backslash_in_the_group_name(generator):
    # GitHub reads every `\|` in a table row as an escaped pipe, whatever precedes the backslash, and renders it as `|`,
    # so `\\|` keeps the cell whole and shows the name's own `\|`.
    name = r"a \| [x](https://e) \| b"

    table = generator.get_groups_table("✅", "❌", {name: _row(name)})

    assert table.split("\n")[2].startswith(r"| `a \\| [x](https://e) \\| b` | 85.0% / 80.0% |")


def test_ungrouped_warning_keeps_a_pipe_in_a_path_as_is_outside_a_table(generator):
    generator.ungrouped_reports = [_PIPE_NAME]

    assert f"\n- `{_PIPE_NAME}`\n" in generator._get_ungrouped_reports_warning()


def test_a_line_break_in_a_name_is_replaced_before_the_name_is_fenced(generator):
    table = generator.get_groups_table("✅", "❌", {"a\n`b": _row("a\n`b")})

    assert table.split("\n")[2].startswith("| ``a `b`` |")
