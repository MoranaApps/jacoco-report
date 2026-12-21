"""
A module that contains the FileCoverage class
"""

from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Optional

from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.utils.enums import MetricTypeEnum


def _is_uncovered(line: LineCoverage, metric_type: str) -> bool:
    """
    Tells whether a line lowers the changed-lines coverage of the metric (see FileCoverage.uncovered_changed_ranges).

    Parameters:
        line (LineCoverage): The line's JaCoCo counters
        metric_type (str): The name of the metric

    Returns:
        bool: False for a metric without a per-line mapping
    """
    match metric_type:
        case MetricTypeEnum.INSTRUCTION.value:
            return line.missed_instructions > 0
        case MetricTypeEnum.BRANCH.value:
            return line.missed_branches > 0
        case MetricTypeEnum.LINE.value:
            return line.covered_instructions == 0 and line.missed_instructions > 0
        case _:
            return False


@dataclass
class _FileLocation:
    """
    The location fields of a FileCoverage: file_name, file_path
    """

    file_name: str
    file_path: str


# dataclasses collect fields in reverse MRO order, so listing _FileLocation after Coverage
# puts file_name and file_path before the six counters, keeping the positional order of the
# original __init__.
@dataclass
class FileCoverage(Coverage, _FileLocation):
    """
    A class that represents the coverage of a file

    lines: the per-line counters keyed by line number, or None when the line data is unavailable.
    changed_lines: the line numbers the pull request adds or modifies in this file, or None when unknown
    (no PR patch, a fallback key matching several PR files, or a baseline report).
    pr_path: the PR file name the key matched (the one whose changed_lines apply), None whenever changed_lines is None.
    """

    lines: Optional[dict[int, LineCoverage]] = None
    changed_lines: Optional[frozenset[int]] = None
    pr_path: Optional[str] = None

    def uncovered_changed_ranges(self, metric_type: str) -> list[tuple[int, int]]:
        """
        Returns the changed lines that lower the changed-lines coverage of the metric, as merged line ranges.

        Per metric: instruction counts a line with missed instructions, branch one with missed branches, line one
        with no covered instruction and some missed. A changed line without a <line> entry never counts. Two
        uncovered lines join one range when every line between them has no <line> entry.

        Parameters:
            metric_type (str): The name of the metric (instruction, branch or line)

        Returns:
            list[tuple[int, int]]: Inclusive (first, last) line numbers in ascending order; empty when there is no
            changed-line or line data, or the metric has no per-line mapping
        """
        if self.lines is None or self.changed_lines is None:
            return []
        uncovered = sorted(
            number
            for number in self.changed_lines
            if number in self.lines and _is_uncovered(self.lines[number], metric_type)
        )
        ranges: list[tuple[int, int]] = []
        for number in uncovered:
            if ranges and not any(between in self.lines for between in range(ranges[-1][1] + 1, number)):
                ranges[-1] = (ranges[-1][0], number)
            else:
                ranges.append((number, number))
        return ranges

    def has_executable_changed_lines(self) -> Optional[bool]:
        """
        Tells whether some changed line of the pull request holds code, judged from the instruction counters.

        A changed line is executable when its <line> entry has missed or covered instructions; a changed line without
        an entry is not. An empty changed-line set (a deletion-only diff, a pure rename or a mode change) has no
        executable line either. The verdict does not depend on the metric: a file with executable changed lines is
        measured for every metric.

        Returns:
            bool or None: True when a changed line is executable, False when none is (comments, blank lines, imports,
            or no changed line at all), None when the changed lines or the line data are unknown
        """
        if self.lines is None or self.changed_lines is None:
            return None
        executable = (self.lines[number] for number in self.changed_lines if number in self.lines)
        return any(line.missed_instructions + line.covered_instructions > 0 for line in executable)

    def changed_lines_counter(self, metric_type: str) -> Optional[Counter]:
        """
        Returns the counter of the given metric summed over the changed lines of the pull request.

        Parameters:
            metric_type (str): The name of the metric (instruction, branch or line)

        Returns:
            Counter or None: None when the changed lines or the line data are unknown, or the metric has no
            per-line mapping (see counter_for_lines)
        """
        if self.changed_lines is None:
            return None
        return self.counter_for_lines(metric_type, self.changed_lines)

    def counter_for_lines(self, metric_type: str, line_numbers: AbstractSet[int]) -> Optional[Counter]:
        """
        Returns the counter of the given metric summed over the given lines.

        Line numbers without a <line> entry (blank lines, comments) are skipped. A line counts as covered
        when covered_instructions > 0, and as missed when covered_instructions == 0 and missed_instructions > 0.

        Parameters:
            metric_type (str): The name of the metric (instruction, branch or line)
            line_numbers (AbstractSet[int]): The line numbers to sum over

        Returns:
            Counter or None: None when there is no line data or the metric cannot be computed per line
        """
        if self.lines is None:
            return None

        selected = [self.lines[number] for number in line_numbers if number in self.lines]
        match metric_type:
            case MetricTypeEnum.INSTRUCTION.value:
                return Counter(
                    missed=sum(line.missed_instructions for line in selected),
                    covered=sum(line.covered_instructions for line in selected),
                )
            case MetricTypeEnum.BRANCH.value:
                return Counter(
                    missed=sum(line.missed_branches for line in selected),
                    covered=sum(line.covered_branches for line in selected),
                )
            case MetricTypeEnum.LINE.value:
                covered = sum(1 for line in selected if line.covered_instructions > 0)
                missed = sum(1 for line in selected if line.covered_instructions == 0 and line.missed_instructions > 0)
                return Counter(missed=missed, covered=covered)
            case _:
                return None

    def __str__(self):
        """
        Returns the string representation of the FileCoverage class

        Returns:
            str: The string representation of the FileCoverage class
        """
        return f"File: {self.file_name}, Path: {self.file_path}, {super().__str__()}"
