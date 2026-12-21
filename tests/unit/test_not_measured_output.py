import json

import pytest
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

METRICS = ["instruction", "branch", "line", "complexity", "method", "class"]
NOT_MEASURED_PREFIX = "Changed-files coverage skipped "


def _file(name: str, counter: Counter, lines=None, changed_lines=None) -> FileCoverage:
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


def _line(covered_instructions: int = 0, missed_instructions: int = 0) -> LineCoverage:
    return LineCoverage(
        missed_instructions=missed_instructions,
        covered_instructions=covered_instructions,
        missed_branches=0,
        covered_branches=0,
    )


def _commented(name: str) -> FileCoverage:
    # 0 % whole-file coverage; lines 2 and 3 are changed comments (no <line> entry), line 10 is executable.
    return _file(name, Counter(missed=10, covered=0), {10: _line(missed_instructions=1)}, frozenset({2, 3}))


def _report(name: str, files: dict[str, FileCoverage]) -> ReportFileCoverage:
    counter = Counter(missed=2, covered=10)
    overall = Coverage(counter, counter, counter, counter, counter, counter)
    return ReportFileCoverage("path/" + name, name, overall, files)


def _evaluate(
    mocker: MockerFixture, reports: list[ReportFileCoverage], metric: str = "instruction"
) -> CoverageEvaluator:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value=metric)
    evaluator = CoverageEvaluator(reports, 0.0, 0.0)
    evaluator.evaluate()
    return evaluator


def _not_measured_calls(warning) -> list[str]:
    return [call.args[0] for call in warning.call_args_list if call.args[0].startswith(NOT_MEASURED_PREFIX)]


def test_not_measured_file_warns_with_its_name(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, [_report("R1", {"A.java": _commented("A.java")})])

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-files coverage skipped 1 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java."
    )


def test_not_measured_names_are_sorted_and_the_first_five_are_shown(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    names = ["F.java", "A.java", "G.java", "B.java", "E.java", "C.java", "D.java"]
    evaluator = _evaluate(mocker, [_report("R1", {name: _commented(name) for name in names})])

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-files coverage skipped 7 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java, B.java, C.java, D.java, E.java and 2 more."
    )


def test_one_warning_per_run_counts_a_key_in_two_reports_once(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(
        mocker,
        [
            _report("R1", {"A.java": _commented("A.java")}),
            _report("R2", {"A.java": _commented("A.java"), "B.java": _commented("B.java")}),
        ],
    )

    jacoco_report._apply_results(evaluator, None, True)

    assert _not_measured_calls(warning) == [
        "Changed-files coverage skipped 2 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java, B.java."
    ]


@pytest.mark.parametrize("metric", METRICS)
def test_not_measured_warning_is_printed_for_every_metric(
    jacoco_report: JaCoCoReport, mocker: MockerFixture, metric: str
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, [_report("R1", {"A.java": _commented("A.java")})], metric=metric)

    jacoco_report._apply_results(evaluator, None, True)

    assert len(_not_measured_calls(warning)) == 1


@pytest.mark.parametrize(
    "file_coverage",
    [
        pytest.param(
            _file("A.java", Counter(0, 10), {2: _line(covered_instructions=1)}, frozenset({2})), id="executable"
        ),
        pytest.param(_file("A.java", Counter(missed=10, covered=0), None, frozenset({2})), id="no-line-data"),
        pytest.param(_file("A.java", Counter(missed=10, covered=0), {2: _line()}, None), id="unknown-changed-lines"),
    ],
)
def test_no_not_measured_warning_for_files_that_are_not_known_to_be_comment_only(
    jacoco_report: JaCoCoReport, mocker: MockerFixture, file_coverage: FileCoverage
) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    evaluator = _evaluate(mocker, [_report("R1", {"A.java": file_coverage})])

    jacoco_report._apply_results(evaluator, None, True)

    assert _not_measured_calls(warning) == []


def test_known_empty_changed_line_set_is_named_in_the_warning(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    # A deletion-only diff changes no executable line, so the file is not measured and the warning names it.
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    deleted_only = _file("A.java", Counter(missed=10, covered=0), {2: _line()}, frozenset())
    evaluator = _evaluate(mocker, [_report("R1", {"A.java": deleted_only})])

    jacoco_report._apply_results(evaluator, None, True)

    assert _not_measured_calls(warning) == [
        "Changed-files coverage skipped 1 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java."
    ]


def test_delta_with_the_baseline_leaving_out_the_not_measured_file_equals_the_delta_without_it(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    mocker.patch.object(orchestrator_module, "print_action_warning")
    good = _file("Good.java", Counter(missed=0, covered=10), {2: _line(covered_instructions=1)}, frozenset({2}))
    run = _evaluate(mocker, [_report("R1", {"Good.java": good, "A.java": _commented("A.java")})])
    baseline_reports = [
        _report(
            "R1",
            {
                "Good.java": _file("Good.java", Counter(missed=5, covered=5)),
                "A.java": _file("A.java", Counter(missed=7, covered=3)),
            },
        )
    ]
    baseline = JaCoCoReport._new_baseline_evaluator(
        baseline_reports, [], (0.0, 0.0, 0.0), not_measured=run.not_measured_files()
    )
    jacoco_report._apply_results(run, baseline, True)

    run_only = _evaluate(mocker, [_report("R1", {"Good.java": good})])
    baseline_only = JaCoCoReport._new_baseline_evaluator(
        [_report("R1", {"Good.java": _file("Good.java", Counter(missed=5, covered=5))})], [], (0.0, 0.0, 0.0)
    )
    without_file = JaCoCoReport()
    without_file._apply_results(run_only, baseline_only, True)

    assert jacoco_report.total_coverage_delta == without_file.total_coverage_delta
    assert json.loads(jacoco_report.evaluated_coverage_reports)["path/R1"]["delta"] == (
        json.loads(without_file.evaluated_coverage_reports)["path/R1"]["delta"]
    )


def test_main_path_passes_the_not_measured_keys_to_the_baseline(mocker: MockerFixture) -> None:
    mocker.patch.object(ActionInputs, "get_baseline_paths", return_value=[])
    mocker.patch.object(ActionInputs, "get_metric", return_value="instruction")
    spy = mocker.patch.object(JaCoCoReport, "_new_baseline_evaluator", wraps=JaCoCoReport._new_baseline_evaluator)
    mocker.patch.object(orchestrator_module, "print_action_warning")
    report = _report("R1", {"A.java": _commented("A.java")})

    JaCoCoReport()._evaluate_coverage(
        parser=mocker.Mock(),
        report_groups=[],
        report_files_coverage=[report],
        filtered_unchanged_reports=[],
        evaluate_unchanged=False,
        fail_unchanged_enabled=False,
    )

    assert spy.call_args.kwargs["not_measured"] == {"A.java"}


def test_all_filtered_path_passes_the_not_measured_keys_to_the_baseline(mocker: MockerFixture) -> None:
    # Skip-unchanged filtered reports carry no changed files in a real run; this checks the wiring of the caller.
    mocker.patch.object(ActionInputs, "get_baseline_paths", return_value=[])
    mocker.patch.object(ActionInputs, "get_metric", return_value="instruction")
    spy = mocker.patch.object(JaCoCoReport, "_new_baseline_evaluator", wraps=JaCoCoReport._new_baseline_evaluator)
    mocker.patch.object(JaCoCoReport, "_finish_all_filtered_output")
    mocker.patch.object(orchestrator_module, "print_action_warning")
    report = _report("R1", {"A.java": _commented("A.java")})

    JaCoCoReport()._handle_all_reports_filtered(
        gh=mocker.Mock(),
        pr_number=1,
        parser=mocker.Mock(),
        report_groups=[],
        filtered_unchanged_reports=[report],
        evaluate_unchanged=True,
        fail_unchanged_enabled=False,
    )

    assert spy.call_args.kwargs["not_measured"] == {"A.java"}


def test_five_not_measured_names_are_all_listed_without_and(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    names = ["A.java", "B.java", "C.java", "D.java", "E.java"]
    evaluator = _evaluate(mocker, [_report("R1", {name: _commented(name) for name in names})])

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-files coverage skipped 5 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java, B.java, C.java, D.java, E.java."
    )


def test_six_not_measured_names_list_five_and_one_more(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    names = ["A.java", "B.java", "C.java", "D.java", "E.java", "F.java"]
    evaluator = _evaluate(mocker, [_report("R1", {name: _commented(name) for name in names})])

    jacoco_report._apply_results(evaluator, None, True)

    warning.assert_called_once_with(
        "Changed-files coverage skipped 6 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java, B.java, C.java, D.java, E.java and 1 more."
    )


def test_zero_branch_weight_comment_only_file_is_still_named_for_the_branch_metric(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    # The file has no branch at all, so the branch metric drops it from the changed-files checks anyway. The verdict
    # does not depend on the metric, so the warning still names it.
    warning = mocker.patch.object(orchestrator_module, "print_action_warning")
    whole_file = Counter(missed=10, covered=0)
    no_branches = FileCoverage(
        file_name="A.java",
        file_path="com/example",
        instruction=whole_file,
        branch=Counter(missed=0, covered=0),
        line=whole_file,
        complexity=whole_file,
        method=whole_file,
        clazz=whole_file,
        lines={10: _line(missed_instructions=1)},
        changed_lines=frozenset({2, 3}),
    )
    evaluator = _evaluate(mocker, [_report("R1", {"A.java": no_branches})], metric="branch")

    jacoco_report._apply_results(evaluator, None, True)

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_files_coverage_reached == {}
    assert _not_measured_calls(warning) == [
        "Changed-files coverage skipped 1 changed file(s) (the diff has no executable lines, so they are left out of "
        "the average and the per-file check): A.java."
    ]
