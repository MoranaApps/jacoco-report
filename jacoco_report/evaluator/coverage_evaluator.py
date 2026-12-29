"""
A module evaluating the coverage of the reports.
"""

import logging

from collections.abc import Set as AbstractSet
from typing import Optional

from jacoco_report.action_inputs import ActionInputs
from jacoco_report.model.changed_lines_coverage import ChangedLinesCoverage
from jacoco_report.model.counter import Counter
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage, ReportThresholds
from jacoco_report.model.report_group import ReportGroup
from jacoco_report.utils.constants import CHANGED_LINES_METRICS

logger = logging.getLogger(__name__)


class CoverageEvaluator:
    """
    A class evaluating the coverage of the reports.
    The target is to evaluate coverage percentages of overall coverage and changed files coverage and
    to check if they pass the thresholds.
    """

    def __init__(
        self,
        report_files_coverage: list[ReportFileCoverage],
        global_min_coverage_overall: float,
        global_min_coverage_changed_files: float,
        report_groups: Optional[list[ReportGroup]] = None,
        report_thresholds_default: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ):
        # input data stats
        self._report_files_coverage: list[ReportFileCoverage] = report_files_coverage

        # thresholds
        # global-thresholds: (overall, changed-files average)
        self._global_thresholds: tuple[float, float] = (global_min_coverage_overall, global_min_coverage_changed_files)
        # Per-report/group fallback: group field → report-thresholds-default field → 0.0
        # global-thresholds is a separate evaluation pass and is never in this chain.
        self._report_thresholds_default: tuple[float, float, float] = report_thresholds_default
        self._report_groups: list[ReportGroup] = report_groups if report_groups is not None else []
        self.report_group_order: list[str] = [group.name for group in self._report_groups]

        # *** output data for the comment(s) ***
        # global data
        self.total_coverage_overall: float = 0.0
        self.total_coverage_overall_passed: bool = False
        self.total_coverage_changed_files: float = 0.0
        self.total_coverage_changed_files_passed: bool = False

        # evaluated group data
        self.evaluated_groups_coverage: dict[str, EvaluatedReportCoverage] = {}

        # evaluated report files data
        self.evaluated_reports_coverage: dict[str, EvaluatedReportCoverage] = {}

        # violations
        self.violations: list[str] = []
        self.reached_threshold_overall: bool = True
        self.reached_threshold_changed_files_average: bool = True
        self.reached_threshold_per_change_file: bool = True

    def evaluate(self, not_measured: AbstractSet[str] = frozenset()) -> None:
        """
        Evaluates the coverage of the all reports.

        Parameters:
            not_measured (AbstractSet[str]): Keys of changed files to leave out in addition to those this evaluator
                finds not measured. The baseline passes the run's keys, so both sides average the same files.

        Returns:
            None
        """
        m = ActionInputs.get_metric()

        # sum variables needed for the evaluation
        global_overall = Counter(0, 0)
        global_changed_files = Counter(0, 0)
        changed_file_counter = 0
        not_measured_keys = self._find_not_measured_keys() | not_measured

        # evaluation of all report files (report == input xml file)
        seen_report_names: set[str] = set()
        for report in self._report_files_coverage:
            evaluated_coverage_report: EvaluatedReportCoverage = EvaluatedReportCoverage(report.name, report.group_name)
            evaluated_coverage_report.path = report.path

            # get report's overall values
            mi, co = report.overall_coverage.get_values_by_metric(m)
            evaluated_coverage_report.overall_coverage_reached = report.overall_coverage.get_coverage_by_metric(m)
            evaluated_coverage_report.overall_coverage.append(mi, co)
            global_overall.append(mi, co)

            # get report's changed files values
            changed_file_counter += self._add_changed_files(
                report, evaluated_coverage_report, global_changed_files, not_measured_keys, m
            )

            # If report had changed files but none were added (all filtered), mark it
            if report.changed_files_coverage and not evaluated_coverage_report.changed_files_coverage_reached:
                evaluated_coverage_report.had_changed_files_before_filtering = True

            # count reached values from raw weights - changed files
            evaluated_coverage_report.avg_changed_files_coverage_reached = (
                evaluated_coverage_report.avg_changed_files_coverage.coverage()
            )

            # Warn about duplicate XML report name; keying by path prevents data loss.
            if report.name in seen_report_names:
                logger.warning(
                    "Duplicate report name '%s' detected; using file path as unique key to prevent"
                    " data collision. Consider setting a unique <title> per module in the Maven"
                    " JaCoCo plugin to avoid confusion in the PR comment.",
                    report.name,
                )
            seen_report_names.add(report.name)
            self.evaluated_reports_coverage[report.path] = self._evaluate_report(report, evaluated_coverage_report)

        # evaluation of all groups (group == named set of reports with common paths/thresholds)
        for group in self._report_groups:
            evaluated_coverage_group: EvaluatedReportCoverage = EvaluatedReportCoverage(
                group.name, group_name=group.name
            )

            # aggregate all reports belonging to this group
            for evaluated_report_coverage in self.evaluated_reports_coverage.values():
                if evaluated_report_coverage.group_name == group.name:
                    evaluated_coverage_group.overall_coverage.append(evaluated_report_coverage.overall_coverage)
                    evaluated_coverage_group.avg_changed_files_coverage.append(
                        evaluated_report_coverage.avg_changed_files_coverage
                    )
                    evaluated_coverage_group.changed_files_passed.update(evaluated_report_coverage.changed_files_passed)
                    evaluated_coverage_group.changed_files_coverage_reached.update(
                        evaluated_report_coverage.changed_files_coverage_reached
                    )
                    evaluated_coverage_group.changed_lines.merge(evaluated_report_coverage.changed_lines)
                    if evaluated_report_coverage.had_changed_files_before_filtering:
                        evaluated_coverage_group.had_changed_files_before_filtering = True

            # A group is flagged only when all its changed files were filtered: a measured file in another of its
            # reports keeps its row in the comment.
            if evaluated_coverage_group.changed_files_coverage_reached:
                evaluated_coverage_group.had_changed_files_before_filtering = False

            # count reached values from raw weights
            evaluated_coverage_group.overall_coverage_reached = evaluated_coverage_group.overall_coverage.coverage()
            evaluated_coverage_group.avg_changed_files_coverage_reached = (
                evaluated_coverage_group.avg_changed_files_coverage.coverage()
            )

            if (
                evaluated_coverage_group.overall_coverage.covered == 0
                and evaluated_coverage_group.overall_coverage.missed == 0
                and not any(ev.group_name == group.name for ev in self.evaluated_reports_coverage.values())
            ):
                logger.info("Group '%s' has no reports contributing after filtering.", group.name)

            # save the evaluated group
            self.evaluated_groups_coverage[group.name] = self.evaluate_group(evaluated_coverage_group, group)

        # evaluate the global coverage values
        self.total_coverage_overall = global_overall.coverage()
        self.total_coverage_changed_files = global_changed_files.coverage()
        self.total_coverage_overall_passed = self.total_coverage_overall >= self._global_thresholds[0]

        if changed_file_counter == 0:
            self.total_coverage_changed_files_passed = True
        else:
            self.total_coverage_changed_files_passed = self.total_coverage_changed_files >= self._global_thresholds[1]

        # review for violations
        self.review_violations()

    def _add_changed_files(
        self,
        report: ReportFileCoverage,
        evaluated_coverage: EvaluatedReportCoverage,
        global_changed_files: Counter,
        not_measured_keys: AbstractSet[str],
        metric: str,
    ) -> int:
        """
        Adds the changed files of one report to the changed-files average, the per-file values and the changed-lines
        coverage. Files with zero metric weight and files in not_measured_keys are left out. A file in not_measured_keys
        is recorded as not measured first, so the record does not depend on the metric.

        Parameters:
            report (ReportFileCoverage): The report whose changed files are added
            evaluated_coverage (EvaluatedReportCoverage): The evaluated coverage of the report
            global_changed_files (Counter): The changed-files counter summed over all reports, updated in place
            not_measured_keys (AbstractSet[str]): The keys left out of the changed-files checks
            metric (str): The selected metric

        Returns:
            int: The number of changed files added
        """
        added = 0
        for key, changed_file_coverage in report.changed_files_coverage.items():
            if key in not_measured_keys:
                evaluated_coverage.changed_lines.add_not_measured(key)
                continue
            mi, co = changed_file_coverage.get_values_by_metric(metric)
            # Skip files with zero metric weight (no coverage data for selected metric)
            has_file_metric_weight = not (mi == 0 and co == 0)
            if not has_file_metric_weight:
                continue
            added += 1
            global_changed_files.append(mi, co)  # sum all reports
            evaluated_coverage.changed_files_coverage_reached[key] = changed_file_coverage.get_coverage_by_metric(
                metric
            )
            evaluated_coverage.avg_changed_files_coverage.append(mi, co)
            if changed_file_coverage.pr_path is not None:
                evaluated_coverage.changed_file_paths[key] = changed_file_coverage.pr_path
            self._add_changed_lines(evaluated_coverage, key, changed_file_coverage, metric)
        return added

    def not_measured_files(self) -> set[str]:
        """
        Returns the keys of the changed files that evaluate() left out as not measured, over all evaluated reports.

        Empty before evaluate(), and when no changed file is not measured. The orchestrator reads this instead of the
        parsed reports.

        Returns:
            set[str]: The keys recorded as not measured in the evaluated reports
        """
        return {key for report in self.evaluated_reports_coverage.values() for key in report.changed_lines.not_measured}

    def _find_not_measured_keys(self) -> set[str]:
        """
        Returns the keys of the changed files that are not measured: in every report holding the key, its changed
        lines have no executable code (see FileCoverage.has_executable_changed_lines). A report without a verdict for
        the key (unknown changed lines or line data) keeps it checked, so each key is decided once for the whole run.

        Returns:
            set[str]: The keys to leave out of the changed-files checks; empty when no changed file is not measured
        """
        verdicts: dict[str, set[Optional[bool]]] = {}
        for report in self._report_files_coverage:
            for key, changed_file_coverage in report.changed_files_coverage.items():
                verdicts.setdefault(key, set()).add(changed_file_coverage.has_executable_changed_lines())
        return {key for key, found in verdicts.items() if found == {False}}

    @staticmethod
    def _add_changed_lines(
        evaluated_coverage: EvaluatedReportCoverage, key: str, file_coverage: FileCoverage, metric: str
    ) -> None:
        """
        Adds one changed file to the changed-lines coverage of a report.

        A file whose changed lines or line data are unknown is excluded. A metric without a per-line mapping
        (complexity, method, class) adds nothing. A file with uncovered changed lines and a known PR file name
        also records those lines as ranges, for the links in the comment and job summary.

        Parameters:
            evaluated_coverage (EvaluatedReportCoverage): The report being evaluated
            key (str): The changed file's key in the report
            file_coverage (FileCoverage): The changed file
            metric (str): The selected metric
        """
        if metric not in CHANGED_LINES_METRICS:
            return
        counter = file_coverage.changed_lines_counter(metric)
        if counter is None:
            evaluated_coverage.changed_lines.add_excluded(key)
        else:
            evaluated_coverage.changed_lines.add_file(key, counter)
            ranges = file_coverage.uncovered_changed_ranges(metric)
            if ranges and file_coverage.pr_path is not None:
                evaluated_coverage.changed_lines.add_uncovered(key, file_coverage.pr_path, tuple(ranges))

    def total_coverage_changed_lines(self) -> Optional[float]:
        """
        Returns the changed-lines coverage summed over all evaluated reports.

        Returns:
            float or None: None when no changed line is measurable for the selected metric
        """
        total = ChangedLinesCoverage()
        for evaluated_report in self.evaluated_reports_coverage.values():
            total.merge(evaluated_report.changed_lines)
        return total.reached if total.measurable else None

    def review_violations(self) -> None:
        """
        Reviews the coverage evaluation results and appends violations to the violations list.
        """
        if not self.total_coverage_overall_passed:
            self.violations.append(
                f"Global overall coverage {self.total_coverage_overall} is below the threshold "
                f"{self._global_thresholds[0]}."
            )
            self.reached_threshold_overall = False
        if not self.total_coverage_changed_files_passed:
            self.violations.append(
                f"Global changed files coverage {self.total_coverage_changed_files} is below the threshold "
                f"{self._global_thresholds[1]}."
            )
            self.reached_threshold_changed_files_average = False

        # group violations
        group_violations: list[str] = []
        for group_name, evaluated_coverage_group in self.evaluated_groups_coverage.items():
            if not evaluated_coverage_group.overall_passed:
                group_violations.append(
                    f"Group '{group_name}' overall coverage {evaluated_coverage_group.overall_coverage_reached} "
                    f"is below the threshold {evaluated_coverage_group.thresholds.overall}."
                )
                self.reached_threshold_overall = False
            if not evaluated_coverage_group.avg_changed_files_passed:
                group_violations.append(
                    f"Group '{group_name}' changed files coverage "
                    f"{evaluated_coverage_group.avg_changed_files_coverage_reached} is below the threshold "
                    f"{evaluated_coverage_group.thresholds.changed_files}."
                )
                self.reached_threshold_changed_files_average = False

        report_violations: list[str] = []
        changed_files_violations: list[str] = []

        for evaluated_coverage_report in self.evaluated_reports_coverage.values():
            report_display = evaluated_coverage_report.name
            if not evaluated_coverage_report.overall_passed:
                report_violations.append(
                    f"Report '{report_display}' overall coverage {evaluated_coverage_report.overall_coverage_reached} "
                    f"is below the threshold {evaluated_coverage_report.thresholds.overall}."
                )
                self.reached_threshold_overall = False
            if not evaluated_coverage_report.avg_changed_files_passed:
                report_violations.append(
                    f"Report '{report_display}' changed files coverage "
                    f"{evaluated_coverage_report.avg_changed_files_coverage_reached} is below the threshold "
                    f"{evaluated_coverage_report.thresholds.changed_files}."
                )
                self.reached_threshold_changed_files_average = False
            for key, passed in evaluated_coverage_report.changed_files_passed.items():
                if not passed:
                    changed_files_violations.append(
                        f"Report '{report_display}' changed file '{key}' coverage "
                        f"{evaluated_coverage_report.changed_files_coverage_reached[key]} is below the threshold "
                        f"{evaluated_coverage_report.thresholds.per_changed_file}."
                    )
                    self.reached_threshold_per_change_file = False

        # Add all violations to the list
        self.violations.extend(group_violations)
        self.violations.extend(report_violations)
        self.violations.extend(changed_files_violations)

    def evaluate_group(
        self, evaluated_coverage: EvaluatedReportCoverage, group: ReportGroup
    ) -> EvaluatedReportCoverage:
        """
        Evaluates the coverage of one report group.
        Uses group-level thresholds when set, otherwise falls back to report-thresholds-default (then 0.0).
        global-thresholds is a separate evaluation pass and is never in this fallback chain.
        """
        overall_threshold, changed_files_threshold, changed_per_file_threshold = self._group_thresholds(group)
        evaluated_coverage.thresholds = ReportThresholds(
            overall=overall_threshold,
            changed_files=changed_files_threshold,
            per_changed_file=changed_per_file_threshold,
        )

        has_overall_metric_weight = not (
            evaluated_coverage.overall_coverage.covered == 0 and evaluated_coverage.overall_coverage.missed == 0
        )
        if not has_overall_metric_weight:
            evaluated_coverage.overall_coverage_reached = 0.0
            evaluated_coverage.overall_passed = True
        else:
            evaluated_coverage.overall_passed = evaluated_coverage.overall_coverage_reached >= overall_threshold

        has_changed_files_for_log = bool(evaluated_coverage.changed_files_coverage_reached)
        has_changed_files_metric_weight = not (
            evaluated_coverage.avg_changed_files_coverage.covered == 0
            and evaluated_coverage.avg_changed_files_coverage.missed == 0
        )
        if not has_changed_files_metric_weight:
            evaluated_coverage.avg_changed_files_coverage_reached = 0.0
            evaluated_coverage.avg_changed_files_passed = True
        else:
            evaluated_coverage.avg_changed_files_passed = (
                evaluated_coverage.avg_changed_files_coverage_reached >= changed_files_threshold
            )

        if has_overall_metric_weight:
            logger.info(
                "Group '%s' reached overall coverage of %.1f%% with threshold set to %.1f%%",
                evaluated_coverage.name,
                evaluated_coverage.overall_coverage_reached,
                overall_threshold,
            )
        else:
            logger.info(
                "Group '%s' has no overall coverage data for selected metric; treated as passed.",
                evaluated_coverage.name,
            )
        # Log changed files info when there are files with metric weight, or when all files
        # were filtered out (zero metric weight or not measured).
        if has_changed_files_for_log or not has_changed_files_metric_weight:
            if has_changed_files_metric_weight:
                logger.info(
                    "Group '%s' reached average changed files coverage of %.1f%% with threshold set to %.1f%%",
                    evaluated_coverage.name,
                    evaluated_coverage.avg_changed_files_coverage_reached,
                    changed_files_threshold,
                )
            else:
                logger.info(
                    "Group '%s' has no changed-files coverage data for selected metric; treated as passed.",
                    evaluated_coverage.name,
                )

        return evaluated_coverage

    def _evaluate_report(
        self, report_coverage: ReportFileCoverage, evaluated_coverage_report: EvaluatedReportCoverage
    ) -> EvaluatedReportCoverage:
        """
        Evaluates the coverage of the one report.
        Evaluation uses group thresholds when set, otherwise falls back to
        report-thresholds-default (then 0.0). global-thresholds is a separate
        evaluation pass and is never in this fallback chain.

        Parameters:
            report_coverage (ReportFileCoverage): The coverage of the report
            evaluated_coverage_report (EvaluatedReportCoverage): The evaluated coverage of the report

        Returns:
            EvaluatedReportCoverage: The evaluated coverage of the report
        """
        # get the thresholds for the report
        overall_threshold, changed_files_threshold, changed_per_file_threshold = self._set_thresholds(
            report_coverage.group_name
        )
        evaluated_coverage_report.thresholds = ReportThresholds(
            overall=overall_threshold,
            changed_files=changed_files_threshold,
            per_changed_file=changed_per_file_threshold,
        )

        has_overall_metric_weight = not (
            evaluated_coverage_report.overall_coverage.covered == 0
            and evaluated_coverage_report.overall_coverage.missed == 0
        )
        if not has_overall_metric_weight:
            evaluated_coverage_report.overall_coverage_reached = 0.0
            evaluated_coverage_report.overall_passed = True
        else:
            evaluated_coverage_report.overall_passed = (
                evaluated_coverage_report.overall_coverage_reached >= overall_threshold
            )

        has_avg_changed_files_metric_weight = not (
            evaluated_coverage_report.avg_changed_files_coverage.covered == 0
            and evaluated_coverage_report.avg_changed_files_coverage.missed == 0
        )
        if not has_avg_changed_files_metric_weight:
            evaluated_coverage_report.avg_changed_files_coverage_reached = 0.0
            evaluated_coverage_report.avg_changed_files_passed = True
        else:
            evaluated_coverage_report.avg_changed_files_passed = (
                evaluated_coverage_report.avg_changed_files_coverage_reached >= changed_files_threshold
            )

        # Per-file thresholds apply to the changed files evaluate() kept. Files with zero metric weight and files
        # not measured are not in changed_files_coverage_reached, so they get no entry and no PR comment row.
        for key, coverage in evaluated_coverage_report.changed_files_coverage_reached.items():
            evaluated_coverage_report.changed_files_passed[key] = coverage >= changed_per_file_threshold

        if has_overall_metric_weight:
            logger.info(
                "Report '%s' reached overall coverage of %.1f%% with threshold set to %.1f%%",
                report_coverage.name,
                evaluated_coverage_report.overall_coverage_reached,
                overall_threshold,
            )
        else:
            logger.info(
                "Report '%s' has no overall coverage data for selected metric; treated as passed.",
                report_coverage.name,
            )
        if report_coverage.changed_files_coverage:
            if has_avg_changed_files_metric_weight:
                logger.info(
                    "Report '%s' reached average changed files coverage of %.1f%% with threshold set to %.1f%%",
                    report_coverage.name,
                    evaluated_coverage_report.avg_changed_files_coverage_reached,
                    changed_files_threshold,
                )
            else:
                logger.info(
                    "Report '%s' has no changed-files coverage data for selected metric; treated as passed.",
                    report_coverage.name,
                )

        return evaluated_coverage_report

    def _set_thresholds(self, group_name: str) -> tuple[float, float, float]:
        """
        Returns coverage thresholds for a report using the field-level fallback chain:
        group field → report-thresholds-default → 0.0.
        global-thresholds is a separate evaluation pass and is never in this chain.
        """
        group = next((g for g in self._report_groups if g.name == group_name), None)
        if group is None:
            return self._report_thresholds_default
        return self._group_thresholds(group)

    def _group_thresholds(self, group: ReportGroup) -> tuple[float, float, float]:
        """
        Returns the group's (overall, changed files, per changed file) thresholds, filling each unset field
        from report-thresholds-default.
        """
        return (
            (
                group.min_coverage_overall
                if group.min_coverage_overall is not None
                else self._report_thresholds_default[0]
            ),
            (
                group.min_coverage_changed_files
                if group.min_coverage_changed_files is not None
                else self._report_thresholds_default[1]
            ),
            (
                group.min_coverage_per_changed_file
                if group.min_coverage_per_changed_file is not None
                else self._report_thresholds_default[2]
            ),
        )

    def changed_files_count(self) -> int:
        """
        Returns the total number of changed files across all reports.
        """
        return sum(len(report.changed_files_coverage) for report in self._report_files_coverage)
