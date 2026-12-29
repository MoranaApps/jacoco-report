"""
A module that contains the EvaluatedCoverage class.
"""

from dataclasses import dataclass

from jacoco_report.model.changed_lines_coverage import ChangedLinesCoverage
from jacoco_report.model.counter import Counter


@dataclass(frozen=True)
class ReportThresholds:
    """
    The coverage thresholds in % that one report or group was evaluated against.

    Attributes:
        overall (float): The overall coverage threshold.
        changed_files (float): The average changed-files coverage threshold.
        per_changed_file (float): The threshold each changed file was checked against.
    """

    overall: float = 0.0
    changed_files: float = 0.0
    per_changed_file: float = 0.0


class EvaluatedReportCoverage:
    """
    A class that represents an evaluated coverage of one report file or report group.
    """

    def __init__(self, name: str = "Unknown", group_name: str = "Unknown", path: str = ""):
        self.name: str = name
        self.path: str = path
        self.group_name: str = group_name

        # PR comment data
        # summary data
        self.overall_passed: bool = True
        self.overall_coverage_reached: float = 0.0
        self.thresholds: ReportThresholds = ReportThresholds()
        self.overall_coverage: Counter = Counter(0, 0)  # to keep information about coverage weight

        self.avg_changed_files_passed: bool = True
        self.avg_changed_files_coverage_reached: float = 0.0
        self.avg_changed_files_coverage: Counter = Counter(0, 0)  # to keep information about coverage weight

        # per each changed file data
        self.changed_files_passed: dict[str, bool] = {}
        self.changed_files_coverage_reached: dict[str, float] = {}
        # Link targets for the comment and job summary. Coverage stays keyed by the report.
        self.changed_file_paths: dict[str, str] = {}

        # Flag: True if original report had changed files but all were filtered (zero metric weight or not measured)
        self.had_changed_files_before_filtering: bool = False

        # changed lines (lines the PR adds or modifies) for the selected metric
        self.changed_lines: ChangedLinesCoverage = ChangedLinesCoverage()

    def to_dict(self) -> dict:
        """Convert object to dictionary for JSON serialization"""
        return {
            "name": self.name,
            "path": self.path,
            "group_name": self.group_name,
            "overall_passed": self.overall_passed,
            "overall_coverage_reached": self.overall_coverage_reached,
            "overall_coverage_threshold": self.thresholds.overall,
            "overall_coverage": {"missed": self.overall_coverage.missed, "covered": self.overall_coverage.covered},
            "avg_changed_files_passed": self.avg_changed_files_passed,
            "avg_changed_files_coverage_reached": self.avg_changed_files_coverage_reached,
            "avg_changed_files_coverage": {
                "missed": self.avg_changed_files_coverage.missed,
                "covered": self.avg_changed_files_coverage.covered,
            },
            "changed_files_passed": self.changed_files_passed,
            "changed_files_threshold": self.thresholds.changed_files,
            "changed_files_coverage_reached": self.changed_files_coverage_reached,
            "per_changed_file_threshold": self.thresholds.per_changed_file,
            "had_changed_files_before_filtering": self.had_changed_files_before_filtering,
            "changed_lines": self.changed_lines.to_dict(),
        }

    def clone(self) -> "EvaluatedReportCoverage":
        """Return a detached copy of the evaluated coverage object."""
        clone = EvaluatedReportCoverage(self.name, self.group_name, self.path)
        clone.overall_passed = self.overall_passed
        clone.overall_coverage_reached = self.overall_coverage_reached
        clone.thresholds = self.thresholds
        clone.overall_coverage = Counter(self.overall_coverage.missed, self.overall_coverage.covered)

        clone.avg_changed_files_passed = self.avg_changed_files_passed
        clone.avg_changed_files_coverage_reached = self.avg_changed_files_coverage_reached
        clone.avg_changed_files_coverage = Counter(
            self.avg_changed_files_coverage.missed,
            self.avg_changed_files_coverage.covered,
        )

        clone.changed_files_passed = dict(self.changed_files_passed)
        clone.changed_files_coverage_reached = dict(self.changed_files_coverage_reached)
        clone.changed_file_paths = dict(self.changed_file_paths)
        clone.had_changed_files_before_filtering = self.had_changed_files_before_filtering
        clone.changed_lines = self.changed_lines.clone()
        return clone
