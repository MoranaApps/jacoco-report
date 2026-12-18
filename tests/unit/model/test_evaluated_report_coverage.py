from jacoco_report.model.changed_lines_coverage import ChangedLinesCoverage
from jacoco_report.model.counter import Counter
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage, ReportThresholds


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


def test_thresholds_default_to_zero():
    assert EvaluatedReportCoverage().thresholds == ReportThresholds(
        overall=0.0, changed_files=0.0, per_changed_file=0.0
    )


def test_to_dict_reports_thresholds_under_the_existing_keys():
    evaluated = EvaluatedReportCoverage()
    evaluated.thresholds = ReportThresholds(overall=75.0, changed_files=70.0, per_changed_file=60.0)

    data = evaluated.to_dict()

    assert data["overall_coverage_threshold"] == 75.0
    assert data["changed_files_threshold"] == 70.0
    assert data["per_changed_file_threshold"] == 60.0


def test_clone_copies_thresholds():
    original = EvaluatedReportCoverage()
    original.thresholds = ReportThresholds(overall=75.0, changed_files=70.0, per_changed_file=60.0)

    assert original.clone().thresholds == original.thresholds
