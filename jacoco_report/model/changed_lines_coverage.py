"""
A module that contains the ChangedLinesCoverage class.
"""

from dataclasses import dataclass, field
from typing import Any

from jacoco_report.model.counter import Counter


@dataclass
class ChangedLinesCoverage:
    """
    The coverage of the lines a pull request adds or modifies, summed over the changed files of a report,
    a group or the whole run.

    Attributes:
        counter (Counter): The summed counter of the measurable files.
        files (dict[str, float]): Per file key, its changed-lines coverage in %, measurable files only.
        excluded (list[str]): Keys of files whose changed lines are unknown or that have no line data, each once.
    """

    counter: Counter = field(default_factory=lambda: Counter(missed=0, covered=0))
    files: dict[str, float] = field(default_factory=dict)
    excluded: list[str] = field(default_factory=list)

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

    def merge(self, other: "ChangedLinesCoverage") -> None:
        """
        Adds another ChangedLinesCoverage into this one. The other one is not changed.

        Parameters:
            other (ChangedLinesCoverage): The coverage to add (a file key present in both keeps the other's value).
        """
        self.counter.append(other.counter)
        self.files.update(other.files)
        for key in other.excluded:
            self.add_excluded(key)

    def clone(self) -> "ChangedLinesCoverage":
        """Returns a copy that shares no mutable state with this one."""
        return ChangedLinesCoverage(
            counter=Counter(missed=self.counter.missed, covered=self.counter.covered),
            files=dict(self.files),
            excluded=list(self.excluded),
        )

    def to_dict(self) -> dict[str, Any]:
        """Returns the JSON shape of reports-coverage and groups-coverage entries."""
        return {
            "coverage_reached": self.reached,
            "coverage": {"missed": self.counter.missed, "covered": self.counter.covered},
            "files_coverage_reached": dict(self.files),
            "excluded_files": list(self.excluded),
        }
