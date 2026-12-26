"""
Takes the changed lines of a pull request from the commit that was built, so they match the JaCoCo line numbers.
"""

import logging
import os
from collections.abc import Callable
from functools import cache
from typing import Optional

from jacoco_report.action_inputs import ActionInputs
from jacoco_report.model.pull_request_files import BuiltCommit, PullRequestFiles
from jacoco_report.utils.checkout import read_built_commit
from jacoco_report.utils.constants import GITHUB_SHA, GITHUB_WORKSPACE
from jacoco_report.utils.gh_action import print_action_warning
from jacoco_report.utils.github import GitHub

logger = logging.getLogger(__name__)

HeadLookup = Callable[[], Optional[str]]


def head_lookup(gh: GitHub, pr_number: int) -> HeadLookup:
    """
    Gives the PR head SHA lookup, which asks the API (or the event payload) on the first call only.

    Parameters:
        gh (GitHub): The GitHub client.
        pr_number (int): The PR number resolved for the run.

    Returns:
        HeadLookup: A function returning the head SHA, or None when it is unknown.
    """

    @cache
    def head() -> Optional[str]:
        return ActionInputs.get_head_sha(gh, pr_number)

    return head


def _unknown_lines(pr_files: PullRequestFiles) -> PullRequestFiles:
    """The same files with every changed-lines value unknown, marked as skipped for the whole run."""
    return PullRequestFiles(
        filenames=pr_files.filenames, changed_lines=dict.fromkeys(pr_files.changed_lines), lines_skipped=True
    )


def _is_pr_merge(gh: GitHub, pr_number: int, built: str, commit: BuiltCommit, head_sha: str) -> bool:
    """
    Whether the built commit is the merge commit GitHub made for the pull request.

    The second parent alone is not enough: the head can also be merged into another branch, whose changes would then
    count as the PR's. GITHUB_SHA is the merge commit of the event's PR, so it is proof only when the run is for
    that PR. Otherwise the API names the PR's merge commit.
    """
    if len(commit.parents) != 2 or commit.parents[1].lower() != head_sha.lower():
        return False
    if built == os.getenv(GITHUB_SHA, "").lower() and gh.is_event_for_pr(pr_number):
        return True
    return built == (gh.get_pull_request_merge_sha(pr_number) or "").lower()


def align_with_built_commit(
    gh: GitHub,
    pr_number: int,
    pr_files: PullRequestFiles,
    report_paths: list[str],
    head: HeadLookup,
) -> tuple[PullRequestFiles, HeadLookup]:
    """
    Gives the changed lines of the commit the job built, and the commit the comment's links point at.

    The built commit is the checkout's HEAD (see read_built_commit). When it is the PR head, or the merge commit of
    the head whose changed lines equal the PR's, the PR's files are used unchanged. When the merge commit's lines
    differ (the base moved above the PR's changes), its lines are used and the links point at it. When the built
    commit cannot be proven to be the head or its merge, or its files cannot be read, the changed lines are unknown
    and one warning is printed. When the built commit or the head is unknown, the PR's lines and the head links are
    kept and a log line is written.

    Parameters:
        gh (GitHub): The GitHub client.
        pr_number (int): The PR number resolved for the run.
        pr_files (PullRequestFiles): The PR's changed files, from the pull request files API.
        report_paths (list[str]): The JaCoCo report files of the run.
        head (HeadLookup): The memoized PR head SHA lookup.

    Returns:
        tuple[PullRequestFiles, HeadLookup]: The changed files to evaluate, and the lookup of the commit SHA that the
            links point at.
    """
    built = read_built_commit(report_paths, os.getenv(GITHUB_WORKSPACE))
    if built is None:
        logger.warning(
            "The checked-out commit is unknown; changed lines assume the head of PR #%s was built.", pr_number
        )
        return pr_files, head

    head_sha = head()
    if head_sha is None:
        logger.warning("The head of PR #%s is unknown; changed lines assume it was built.", pr_number)
        return pr_files, head
    if built == head_sha.lower():
        return pr_files, head

    short = built[:7]
    commit = gh.get_commit(built)
    if commit is None:
        print_action_warning(
            f"Changed lines are not computed: the files of the checked-out commit {short} "
            "could not be read from GitHub."
        )
        return _unknown_lines(pr_files), head
    if not _is_pr_merge(gh, pr_number, built, commit, head_sha):
        print_action_warning(
            f"Changed lines are not computed: the checked-out commit {short} is neither the head of PR #{pr_number} "
            "nor its merge commit."
        )
        return _unknown_lines(pr_files), head

    merge_lines = {name: commit.changed_lines.get(name) for name in pr_files.changed_lines}
    if merge_lines == pr_files.changed_lines:
        return pr_files, head
    return PullRequestFiles(filenames=pr_files.filenames, changed_lines=merge_lines), lambda: built
