import pytest
from pytest_mock import MockerFixture

from jacoco_report.evaluator.baseline_comparison import BaselineComparison
from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.model.report_group import ReportGroup

METRICS = ["instruction", "branch", "line", "complexity", "method", "class"]
COMMENTED = "com/example/Commented.java"
GOOD = "com/example/Good.java"
SHARED = "com/example/Shared.java"
OLD = "com/example/Old.java"
OTHER = "com/example/Other.java"

_METRIC_SIZES = {"instruction": 10, "branch": 4, "line": 5, "complexity": 3, "method": 2, "clazz": 1}


def _set_metric(mocker: MockerFixture, metric: str) -> None:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value=metric)


def _counters(covered: bool) -> dict[str, Counter]:
    """Whole-file counters for every metric: all covered, or nothing covered (0 %)."""
    return {
        name: Counter(missed=0 if covered else size, covered=size if covered else 0)
        for name, size in _METRIC_SIZES.items()
    }


def _line(missed_instructions=0, covered_instructions=0, missed_branches=0, covered_branches=0) -> LineCoverage:
    return LineCoverage(
        missed_instructions=missed_instructions,
        covered_instructions=covered_instructions,
        missed_branches=missed_branches,
        covered_branches=covered_branches,
    )


def _file(name, counters, lines=None, changed_lines=None) -> FileCoverage:
    return FileCoverage(
        file_name=name,
        file_path="com/example",
        **counters,
        lines=lines,
        changed_lines=changed_lines,
    )


def _commented(name="Commented.java") -> FileCoverage:
    # Lines 2 and 3 are changed comments (no <line> entry); line 10 is executable and not changed.
    return _file(name, _counters(covered=False), {10: _line(missed_instructions=1)}, frozenset({2, 3}))


def _good(name="Good.java") -> FileCoverage:
    return _file(name, _counters(covered=True), {2: _line(covered_instructions=1)}, frozenset({2}))


def _report(name: str, files: dict[str, FileCoverage], group_name: str = "Unknown") -> ReportFileCoverage:
    return ReportFileCoverage("path/" + name, name, Coverage(**_counters(covered=True)), files, group_name)


def _unevaluated(reports, groups=None, changed_files_min=0.0, per_file_min=60.0) -> CoverageEvaluator:
    return CoverageEvaluator(
        report_files_coverage=reports,
        global_min_coverage_overall=0.0,
        global_min_coverage_changed_files=changed_files_min,
        report_groups=groups,
        report_thresholds_default=(0.0, 0.0, per_file_min),
    )


def _evaluate(reports, groups=None, changed_files_min=0.0, per_file_min=60.0) -> CoverageEvaluator:
    evaluator = _unevaluated(reports, groups, changed_files_min, per_file_min)
    evaluator.evaluate()
    return evaluator


@pytest.mark.parametrize("metric", METRICS)
def test_comment_only_file_at_zero_percent_is_not_measured_for_every_metric(mocker: MockerFixture, metric):
    _set_metric(mocker, metric)

    evaluator = _evaluate([_report("R1", {COMMENTED: _commented()})])

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert COMMENTED not in report.changed_files_coverage_reached
    assert COMMENTED not in report.changed_files_passed
    assert report.avg_changed_files_coverage == Counter(missed=0, covered=0)
    assert evaluator.reached_threshold_per_change_file is True
    assert evaluator.total_coverage_changed_lines() is None


def test_comment_only_file_is_left_out_of_the_changed_files_average(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report("R1", {COMMENTED: _commented(), GOOD: _good()})])

    assert evaluator.evaluated_reports_coverage["path/R1"].avg_changed_files_coverage_reached == 100.0
    assert evaluator.total_coverage_changed_files == 100.0


@pytest.mark.parametrize(
    ("lines", "changed_lines"),
    [
        pytest.param({10: _line(missed_instructions=1)}, None, id="unknown-changed-lines"),
        pytest.param(None, frozenset({2, 3}), id="no-line-data"),
        pytest.param({2: _line(missed_instructions=1)}, frozenset({2, 3}), id="one-executable-changed-line"),
    ],
)
def test_file_not_known_to_be_comment_only_keeps_the_per_file_check(mocker: MockerFixture, lines, changed_lines):
    _set_metric(mocker, "instruction")
    code = _file("Code.java", _counters(covered=False), lines, changed_lines)

    evaluator = _evaluate([_report("R1", {"com/example/Code.java": code})])

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert report.changed_files_passed == {"com/example/Code.java": False}
    assert evaluator.reached_threshold_per_change_file is False


@pytest.mark.parametrize("metric", ["instruction", "branch"])
def test_known_empty_changed_line_set_is_not_measured(mocker: MockerFixture, metric):
    # A deletion-only diff or a pure rename changes no executable line: the file is not measured.
    _set_metric(mocker, metric)
    code = _file("Code.java", _counters(covered=False), {10: _line(missed_instructions=1)}, frozenset())

    evaluator = _evaluate([_report("R1", {"com/example/Code.java": code})])

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert "com/example/Code.java" not in report.changed_files_coverage_reached
    assert "com/example/Code.java" not in report.changed_files_passed
    assert evaluator.reached_threshold_per_change_file is True
    assert report.changed_lines.not_measured == ["com/example/Code.java"]


def test_executable_changed_line_keeps_the_check_when_the_metric_has_no_weight_on_its_lines(mocker: MockerFixture):
    _set_metric(mocker, "branch")
    # Line 2 is executable but has no branch: the changed lines hold no branch, the whole file does.
    code = _file("Code.java", _counters(covered=False), {2: _line(missed_instructions=1)}, frozenset({2}))

    evaluator = _evaluate([_report("R1", {"com/example/Code.java": code})])

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_files_passed == {"com/example/Code.java": False}


def test_report_whose_changed_files_are_all_not_measured_counts_as_all_zero_weight(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report("R1", {COMMENTED: _commented()})], changed_files_min=80.0)

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert report.had_changed_files_before_filtering is True
    assert report.changed_files_coverage_reached == {}
    assert report.changed_files_passed == {}
    assert report.avg_changed_files_passed is True
    assert evaluator.reached_threshold_changed_files_average is True
    assert evaluator.total_coverage_changed_files_passed is True


def test_group_average_leaves_out_the_comment_only_file(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate(
        [_report("R1", {COMMENTED: _commented(), GOOD: _good()}, "g1")],
        [ReportGroup(name="g1", paths=["**"])],
    )

    group = evaluator.evaluated_groups_coverage["g1"]
    assert group.avg_changed_files_coverage_reached == 100.0
    assert COMMENTED not in group.changed_files_coverage_reached
    assert COMMENTED not in group.changed_files_passed


def test_not_measured_files_is_empty_before_evaluate():
    assert _unevaluated([_report("R1", {COMMENTED: _commented()})]).not_measured_files() == set()


def test_not_measured_files_is_empty_when_another_report_measures_the_key(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    comment_only = _report("R1", {SHARED: _commented("Shared.java")})
    executable = _report("R2", {SHARED: _file("Shared.java", _counters(False), {2: _line(1)}, frozenset({2}))})

    assert _evaluate([comment_only, executable]).not_measured_files() == set()


def test_not_measured_files_is_empty_when_another_report_has_no_verdict_for_the_key(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    comment_only = _report("R1", {SHARED: _commented("Shared.java")})
    unknown = _report("R2", {SHARED: _file("Shared.java", _counters(False), None, None)})

    assert _evaluate([comment_only, unknown]).not_measured_files() == set()


def test_not_measured_files_holds_the_key_when_every_report_finds_it_not_measured(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    first = _report("R1", {SHARED: _commented("Shared.java")})
    second = _report("R2", {SHARED: _commented("Shared.java")})

    assert _evaluate([first, second]).not_measured_files() == {SHARED}


def test_not_measured_files_is_the_union_over_the_evaluated_reports(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report("R1", {COMMENTED: _commented()}), _report("R2", {OTHER: _commented("Other.java")})])

    assert evaluator.not_measured_files() == {COMMENTED, OTHER}


def test_each_report_records_the_keys_it_skipped(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    evaluator = _evaluate(
        [
            _report("R1", {COMMENTED: _commented(), GOOD: _good()}),
            _report("R2", {OTHER: _commented("Other.java"), COMMENTED: _commented()}),
        ]
    )

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_lines.not_measured == [COMMENTED]
    assert evaluator.evaluated_reports_coverage["path/R2"].changed_lines.not_measured == [OTHER, COMMENTED]


def test_zero_weight_not_measured_file_is_recorded_too(mocker: MockerFixture):
    _set_metric(mocker, "branch")
    no_branch = {**_counters(covered=False), "branch": Counter(missed=0, covered=0)}
    commented = _file("Commented.java", no_branch, {10: _line(missed_instructions=1)}, frozenset({2, 3}))

    evaluator = _evaluate([_report("R1", {COMMENTED: commented})])

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert report.changed_lines.not_measured == [COMMENTED]
    assert COMMENTED not in report.changed_files_coverage_reached


def test_keys_passed_to_evaluate_are_recorded_as_skipped(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    evaluator = _unevaluated([_report("R1", {OLD: _file("Old.java", _counters(False), None, None), GOOD: _good()})])

    evaluator.evaluate(frozenset({OLD}))

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_lines.not_measured == [OLD]


def test_group_records_the_union_of_its_reports_keys(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    evaluator = _evaluate(
        [
            _report("R1", {COMMENTED: _commented(), GOOD: _good()}, "g1"),
            _report("R2", {OTHER: _commented("Other.java")}, "g1"),
        ],
        [ReportGroup(name="g1", paths=["**"])],
    )

    assert sorted(evaluator.evaluated_groups_coverage["g1"].changed_lines.not_measured) == [COMMENTED, OTHER]


def test_clone_of_an_evaluated_report_keeps_its_not_measured_keys(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    evaluator = _evaluate([_report("R1", {COMMENTED: _commented()})])

    copy = evaluator.evaluated_reports_coverage["path/R1"].clone()

    assert copy.changed_lines.not_measured == [COMMENTED]


def test_key_measured_in_one_report_is_checked_in_every_report(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    comment_only = _report("R1", {SHARED: _commented("Shared.java")})
    executable = _report("R2", {SHARED: _file("Shared.java", _counters(False), {2: _line(1)}, frozenset({2}))})

    evaluator = _evaluate([comment_only, executable])

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_files_passed == {SHARED: False}
    assert evaluator.evaluated_reports_coverage["path/R2"].changed_files_passed == {SHARED: False}


def test_evaluate_leaves_out_the_given_keys(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    old = _file("Old.java", _counters(covered=False), None, None)

    evaluator = _unevaluated([_report("R1", {OLD: old, GOOD: _good()})])
    evaluator.evaluate(frozenset({OLD}))

    report = evaluator.evaluated_reports_coverage["path/R1"]
    assert OLD not in report.changed_files_coverage_reached
    assert OLD not in report.changed_files_passed
    assert report.avg_changed_files_coverage_reached == 100.0


def _instruction_counters(missed: int, covered: int) -> dict[str, Counter]:
    return {**_counters(covered=False), "instruction": Counter(missed=missed, covered=covered)}


def test_delta_is_the_same_as_without_the_comment_only_file(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    groups = [ReportGroup(name="g1", paths=["**"])]
    run = _evaluate([_report("R1", {GOOD: _good(), COMMENTED: _commented()}, "g1")], groups)
    baseline = _unevaluated(
        [
            _report(
                "R1",
                {
                    GOOD: _file("Good.java", _instruction_counters(5, 5)),
                    COMMENTED: _file("Commented.java", _instruction_counters(7, 3)),
                },
                "g1",
            )
        ],
        groups,
    )
    baseline.evaluate(run.not_measured_files())
    run_only = _evaluate([_report("R1", {GOOD: _good()}, "g1")], groups)
    baseline_only = _evaluate([_report("R1", {GOOD: _file("Good.java", _instruction_counters(5, 5))}, "g1")], groups)

    comparison = BaselineComparison(run, baseline)
    without = BaselineComparison(run_only, baseline_only)

    assert comparison.global_delta() == without.global_delta()
    assert comparison.group_delta(run.evaluated_groups_coverage["g1"]) == without.group_delta(
        run_only.evaluated_groups_coverage["g1"]
    )
    assert comparison.report_delta(run.evaluated_reports_coverage["path/R1"]) == without.report_delta(
        run_only.evaluated_reports_coverage["path/R1"]
    )


def test_delta_moves_when_the_baseline_keeps_the_comment_only_file(mocker: MockerFixture):
    # Control for the test above: without leaving the key out on the baseline side, the delta moves.
    _set_metric(mocker, "instruction")
    run = _evaluate([_report("R1", {GOOD: _good(), COMMENTED: _commented()})])
    baseline = _evaluate(
        [
            _report(
                "R1",
                {
                    GOOD: _file("Good.java", _instruction_counters(5, 5)),
                    COMMENTED: _file("Commented.java", _instruction_counters(7, 3)),
                },
            )
        ]
    )
    run_only = _evaluate([_report("R1", {GOOD: _good()})])
    baseline_only = _evaluate([_report("R1", {GOOD: _file("Good.java", _instruction_counters(5, 5))})])

    assert (
        BaselineComparison(run, baseline).global_delta() != BaselineComparison(run_only, baseline_only).global_delta()
    )


def test_group_is_flagged_when_all_its_changed_files_are_not_measured(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate(
        [_report("R1", {COMMENTED: _commented()}, "g1")],
        [ReportGroup(name="g1", paths=["**"])],
    )

    assert evaluator.evaluated_groups_coverage["g1"].had_changed_files_before_filtering is True


def test_group_is_not_flagged_when_its_changed_files_are_measured(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate(
        [_report("R1", {GOOD: _good()}, "g1")],
        [ReportGroup(name="g1", paths=["**"])],
    )

    assert evaluator.evaluated_groups_coverage["g1"].had_changed_files_before_filtering is False


def test_group_is_not_flagged_when_another_report_has_measured_changed_files(mocker: MockerFixture):
    # R1's only changed file is not measured, so R1 is flagged; R2's measured file keeps the group unflagged.
    _set_metric(mocker, "instruction")

    evaluator = _evaluate(
        [_report("R1", {COMMENTED: _commented()}, "g1"), _report("R2", {GOOD: _good()}, "g1")],
        [ReportGroup(name="g1", paths=["**"])],
    )

    assert evaluator.evaluated_reports_coverage["path/R1"].had_changed_files_before_filtering is True
    group = evaluator.evaluated_groups_coverage["g1"]
    assert group.changed_files_coverage_reached == {GOOD: 100.0}
    assert group.had_changed_files_before_filtering is False


@pytest.mark.parametrize("metric", ["instruction", "line"])
def test_mixed_pr_changed_lines_hold_only_the_executable_file(mocker: MockerFixture, metric):
    _set_metric(mocker, metric)

    evaluator = _evaluate([_report("R1", {COMMENTED: _commented(), GOOD: _good()})])

    changed_lines = evaluator.evaluated_reports_coverage["path/R1"].changed_lines
    assert changed_lines.files == {GOOD: 100.0}
    assert changed_lines.counter == _good().changed_lines_counter(metric)
    assert changed_lines.excluded == []
    assert changed_lines.not_measured == [COMMENTED]
