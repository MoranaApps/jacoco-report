import json

from pytest_mock import MockerFixture

from jacoco_report import jacoco_report as orchestrator_module
from jacoco_report.action_inputs import ActionInputs
from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.jacoco_report import JaCoCoReport
from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage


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


def _overall() -> Coverage:
    counter = Counter(missed=2, covered=10)
    return Coverage(counter, counter, counter, counter, counter, counter)


def _evaluate(mocker: MockerFixture, files: dict[str, FileCoverage], metric: str = "instruction") -> CoverageEvaluator:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value=metric)
    report = ReportFileCoverage("path/R1", "R1", _overall(), files)
    evaluator = CoverageEvaluator([report], 0.0, 0.0)
    evaluator.evaluate()
    return evaluator


# Lines 5 (covered 3) and 7 (missed 2) are the changed lines: instruction 2 missed, 3 covered.
_LINES = {
    5: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
    7: LineCoverage(missed_instructions=2, covered_instructions=0, missed_branches=0, covered_branches=0),
}


def test_apply_results_sets_the_changed_lines_coverage(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    evaluator = _evaluate(mocker, {"A.java": _file("A.java", _LINES, frozenset({5, 7}))})

    jacoco_report._apply_results(evaluator, None, True)

    assert jacoco_report.total_changed_lines_coverage == 60.0


def test_apply_results_sets_none_when_nothing_is_measurable(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    evaluator = _evaluate(mocker, {"A.java": _file("A.java", _LINES, frozenset({100}))})

    jacoco_report._apply_results(evaluator, None, True)

    assert jacoco_report.total_changed_lines_coverage is None


def test_apply_results_puts_changed_lines_in_the_report_json(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    evaluator = _evaluate(mocker, {"A.java": _file("A.java", _LINES, frozenset({5, 7}))})

    jacoco_report._apply_results(evaluator, None, True)

    report_json = json.loads(jacoco_report.evaluated_coverage_reports)
    assert report_json["path/R1"]["changed_lines"] == {
        "coverage_reached": 60.0,
        "coverage": {"missed": 2, "covered": 3},
        "files_coverage_reached": {"A.java": 60.0},
        "excluded_files": [],
    }


def test_excluded_files_warn_once_with_the_first_five_names(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    files = {name: _file(name, None, frozenset({5})) for name in ["F.java", "A.java", "G.java", "B.java", "E.java"]}
    files.update({name: _file(name, None, frozenset({5})) for name in ["C.java", "D.java"]})
    evaluator = _evaluate(mocker, files)

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-lines coverage skipped 7 changed file(s) (lines unknown or no line data): "
        "A.java, B.java, C.java, D.java, E.java and 2 more."
    )


def test_excluded_files_name_all_of_them_when_there_are_five_or_fewer(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, {"B.java": _file("B.java", None, frozenset({5}))})

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-lines coverage skipped 1 changed file(s) (lines unknown or no line data): B.java."
    )


def test_no_warning_without_excluded_files(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, {"A.java": _file("A.java", _LINES, frozenset({5}))})

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_not_called()


def test_metric_without_line_mapping_sets_none_and_no_warning(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, {"B.java": _file("B.java", None, frozenset({5}))}, metric="complexity")

    jacoco_report._apply_results(evaluator, None, True)

    assert jacoco_report.total_changed_lines_coverage is None
    warning.assert_not_called()


def _run_main_with_changed_lines(mocker: MockerFixture, value: float | None):
    from main import run

    mocker.patch("main.setup_logging")
    mocker.patch.object(ActionInputs, "validate_inputs")
    mock_jr = mocker.patch("main.JaCoCoReport").return_value
    mock_set_output = mocker.patch("main.set_action_output")
    mocker.patch("main.set_action_output_text")
    mocker.patch("sys.exit")
    mock_jr.total_changed_lines_coverage = value
    mock_jr.violations = []

    run()

    return mock_set_output


def test_main_sets_the_changed_lines_output(mocker: MockerFixture) -> None:
    mock_set_output = _run_main_with_changed_lines(mocker, 91.67)

    mock_set_output.assert_any_call("coverage-changed-lines", "91.67")


def test_main_sets_an_empty_changed_lines_output_when_nothing_is_measurable(mocker: MockerFixture) -> None:
    mock_set_output = _run_main_with_changed_lines(mocker, None)

    mock_set_output.assert_any_call("coverage-changed-lines", "")
