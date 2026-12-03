from jacoco_report.model.changed_lines_coverage import ChangedLinesCoverage
from jacoco_report.model.counter import Counter
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage


def _with_changed_lines() -> EvaluatedReportCoverage:
    evaluated = EvaluatedReportCoverage("R1", "g1", "path/R1")
    evaluated.changed_lines.add_file("A.java", Counter(missed=1, covered=3))
    evaluated.changed_lines.add_excluded("B.java")
    return evaluated


def test_changed_lines_default_to_an_empty_coverage():
    assert EvaluatedReportCoverage().changed_lines == ChangedLinesCoverage()


def test_clone_copies_changed_lines_detached_from_the_original():
    original = _with_changed_lines()

    copy = original.clone()
    copy.changed_lines.add_file("C.java", Counter(missed=0, covered=4))
    copy.changed_lines.add_excluded("D.java")

    assert copy.changed_lines.to_dict()["excluded_files"] == ["B.java", "D.java"]
    assert original.changed_lines.to_dict() == _with_changed_lines().changed_lines.to_dict()


def test_to_dict_includes_changed_lines():
    assert _with_changed_lines().to_dict()["changed_lines"] == {
        "coverage_reached": 75.0,
        "coverage": {"missed": 1, "covered": 3},
        "files_coverage_reached": {"A.java": 75.0},
        "excluded_files": ["B.java"],
    }
