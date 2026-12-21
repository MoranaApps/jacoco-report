"""
A module that contains the ChangedLinesCoverage class.
"""

from dataclasses import dataclass, field
from typing import Any, Optional

from jacoco_report.model.counter import Counter


@dataclass(frozen=True)
class UncoveredLines:
    """
    The uncovered changed lines of one changed file, for links in the comment and job summary.

    Attributes:
        path (str): The PR file name the file key matched (the name the blob link uses).
        ranges (tuple[tuple[int, int], ...]): Inclusive (first, last) line numbers, ascending.
    """

    path: str
    ranges: tuple[tuple[int, int], ...]


@dataclass
class ChangedLinesCoverage:
    """
    The coverage of the lines a pull request adds or modifies, summed over the changed files of a report,
    a group or the whole run.

    Attributes:
        counter (Counter): The summed counter of the measurable files.
        files (dict[str, float]): Per file key, its changed-lines coverage in %, measurable files only.
        excluded (list[str]): Keys of files whose changed lines are unknown or that have no line data, each once.
        uncovered (dict[str, UncoveredLines]): Per file key, its uncovered changed lines. Not part of to_dict.
        not_measured (list[str]): Keys of changed files whose diff holds no executable line, each once. Not part of
            to_dict.
    """

    counter: Counter = field(default_factory=lambda: Counter(missed=0, covered=0))
    files: dict[str, float] = field(default_factory=dict)
    excluded: list[str] = field(default_factory=list)
    uncovered: dict[str, UncoveredLines] = field(default_factory=dict)
    not_measured: list[str] = field(default_factory=list)

    @property
    def reached(self) -> float:
        """The coverage in % of the summed counter (0.0 when nothing is measurable)."""
        return self.counter.coverage()

    @property
    def measurable(self) -> bool:
        """True when at least one changed line counts for the selected metric."""
        return self.counter.missed + self.counter.covered > 0

    def add_file(self, key: str, counter: Counter) -> None:
        """
        Adds one file's counter. A file with zero weight adds nothing.

        Parameters:
            key (str): The changed file's key in the report.
            counter (Counter): The file's changed-lines counter for the selected metric.
        """
        self.counter.append(counter)
        if counter.missed + counter.covered > 0:
            self.files[key] = counter.coverage()

    def add_excluded(self, key: str) -> None:
        """
        Records a changed file that is left out of the changed-lines coverage. A key is recorded once.

        Parameters:
            key (str): The changed file's key in the report.
        """
        if key not in self.excluded:
            self.excluded.append(key)

    def add_not_measured(self, key: str) -> None:
        """
        Records a changed file that is not measured: its diff holds no executable line. A key is recorded once.

        The file is left out of the changed-files checks whatever the selected metric, so this is recorded for every
        metric.

        Parameters:
            key (str): The changed file's key in the report.
        """
        if key not in self.not_measured:
            self.not_measured.append(key)

    def add_uncovered(self, key: str, path: str, ranges: tuple[tuple[int, int], ...]) -> None:
        """
        Records the uncovered changed lines of one file.

        Parameters:
            key (str): The changed file's key in the report.
            path (str): The PR file name the key matched.
            ranges (tuple[tuple[int, int], ...]): Inclusive (first, last) line numbers, ascending.
        """
        self.uncovered[key] = UncoveredLines(path=path, ranges=ranges)

    def merge(self, other: "ChangedLinesCoverage") -> None:
        """
        Adds another ChangedLinesCoverage into this one. The other one is not changed.

        Parameters:
            other (ChangedLinesCoverage): The coverage to add (a file key present in both keeps the other's value).
        """
        self.counter.append(other.counter)
        self.files.update(other.files)
        # A file the other side measures without uncovered lines has none: its earlier ranges are stale.
        for key in other.files:
            if key not in other.uncovered:
                self.uncovered.pop(key, None)
        self.uncovered.update(other.uncovered)
        for key in other.excluded:
            self.add_excluded(key)
        for key in other.not_measured:
            self.add_not_measured(key)

    def clone(self) -> "ChangedLinesCoverage":
        """Returns a copy that shares no mutable state with this one."""
        return ChangedLinesCoverage(
            counter=Counter(missed=self.counter.missed, covered=self.counter.covered),
            files=dict(self.files),
            excluded=list(self.excluded),
            uncovered=dict(self.uncovered),
            not_measured=list(self.not_measured),
        )

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON shape of reports-coverage and groups-coverage entries."""
        return {
            "coverage_reached": self.reached,
            "coverage": {"missed": self.counter.missed, "covered": self.counter.covered},
            "files_coverage_reached": dict(self.files),
            "excluded_files": list(self.excluded),
        }


def changed_lines_passed(value: Optional[float], threshold: float) -> Optional[bool]:
    """
    Decides the changed-lines threshold for the run, shared by the comment row and the gate.

    Parameters:
        value (Optional[float]): The run's changed-lines coverage in %, None when nothing is measurable.
        threshold (float): The changed-lines-threshold in %, 0 when off.

    Returns:
        None when the gate is off (threshold 0) or there is nothing to judge (value None); otherwise
        whether the value reaches the threshold.
    """
    if threshold <= 0 or value is None:
        return None
    return value >= threshold
