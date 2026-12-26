"""
A module that contains the PRCommentGenerator class.
"""

import hashlib
import logging
import os
from dataclasses import dataclass
from functools import cached_property
from textwrap import dedent
from typing import Callable, Optional

from jacoco_report.action_inputs import ActionInputs
from jacoco_report.evaluator.baseline_comparison import BaselineComparison, CoverageDelta
from jacoco_report.evaluator.baseline_verification import UNVERIFIED_BASELINE_NOTE
from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.generator.report_body import (
    code_span,
    excluded_files_note,
    split_excluded,
    ReportParts,
    comment_rules,
    fit_to_limit,
    split_table,
    split_ungrouped,
    summary_rules,
)
from jacoco_report.generator.uncovered_lines import UNCOVERED_LINES_HEADER, uncovered_lines_cell
from jacoco_report.model.changed_lines_coverage import changed_lines_passed
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage
from jacoco_report.utils.constants import ACTION_REPOSITORY, ACTION_REPOSITORY_URL, CHANGED_LINES_METRICS
from jacoco_report.utils.enums import CommentLevelEnum, FailOnThresholdEnum, ReportTargetEnum
from jacoco_report.utils.gh_action import write_job_summary
from jacoco_report.utils.github import GitHub, get_server_url

logger = logging.getLogger(__name__)

_MD_LINK_TEXT_UNSAFE = str.maketrans({"[": "\\[", "]": "\\]", "`": "\\`", "|": "\\|"})


SUMMARY_NO_COMMENT_INFO = (
    "report-target is 'summary': no PR comment is created, updated or removed (update-comment is ignored)."
)
ALL_FILTERED_MESSAGE = (
    "All reports are unchanged: skip-unchanged removed every report, so there are no coverage rows to show."
)


@dataclass(frozen=True)
class SummaryRow:
    """One row of the global summary table: the coverage reached, whether it passed, and its threshold."""

    reached: float
    passed: bool
    threshold: float


def _single_line(text: str) -> str:
    """Keep a name on one line, so that a line break in it cannot split its table row or list item."""
    return text.replace("\r", " ").replace("\n", " ")


def _name_cell(name: str) -> str:
    """
    A name as a table cell: one line, in a code span, with each `|` escaped as `\\|`. A table splits cells on `|`
    even inside a code span; GitHub drops the backslash of `\\|` when it renders the cell.
    """
    return code_span(_single_line(name)).replace("|", "\\|")


def _escape_md_link_text(text: str) -> str:
    """Escape characters that break Markdown inline-link text."""
    return _single_line(text).translate(_MD_LINK_TEXT_UNSAFE)


def _diffs_or_zero(delta: Optional[CoverageDelta]) -> tuple[float, float]:
    """Return a Δ as (overall, changed files) for a table row; a row without a matched baseline shows 0.0%."""
    if delta is None:
        return 0.0, 0.0
    return delta.overall, delta.changed_files


# Cell of a changed-lines value that is not measurable, or a threshold/status that does not apply to it
_NOT_MEASURED = "—"


def _changed_lines_enabled() -> bool:
    """Whether the selected metric has a changed-lines coverage, which the tables show as a column or row."""
    return ActionInputs.get_metric() in CHANGED_LINES_METRICS


def _changed_lines_cell(value: Optional[float]) -> str:
    """A changed-lines percentage, or a dash when nothing is measurable."""
    return _NOT_MEASURED if value is None else f"{value}%"


def _changed_lines_of(coverage: EvaluatedReportCoverage) -> Optional[float]:
    """The changed-lines percentage of a report or group row, None when nothing is measurable."""
    return coverage.changed_lines.reached if coverage.changed_lines.measurable else None


def _table(header: list[str], separator: list[str]) -> str:
    """The header and separator lines of a markdown table: one entry per column in each list."""
    return f"| {' | '.join(header)} |\n|{'|'.join(separator)}|"


def _changed_lines_cells(coverage: EvaluatedReportCoverage) -> list[str]:
    """The changed-lines cell of a report or group row; no cell when the selected metric has none."""
    return [_changed_lines_cell(_changed_lines_of(coverage))] if _changed_lines_enabled() else []


def _file_changed_lines_cells(coverage: EvaluatedReportCoverage, file_key: str) -> list[str]:
    """The changed-lines cell of one changed file; a dash for a file that is excluded or has no weight."""
    if not _changed_lines_enabled():
        return []
    return [_changed_lines_cell(coverage.changed_lines.files.get(file_key))]


def _run_url(server_url: str, repository: str) -> str:
    """Return the URL of this workflow run, or '' when the run id or the repository is unknown."""
    run_id = ActionInputs.get_run_id()
    if not run_id or not repository:
        return ""
    return f"{server_url}/{repository}/actions/runs/{run_id}"


def _metadata_footer(server_url: str, repository: str) -> str:
    """Build the metadata footer appended to every report body.

    The "Generated by" line is always rendered, so the footer is never empty.
    """
    run_id = ActionInputs.get_run_id()
    event = ActionInputs.get_event_name()
    action_ref = ActionInputs.get_action_ref()

    lines = ["---"]
    run_parts: list[str] = []
    if run_id:
        url = _run_url(server_url, repository)
        run_parts.append(f"Run [{run_id}]({url})" if url else f"Run `{run_id}`")
    if event:
        run_parts.append(f"Event: `{event}`")
    if run_parts:
        lines.append("*" + " · ".join(run_parts) + "*")

    generated_by = f"Generated by [{ACTION_REPOSITORY}]({ACTION_REPOSITORY_URL})"
    if action_ref:
        generated_by += f" `@{action_ref}`"
    lines.append(f"*{generated_by}*")
    return "\n".join(lines)


def all_filtered_summary_body() -> str:
    """Build the job summary for a run in which skip-unchanged removed every report: title, message, footer."""
    footer = _metadata_footer(get_server_url(), ActionInputs.get_repository())
    return f"**{ActionInputs.get_title()}**\n\n{ALL_FILTERED_MESSAGE}\n\n{footer}"


class PRCommentGenerator:
    """
    A class that represents the PR Comment Generator.
    """

    def __init__(
        self,
        gh: GitHub,
        evaluator: CoverageEvaluator,
        bs_evaluator: Optional[CoverageEvaluator],
        pr_number: int,
        skip_report_names: frozenset[str] = frozenset(),
        ungrouped_reports: list[str] | None = None,
        baseline_unverified: bool = False,
    ):
        self.gh: GitHub = gh
        self.evaluator: CoverageEvaluator = evaluator
        self.bs_evaluator: Optional[CoverageEvaluator] = bs_evaluator
        self.pr_number: int = pr_number
        self.skip_report_names: frozenset[str] = skip_report_names
        self.ungrouped_reports: list[str] = ungrouped_reports or []
        self.baseline_unverified: bool = baseline_unverified
        # The commit SHA the uncovered-line links point at; run() replaces it with the built commit's lookup when the
        # changed lines come from it.
        self.link_sha: Callable[[], Optional[str]] = lambda: ActionInputs.get_head_sha(gh, pr_number)
        # Whether the run has no changed lines because of the built commit; set by run()
        self.changed_lines_skipped: bool = False
        self.github_repository: str = ActionInputs.get_repository()
        self.github_server_url: str = get_server_url()
        # Set by generate(): whether the report reached the job summary, and the warning for the caller to print
        # when it did not (None when nothing needs printing).
        self.summary_written: bool = False
        self.summary_warning: str | None = None

    @cached_property
    def _blob_base(self) -> Optional[str]:
        """
        The blob URL prefix of the commit the changed lines were computed on, None when that commit is unknown.

        Resolved on first use, so a run with no uncovered line to link makes no API call, and the result (and
        the warning for an unknown head) is shared by the comment and the job summary.
        """
        sha = self.link_sha()
        return None if sha is None else f"{self.github_server_url}/{self.github_repository}/blob/{sha}"

    def _file_uncovered_lines_cells(self, coverage: EvaluatedReportCoverage, file_key: str) -> list[str]:
        """The uncovered-lines cell of one changed file; a dash when it is not measurable, no cell for other metrics."""
        if not _changed_lines_enabled():
            return []
        if file_key not in coverage.changed_lines.files:
            return [_NOT_MEASURED]
        entry = coverage.changed_lines.uncovered.get(file_key)
        return [uncovered_lines_cell(entry, self._blob_base if entry is not None else None)]

    def generate(self) -> bool:
        """
        Write the report to the job summary and/or the PR comment, as report-target selects. Summary comes first.

        @return: True when no comment operation failed (also when there is nothing to do, and for 'summary'), False
            when the comments could not be read or a comment request failed. Nothing is printed: see summary_warning.
        """
        comment_level = ActionInputs.get_comment_level()
        update_comment = ActionInputs.get_update_comment()
        report_target = ActionInputs.get_report_target()

        title, parts = self._get_comment_content(comment_level)
        if report_target != ReportTargetEnum.COMMENT:
            self.summary_written = self._write_summary(comment_level, parts)
        # The summary target never reads or changes a comment, so it stops here.
        if report_target == ReportTargetEnum.SUMMARY:
            logger.info("%s", SUMMARY_NO_COMMENT_INFO)
            return True

        # No comment operation is needed in this mode, so skip the API read call entirely.
        if comment_level == CommentLevelEnum.NONE and not update_comment:
            return True

        pr_body = title if comment_level == CommentLevelEnum.NONE else self._comment_body(parts)

        # Without update-comment each run appends a new comment, so the existing comments are not read.
        if not update_comment:
            return self.gh.add_comment(self.pr_number, pr_body)

        return self._change_comment(title, pr_body, comment_level)

    def _change_comment(self, title: str, pr_body: str, comment_level: str) -> bool:
        """Add, update or (at comment-level none) delete the PR comment that starts with the title."""
        # Get all comments on the pull request
        comments = self.gh.get_comments(self.pr_number)
        if comments is None:
            logger.error("Could not read PR comments; skipping PR comment changes.")
            return False

        # Check for existing comment with the same title
        existing_comment = None
        for comment in comments:
            if len(title) > 0 and comment["body"].startswith(title):  # Detects if it starts with the title
                existing_comment = comment
                break

        if comment_level == CommentLevelEnum.NONE:
            if existing_comment:
                return self.gh.delete_comment(existing_comment["id"])
            return True

        if existing_comment:
            return self.gh.update_comment(existing_comment["id"], pr_body)
        return self.gh.add_comment(self.pr_number, pr_body)

    def _write_summary(self, comment_level: str, parts: ReportParts) -> bool:
        """Append the report to the job summary, cut only at its own limit. Returns True when it was written."""
        if comment_level == CommentLevelEnum.NONE:
            return False
        body = fit_to_limit(parts, summary_rules(_run_url(self.github_server_url, self.github_repository)))
        self.summary_warning = write_job_summary(ActionInputs.get_report_target(), body)
        return self.summary_warning is None

    def _comment_body(self, parts: ReportParts) -> str:
        """Return the PR comment body, whose note names the job summary only when the summary holds the report."""
        return fit_to_limit(
            parts, comment_rules(self.summary_written, _run_url(self.github_server_url, self.github_repository))
        )

    def _get_comment_content(self, comment_level: str) -> tuple[str, ReportParts]:
        """Build the title and the parts of the report for the selected comment level."""
        title = f"**{ActionInputs.get_title()}**"

        if comment_level == CommentLevelEnum.NONE:
            return title, ReportParts(title, [], "")

        p = ActionInputs.get_pass_symbol()
        f = ActionInputs.get_fail_symbol()

        head = f"{title}\n\n{self.get_basic_table_for_all(p, f)}"
        if self.baseline_unverified and self._has_baseline_data():
            head += f"\n\n{UNVERIFIED_BASELINE_NOTE}"
        detail_sections: list[str] = []
        excluded_note = ""

        if comment_level != CommentLevelEnum.MINIMAL:
            filtered_groups = self.evaluator.evaluated_groups_coverage
            filtered_reports = {
                k: v for k, v in self.evaluator.evaluated_reports_coverage.items() if k not in self.skip_report_names
            }
            if self.skip_report_names:
                visible_group_names: frozenset[str] = frozenset(
                    v.group_name
                    for k, v in self.evaluator.evaluated_reports_coverage.items()
                    if k not in self.skip_report_names
                )
                filtered_groups = {k: v for k, v in filtered_groups.items() if k in visible_group_names}

            # 'no-decrease' drops are found on the rows that survive skip-unchanged, before the zero-weight filter.
            dropped_groups = self._dropped_row_keys(filtered_groups, is_group=True)
            dropped_reports = self._dropped_row_keys(filtered_reports, is_group=False)

            # Hide reports and groups whose changed files all have zero metric weight or are not measured, unless they
            # fail a threshold or dropped against the baseline: a failing row must not vanish from the comment.
            filtered_reports = self._keep_zero_weight_rows_that_fail(filtered_reports, dropped_reports)
            filtered_groups = self._keep_zero_weight_rows_that_fail(filtered_groups, dropped_groups)

            if comment_level != CommentLevelEnum.FULL:
                filtered_groups = self._filter_evaluated_coverage_rows(filtered_groups, comment_level, dropped_groups)
                filtered_reports = self._filter_evaluated_coverage_rows(
                    filtered_reports, comment_level, dropped_reports
                )

            groups_table = self.get_groups_table(p, f, filtered_groups)
            if groups_table:
                detail_sections.append(groups_table)

            reports_table = self.get_reports_table(p, f, filtered_reports)
            if reports_table:
                detail_sections.append(reports_table)

            changed_files_table = self._get_changed_files_table(p, f, filtered_reports, comment_level)
            if changed_files_table:
                detail_sections.append(changed_files_table)
            excluded_note = self._excluded_files_note(filtered_reports)

            if not detail_sections and comment_level != CommentLevelEnum.FULL:
                head += "\n\nNo rows match the selected comment level."

        sections = [split_table(section) for section in detail_sections]
        if excluded_note:
            sections.append(split_excluded(excluded_note))
        ungrouped_warning = self._get_ungrouped_reports_warning()
        if ungrouped_warning:
            sections.append(split_ungrouped(ungrouped_warning))

        return title, ReportParts(head, sections, _metadata_footer(self.github_server_url, self.github_repository))

    def _excluded_files_note(self, reports: dict[str, EvaluatedReportCoverage]) -> str:
        """The note naming the changed files of the shown reports that are left out of the changed-lines coverage."""
        if not _changed_lines_enabled():
            return ""
        paths = sorted({key for report in reports.values() for key in report.changed_lines.excluded})
        if not paths:
            return ""
        return excluded_files_note([_single_line(path) for path in paths], self.changed_lines_skipped)

    def _get_ungrouped_reports_warning(self) -> str:
        """Build a warning section for reports not assigned to any group.

        Returns empty string if no ungrouped reports.
        """
        if not self.ungrouped_reports:
            return ""

        count = len(self.ungrouped_reports)
        report_list = "\n".join(f"- {code_span(_single_line(report))}" for report in self.ungrouped_reports)

        warning_content = (
            f"<details><summary>⚠️ Warning: {count} report{'s' if count > 1 else ''} "
            f"not assigned to any group</summary>\n\n"
            f"The following reports were found but not matched by configured groups and are only "
            f"included in **global overall** coverage:\n"
            f"{report_list}\n\n"
            f"**Hint:** Review your group path patterns or set `global-overall-scope: groups-only` "
            f"to exclude ungrouped reports.\n\n"
            f"</details>"
        )
        return warning_content

    def _keep_zero_weight_rows_that_fail(
        self, evaluated_coverages: dict[str, EvaluatedReportCoverage], dropped_keys: frozenset[str]
    ) -> dict[str, EvaluatedReportCoverage]:
        """Hide rows whose changed files all have zero metric weight or are not measured, unless failing or dropped."""
        return {
            key: coverage
            for key, coverage in evaluated_coverages.items()
            if not coverage.had_changed_files_before_filtering
            or key in dropped_keys
            or self._is_failing_coverage(coverage)
        }

    def _dropped_row_keys(
        self, evaluated_coverages: dict[str, EvaluatedReportCoverage], is_group: bool
    ) -> frozenset[str]:
        """Return the keys of the rows that dropped against the baseline under 'no-decrease'.

        Empty unless 'no-decrease' is selected, so the max-decrease input is only read then. A row without a matching
        baseline is not dropped.
        """
        if self.baseline_unverified or FailOnThresholdEnum.NO_DECREASE not in ActionInputs.get_fail_on_threshold():
            return frozenset()

        max_decrease = ActionInputs.get_max_decrease()
        baseline = self._baseline()
        dropped = baseline.group_dropped if is_group else baseline.report_dropped
        return frozenset(key for key, coverage in evaluated_coverages.items() if dropped(coverage, max_decrease))

    def _filter_evaluated_coverage_rows(
        self,
        evaluated_coverages: dict[str, EvaluatedReportCoverage],
        comment_level: str,
        dropped_keys: frozenset[str],
    ) -> dict[str, EvaluatedReportCoverage]:
        """Filter group or report rows according to the selected comment level; `dropped_keys` are failing rows."""
        return {
            key: coverage
            for key, coverage in evaluated_coverages.items()
            if self._should_include_coverage_row(coverage, comment_level, key in dropped_keys)
        }

    def _should_include_coverage_row(
        self, coverage: EvaluatedReportCoverage, comment_level: str, dropped: bool
    ) -> bool:
        """Return whether one evaluated group or report row should be rendered.

        A row is failing when a fixed threshold fails or, under 'no-decrease', when it dropped against the baseline.
        """
        if comment_level == CommentLevelEnum.FULL:
            return True

        has_changed_files = self._has_changed_files(coverage)
        is_failing = dropped or self._is_failing_coverage(coverage)

        if comment_level == CommentLevelEnum.CHANGED:
            return has_changed_files

        if comment_level == CommentLevelEnum.FAILED:
            return is_failing

        if comment_level == CommentLevelEnum.FAILED_OR_CHANGED:
            return has_changed_files or is_failing

        return False

    def _has_changed_files(self, coverage: EvaluatedReportCoverage) -> bool:
        """Return whether a coverage row represents at least one changed file.

        A row whose changed files all have zero weight for the selected metric still had changed files.
        """
        if coverage.changed_files_coverage_reached or coverage.had_changed_files_before_filtering:
            return True

        return (coverage.avg_changed_files_coverage.covered + coverage.avg_changed_files_coverage.missed) > 0

    def _is_failing_coverage(self, coverage: EvaluatedReportCoverage) -> bool:
        """Return whether any threshold represented by the coverage row is failing."""
        return (
            not coverage.overall_passed
            or not coverage.avg_changed_files_passed
            or any(not passed for passed in coverage.changed_files_passed.values())
        )

    def _baseline(self) -> BaselineComparison:
        """Return the baseline comparison of the current evaluators, built per call as tests replace them."""
        return BaselineComparison(self.evaluator, self.bs_evaluator)

    def _has_baseline_data(self) -> bool:
        """Return whether baseline evaluator data is available for diff columns."""
        return self._baseline().has_baseline_data()

    def get_basic_table_for_all(self, p: str, f: str) -> str:
        """Render the global summary table, with baseline deltas when available."""
        overall = SummaryRow(
            self.evaluator.total_coverage_overall,
            self.evaluator.total_coverage_overall_passed,
            ActionInputs.get_global_overall_threshold(),
        )
        changed_files = SummaryRow(
            self.evaluator.total_coverage_changed_files,
            self.evaluator.total_coverage_changed_files_passed,
            ActionInputs.get_global_changed_files_average_threshold(),
        )
        if not self._has_baseline_data():
            return self.get_basic_table(p, f, ActionInputs.get_metric(), overall, changed_files)

        # With baseline data but no matched report the Δ column still shows, as 0.0%.
        diff_o, diff_ch = _diffs_or_zero(self._baseline().global_delta())
        return self._render_basic_table_with_delta(
            p, f, ActionInputs.get_metric(), overall, changed_files, diff_o, diff_ch
        )

    # Full example of the table
    # | Metric (instruction) | Coverage | Threshold | Δ Coverage | Status |
    # |----------------------|----------|-----------|------------|--------|
    # | **Overall**          | 85.2%    | 80%       | +1,3%      | ✅      |
    # | **Changed Files**    | 78.4%    | 80%       | 0.3%       | ❌      |

    def _changed_lines_basic_row(self, p: str, f: str, with_delta: bool) -> str:
        """
        The global changed-lines row. The threshold and status are shown only when changed-lines-threshold is set and
        the value is measurable; otherwise they are dashes. The delta is always a dash. Empty when unsupported.
        """
        if not _changed_lines_enabled():
            return ""
        value = self.evaluator.total_coverage_changed_lines()
        threshold = ActionInputs.get_changed_lines_threshold()
        passed = changed_lines_passed(value, threshold)
        threshold_cell = _NOT_MEASURED if passed is None else f"{threshold}%"
        status_cell = _NOT_MEASURED if passed is None else (p if passed else f)
        if with_delta:
            cells = ["**Changed Lines**", _changed_lines_cell(value), threshold_cell, _NOT_MEASURED, status_cell]
        else:
            cells = ["**Changed Lines**", _changed_lines_cell(value), threshold_cell, status_cell]
        return f"\n| {' | '.join(cells)} |"

    def get_basic_table(self, p: str, f: str, metric: str, overall: SummaryRow, changed_files: SummaryRow) -> str:
        """Render the global summary table without baseline deltas."""
        return (
            dedent("""
            | Metric ({}) | Coverage | Threshold | Status |
            |----------------------|----------|-----------|--------|
            | **Overall**       | {}% | {}% | {} |
            | **Changed Files** | {}% | {}% | {} |
        """)
            .strip()
            .format(
                metric,
                overall.reached,
                overall.threshold,
                p if overall.passed else f,
                changed_files.reached,
                changed_files.threshold,
                p if changed_files.passed else f,
            )
            + self._changed_lines_basic_row(p, f, with_delta=False)
        )

    def get_basic_table_with_baseline(
        self,
        p: str,
        f: str,
        metric: str,
        overall: SummaryRow,
        changed_files: SummaryRow,
        bs_overall_reached: float,
        bs_changed_files_reached: float,
    ) -> str:
        """Render the global summary table with baseline delta columns."""
        return self._render_basic_table_with_delta(
            p,
            f,
            metric,
            overall,
            changed_files,
            overall.reached - bs_overall_reached,
            changed_files.reached - bs_changed_files_reached,
        )

    def _render_basic_table_with_delta(
        self,
        p: str,
        f: str,
        metric: str,
        overall: SummaryRow,
        changed_files: SummaryRow,
        diff_o: float,
        diff_ch: float,
    ) -> str:
        """Render the global summary table given pre-computed deltas."""
        return (
            dedent("""
            | Metric ({}) | Coverage | Threshold | Δ Coverage | Status |
            |-------------------|-----|-----|-----|----|
            | **Overall**       | {}% | {}% | {}{}% | {} |
            | **Changed Files** | {}% | {}% | {}{}% | {} |
        """)
            .strip()
            .format(
                metric,
                overall.reached,
                overall.threshold,
                "+" if diff_o > 0.001 else "",
                round(diff_o, 2),
                p if overall.passed else f,
                changed_files.reached,
                changed_files.threshold,
                "+" if diff_ch > 0.001 else "",
                round(diff_ch, 2),
                p if changed_files.passed else f,
            )
            + self._changed_lines_basic_row(p, f, with_delta=True)
        )

    def get_groups_table(
        self,
        p: str,
        f: str,
        evaluated_groups_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None,
    ) -> str:
        """Render the groups table for the provided evaluated group rows."""
        if evaluated_groups_coverage is None:
            evaluated_groups_coverage = self.evaluator.evaluated_groups_coverage

        if not evaluated_groups_coverage:
            return ""

        rows = sorted(evaluated_groups_coverage.items())
        delta_cell = self._group_delta_cell if self._has_baseline_data() else None
        return self._coverage_table(p, f, "Group", "-------", rows, delta_cell)

    def _group_delta_cell(self, evaluated_group: EvaluatedReportCoverage) -> str:
        """The (overall, changed files) Δ of a group row, rounded before the sign is chosen."""
        diff_o, diff_ch = self.calculate_baseline_group_diffs(evaluated_group)
        diff_o = round(diff_o, 2)
        diff_ch = round(diff_ch, 2)
        return f"{'+' if diff_o > 0.001 else ''}{diff_o}% / {'+' if diff_ch > 0.001 else ''}{diff_ch}%"

    def get_reports_table(
        self,
        p: str,
        f: str,
        evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None,
    ) -> str:
        """Render the reports table for the provided evaluated report rows."""
        if not self._has_baseline_data():
            return self._generate_reports_table_without_baseline(p, f, evaluated_reports_coverage)

        return self._generate_reports_table_with_baseline(p, f, evaluated_reports_coverage)

    def _generate_reports_table_without_baseline(
        self,
        p: str,
        f: str,
        evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None,
    ) -> str:
        return self._reports_rows_table(p, f, evaluated_reports_coverage, None)

    def _generate_reports_table_with_baseline(
        self,
        p: str,
        f: str,
        evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None,
    ) -> str:
        return self._reports_rows_table(p, f, evaluated_reports_coverage, self._report_delta_cell)

    def _reports_rows_table(
        self,
        p: str,
        f: str,
        evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]],
        delta_cell: Optional[Callable[[EvaluatedReportCoverage], str]],
    ) -> str:
        if evaluated_reports_coverage is None:
            evaluated_reports_coverage = self.evaluator.evaluated_reports_coverage

        if not evaluated_reports_coverage:
            return ""

        rows = [
            (evaluated_reports_coverage[key].name, evaluated_reports_coverage[key])
            for key in self._sorted_report_keys(evaluated_reports_coverage)
        ]
        return self._coverage_table(p, f, "Report", "--------", rows, delta_cell)

    def _report_delta_cell(self, evaluated_report: EvaluatedReportCoverage) -> str:
        """The (overall, changed files) Δ of a report row; the sign is chosen before rounding."""
        diff_o, diff_ch = self._calculate_baseline_report_diffs(evaluated_report)
        return (
            f"{'+' if diff_o > 0.001 else ''}{round(diff_o, 2)}%"
            f" / {'+' if diff_ch > 0.001 else ''}{round(diff_ch, 2)}%"
        )

    def _coverage_table(
        self,
        p: str,
        f: str,
        first_header: str,
        first_separator: str,
        rows: list[tuple[str, EvaluatedReportCoverage]],
        delta_cell: Optional[Callable[[EvaluatedReportCoverage], str]],
    ) -> str:
        """Render a groups or reports table: one row per (name, evaluated coverage), Δ column when delta_cell is set."""
        changed_lines_header = ["Changed lines"] if _changed_lines_enabled() else []
        changed_lines_separator = ["-----------"] if _changed_lines_enabled() else []
        if delta_cell is None:
            header = [first_header, "Coverage (O/Ch)", *changed_lines_header, "Threshold (O/Ch)", "Status (O/Ch)"]
            separator = [first_separator, "----------", *changed_lines_separator, "-----------", "--------"]
        else:
            header = [
                first_header,
                "Coverage (O/Ch)",
                *changed_lines_header,
                "Threshold (O/Ch)",
                "Δ Coverage (O/Ch)",
                "Status (O/Ch)",
            ]
            separator = [
                first_separator,
                "----------",
                *changed_lines_separator,
                "-----------",
                "------------",
                "--------",
            ]
        s = _table(header, separator)
        for name, ev in rows:
            cov = f"{ev.overall_coverage_reached}% / {ev.avg_changed_files_coverage_reached}%"
            thres = f"{ev.thresholds.overall}% / {ev.thresholds.changed_files}%"
            status = f"{p if ev.overall_passed else f}/{p if ev.avg_changed_files_passed else f}"
            cells = [cov, *_changed_lines_cells(ev), thres]
            if delta_cell is not None:
                cells.append(delta_cell(ev))
            s += f"\n| {_name_cell(name)} | {' | '.join(cells)} | {status} |"
        return s

    def _sorted_report_keys(self, evaluated_reports_coverage: dict[str, EvaluatedReportCoverage]) -> list[str]:
        """Return report keys sorted by configured group order, then by display name."""
        group_order = self.evaluator.report_group_order
        if not group_order:
            return sorted(
                list(evaluated_reports_coverage.keys()),
                key=lambda k: evaluated_reports_coverage[k].name,
            )

        group_index: dict[str, int] = {name: idx for idx, name in enumerate(group_order)}
        fallback_index = len(group_index)

        return sorted(
            list(evaluated_reports_coverage.keys()),
            key=lambda k: (
                group_index.get(evaluated_reports_coverage[k].group_name, fallback_index),
                evaluated_reports_coverage[k].name,
            ),
        )

    def calculate_baseline_group_diffs(self, evaluated_coverage: EvaluatedReportCoverage) -> tuple[float, float]:
        """Return the (overall, changed files) Δ of one rendered group row, (0.0, 0.0) without a matched baseline."""
        return _diffs_or_zero(self._baseline().group_delta(evaluated_coverage))

    def _calculate_baseline_report_diffs(self, evaluated_coverage: EvaluatedReportCoverage) -> tuple[float, float]:
        """Return the (overall, changed files) Δ of one rendered report row, (0.0, 0.0) without a matched baseline."""
        return _diffs_or_zero(self._baseline().report_delta(evaluated_coverage))

    # Full example of the table
    # | File Path                                      | Coverage | Threshold | Δ Coverage | Status |
    # |------------------------------------------------|----------|-----------|------------|--------|
    # | `src/main/java/com/example/File1.java`         | 90.1%    | 80%       | +0.3%      | ✅      |
    # | `src/main/java/com/example/File2.java`         | 70.5%    | 80%       | -1.0%      | ❌      |
    # | `src/main/java/com/example/File3.java`         | 82.1%    | 80%       | +2.7%      | ✅      |

    def generate_changed_files_table_without_baseline(
        self, p: str, f: str, evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None
    ) -> str:
        """
        Generate a table with changed files without baseline. The table contains the files from all reports.
        """
        changed_lines_header = ["Changed lines", UNCOVERED_LINES_HEADER] if _changed_lines_enabled() else []
        changed_lines_separator = ["-----------", "--------------"] if _changed_lines_enabled() else []
        s = _table(
            ["File Path", "Coverage", *changed_lines_header, "Threshold", "Status"],
            ["-----------", "----------", *changed_lines_separator, "-----------", "--------"],
        )

        if evaluated_reports_coverage is None:
            evaluated_reports_coverage = self.evaluator.evaluated_reports_coverage

        lines = []
        for ecr_key in evaluated_reports_coverage.keys():
            ecr = evaluated_reports_coverage[ecr_key]
            for file_key in ecr.changed_files_coverage_reached.keys():
                filename = _escape_md_link_text(os.path.basename(file_key))
                file_hash = hashlib.sha256(file_key.encode("utf-8")).hexdigest()
                file_as_link_to_diff = (
                    f"{self.github_server_url}/{self.github_repository}/pull/{self.pr_number}/files#diff-{file_hash}"
                )
                cells = [
                    f"{ecr.changed_files_coverage_reached[file_key]}%",
                    *_file_changed_lines_cells(ecr, file_key),
                    *self._file_uncovered_lines_cells(ecr, file_key),
                    f"{ecr.thresholds.per_changed_file}%",
                    p if ecr.changed_files_passed[file_key] else f,
                ]
                lines.append(f"\n| [{filename}]({file_as_link_to_diff}) | {' | '.join(cells)} |")

        if len(lines) > 0:
            lines.sort()
            s += "".join(lines)
        else:
            s += "\n\nNo changed file in reports."

        return s

    def _get_changed_files_table(
        self,
        p: str,
        f: str,
        evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None,
        comment_level: str = CommentLevelEnum.FULL,
    ) -> str:
        """Render the changed-files table after applying any file-level filters."""
        if evaluated_reports_coverage is None:
            evaluated_reports_coverage = self.evaluator.evaluated_reports_coverage

        if not evaluated_reports_coverage:
            return ""

        if comment_level == CommentLevelEnum.FAILED:
            evaluated_reports_coverage = self._filter_reports_for_failed_files(evaluated_reports_coverage)

        if not self._has_baseline_data():
            return self.generate_changed_files_table_without_baseline(p, f, evaluated_reports_coverage)

        return self.generate_changed_files_table_with_baseline(p, f, evaluated_reports_coverage)

    def _filter_reports_for_failed_files(
        self,
        evaluated_reports_coverage: dict[str, EvaluatedReportCoverage],
    ) -> dict[str, EvaluatedReportCoverage]:
        """Keep only failing changed-file rows while preserving report metadata."""
        filtered_reports: dict[str, EvaluatedReportCoverage] = {}
        for key, coverage in evaluated_reports_coverage.items():
            failed_files = {
                file_path: score
                for file_path, score in coverage.changed_files_coverage_reached.items()
                if not coverage.changed_files_passed.get(file_path, True)
            }
            if not failed_files:
                continue

            filtered_coverage = coverage.clone()
            filtered_coverage.changed_files_coverage_reached = failed_files
            filtered_coverage.changed_files_passed = {
                file_path: coverage.changed_files_passed[file_path] for file_path in failed_files
            }
            filtered_reports[key] = filtered_coverage

        return filtered_reports

    def generate_changed_files_table_with_baseline(
        self, p: str, f: str, evaluated_reports_coverage: Optional[dict[str, EvaluatedReportCoverage]] = None
    ) -> str:
        """Generate a changed-files table that includes baseline deltas."""
        changed_lines_header = ["Changed lines", UNCOVERED_LINES_HEADER] if _changed_lines_enabled() else []
        changed_lines_separator = ["-----------", "--------------"] if _changed_lines_enabled() else []
        s = _table(
            ["File Path", "Coverage", *changed_lines_header, "Threshold", "Δ Coverage", "Status"],
            ["-----------", "----------", *changed_lines_separator, "-----------", "------------", "--------"],
        )

        if evaluated_reports_coverage is None:
            evaluated_reports_coverage = self.evaluator.evaluated_reports_coverage

        baseline = self._baseline()
        lines = []
        for ecr_key in evaluated_reports_coverage.keys():
            curr_erc = evaluated_reports_coverage[ecr_key]
            bs_erc = baseline.find_baseline_report(curr_erc)
            for file_key in curr_erc.changed_files_coverage_reached.keys():
                filename = _escape_md_link_text(os.path.basename(file_key))
                file_hash = hashlib.sha256(file_key.encode("utf-8")).hexdigest()
                file_as_link_to_diff = (
                    f"{self.github_server_url}/{self.github_repository}/pull/{self.pr_number}/files#diff-{file_hash}"
                )

                if bs_erc is None or file_key not in bs_erc.changed_files_coverage_reached:
                    diff = 0.0
                else:
                    diff = (
                        curr_erc.changed_files_coverage_reached[file_key]
                        - bs_erc.changed_files_coverage_reached[file_key]
                    )

                cells = [
                    f"{curr_erc.changed_files_coverage_reached[file_key]}%",
                    *_file_changed_lines_cells(curr_erc, file_key),
                    *self._file_uncovered_lines_cells(curr_erc, file_key),
                    f"{curr_erc.thresholds.per_changed_file}%",
                    f"{'+' if diff > 0.001 else ''}{round(diff, 2)}%",
                    p if curr_erc.changed_files_passed[file_key] else f,
                ]
                lines.append(f"\n| [{filename}]({file_as_link_to_diff}) | {' | '.join(cells)} |")

        if len(lines) > 0:
            lines.sort()
            s += "".join(lines)
        else:
            s += "\n\nNo changed file in reports."

        return s
