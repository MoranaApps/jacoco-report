import pytest
from pytest_mock import MockerFixture

from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.changed_lines_coverage import UncoveredLines
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.model.report_group import ReportGroup


def _set_metric(mocker: MockerFixture, metric: str) -> None:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value=metric)


def _counters() -> dict[str, Counter]:
    return {
        "instruction": Counter(missed=2, covered=10),
        "branch": Counter(missed=1, covered=5),
        "line": Counter(missed=1, covered=4),
        "complexity": Counter(missed=1, covered=9),
        "method": Counter(missed=0, covered=3),
        "clazz": Counter(missed=0, covered=2),
    }


def _file(name: str, lines=None, changed_lines=None, pr_path=None) -> FileCoverage:
    counters = _counters()
    return FileCoverage(
        file_name=name,
        file_path="com/example",
        instruction=counters["instruction"],
        branch=counters["branch"],
        line=counters["line"],
        complexity=counters["complexity"],
        method=counters["method"],
        clazz=counters["clazz"],
        lines=lines,
        changed_lines=changed_lines,
        pr_path=pr_path,
    )


def _line(missed_instructions: int, covered_instructions: int, missed_branches: int, covered_branches: int):
    return LineCoverage(
        missed_instructions=missed_instructions,
        covered_instructions=covered_instructions,
        missed_branches=missed_branches,
        covered_branches=covered_branches,
    )


# Line 5 fully covered, line 7 missed (instructions and one branch), line 9 covered with both branches.
_LINES_A = {
    5: _line(0, 3, 0, 0),
    7: _line(2, 0, 1, 0),
    9: _line(0, 2, 0, 2),
    11: _line(0, 0, 0, 0),
}


def _report(name: str, group_name: str, files: dict[str, FileCoverage]) -> ReportFileCoverage:
    overall = Coverage(**_counters())
    return ReportFileCoverage("path/" + name, name, overall, files, group_name)


def _report_one() -> ReportFileCoverage:
    return _report(
        "R1",
        "g1",
        {
            # changed lines 5 and 7: instruction 2 missed / 3 covered, branch 1 missed / 0 covered,
            # line 1 covered / 1 missed
            "com/example/A.java": _file("A.java", _LINES_A, frozenset({5, 7})),
            # no line data in the XML: excluded
            "com/example/B.java": _file("B.java", None, frozenset({5})),
            # changed lines unknown (no PR patch): excluded
            "com/example/C.java": _file("C.java", _LINES_A, None),
            # changed line 100 has no entry in the XML: no weight, not excluded
            "com/example/D.java": _file("D.java", _LINES_A, frozenset({100})),
        },
    )


def _report_two() -> ReportFileCoverage:
    return _report("R2", "g1", {"com/example/E.java": _file("E.java", {3: _line(0, 4, 0, 0)}, frozenset({3}))})


def _evaluate(reports, groups=None) -> CoverageEvaluator:
    evaluator = CoverageEvaluator(
        report_files_coverage=reports,
        global_min_coverage_overall=0.0,
        global_min_coverage_changed_files=0.0,
        report_groups=groups,
    )
    evaluator.evaluate()
    return evaluator


def test_report_instruction_counts_changed_lines_with_line_data(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one()])

    changed_lines = evaluator.evaluated_reports_coverage["path/R1"].changed_lines
    assert changed_lines.counter == Counter(missed=2, covered=3)
    assert changed_lines.reached == 60.0
    assert changed_lines.files == {"com/example/A.java": 60.0}


def test_report_excludes_files_without_known_lines_and_keeps_zero_weight_out(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one()])

    changed_lines = evaluator.evaluated_reports_coverage["path/R1"].changed_lines
    assert changed_lines.excluded == ["com/example/B.java", "com/example/C.java"]
    assert "com/example/D.java" not in changed_lines.files


@pytest.mark.parametrize(
    ("metric", "expected_counter"),
    [
        ("branch", Counter(missed=1, covered=0)),
        ("line", Counter(missed=1, covered=1)),
    ],
)
def test_report_branch_and_line_use_the_same_changed_lines(mocker: MockerFixture, metric, expected_counter):
    _set_metric(mocker, metric)

    evaluator = _evaluate([_report_one()])

    assert evaluator.evaluated_reports_coverage["path/R1"].changed_lines.counter == expected_counter


def test_group_sums_its_reports_changed_lines(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one(), _report_two()], [ReportGroup(name="g1", paths=["**"])])

    changed_lines = evaluator.evaluated_groups_coverage["g1"].changed_lines
    assert changed_lines.counter == Counter(missed=2, covered=7)
    assert changed_lines.files == {"com/example/A.java": 60.0, "com/example/E.java": 100.0}
    assert changed_lines.excluded == ["com/example/B.java", "com/example/C.java"]


def test_global_value_sums_all_reports(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one(), _report_two()])

    assert evaluator.total_coverage_changed_lines() == 77.78


def test_global_value_is_none_when_nothing_is_measurable(mocker: MockerFixture):
    _set_metric(mocker, "instruction")
    report = _report("R3", "Unknown", {"com/example/B.java": _file("B.java", None, frozenset({5}))})

    evaluator = _evaluate([report])

    assert evaluator.total_coverage_changed_lines() is None
    assert evaluator.evaluated_reports_coverage["path/R3"].changed_lines.excluded == ["com/example/B.java"]


def test_group_without_reports_is_not_measurable(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one()], [ReportGroup(name="empty", paths=["**"])])

    changed_lines = evaluator.evaluated_groups_coverage["empty"].changed_lines
    assert changed_lines.measurable is False
    assert changed_lines.excluded == []


@pytest.mark.parametrize("metric", ["complexity", "method", "class"])
def test_metric_without_line_mapping_computes_nothing(mocker: MockerFixture, metric):
    _set_metric(mocker, metric)

    evaluator = _evaluate([_report_one(), _report_two()], [ReportGroup(name="g1", paths=["**"])])

    report_changed_lines = evaluator.evaluated_reports_coverage["path/R1"].changed_lines
    assert report_changed_lines.measurable is False
    assert report_changed_lines.excluded == []
    assert report_changed_lines.files == {}
    assert evaluator.evaluated_groups_coverage["g1"].changed_lines.measurable is False
    assert evaluator.total_coverage_changed_lines() is None


def test_report_to_dict_carries_changed_lines(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_one()])

    assert evaluator.evaluated_reports_coverage["path/R1"].to_dict()["changed_lines"] == {
        "coverage_reached": 60.0,
        "coverage": {"missed": 2, "covered": 3},
        "files_coverage_reached": {"com/example/A.java": 60.0},
        "excluded_files": ["com/example/B.java", "com/example/C.java"],
    }


def _report_with_pr_path(pr_path) -> ReportFileCoverage:
    # Lines 5 and 7 changed; line 7 is missed, line 5 covered.
    return _report("R3", "g1", {"com/example/A.java": _file("A.java", _LINES_A, frozenset({5, 7}), pr_path)})


def test_uncovered_ranges_keep_the_pr_file_name_of_the_changed_file(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_with_pr_path("src/main/A.java")])

    changed_lines = evaluator.evaluated_reports_coverage["path/R3"].changed_lines
    assert changed_lines.uncovered == {"com/example/A.java": UncoveredLines(path="src/main/A.java", ranges=((7, 7),))}


def test_uncovered_ranges_need_a_pr_path(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate([_report_with_pr_path(None)])

    assert evaluator.evaluated_reports_coverage["path/R3"].changed_lines.uncovered == {}


@pytest.mark.parametrize("metric", ["branch", "line"])
def test_uncovered_ranges_follow_the_selected_metric(mocker: MockerFixture, metric):
    _set_metric(mocker, metric)

    evaluator = _evaluate([_report_with_pr_path("src/main/A.java")])

    uncovered = evaluator.evaluated_reports_coverage["path/R3"].changed_lines.uncovered
    assert uncovered == {"com/example/A.java": UncoveredLines(path="src/main/A.java", ranges=((7, 7),))}


def test_metric_without_line_mapping_records_no_uncovered_ranges(mocker: MockerFixture):
    _set_metric(mocker, "complexity")

    evaluator = _evaluate([_report_with_pr_path("src/main/A.java")])

    assert evaluator.evaluated_reports_coverage["path/R3"].changed_lines.uncovered == {}


def test_group_keeps_the_uncovered_ranges_of_its_reports(mocker: MockerFixture):
    _set_metric(mocker, "instruction")

    evaluator = _evaluate(
        [_report_with_pr_path("src/main/A.java"), _report_two()], [ReportGroup(name="g1", paths=["**"])]
    )

    uncovered = evaluator.evaluated_groups_coverage["g1"].changed_lines.uncovered
    assert uncovered == {"com/example/A.java": UncoveredLines(path="src/main/A.java", ranges=((7, 7),))}
