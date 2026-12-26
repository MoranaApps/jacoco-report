"""
A module that contains the PullRequestFiles class.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class PullRequestFiles:
    """
    The files a pull request changes, as GitHub lists them.

    Attributes:
        filenames (list[str]): Every file in the pull request, removed files included, in GitHub's order.
        changed_lines (dict[str, Optional[frozenset[int]]]): Per file, the new-side line numbers the
            pull request adds or modifies. None means the lines are unknown (no patch from GitHub, or lines_skipped).
            Removed files are absent.
        lines_skipped (bool): Whether every file's lines are unknown because the built commit could not be matched to
            the pull request or read.
    """

    filenames: list[str] = field(default_factory=list)
    changed_lines: dict[str, Optional[frozenset[int]]] = field(default_factory=dict)
    lines_skipped: bool = False


@dataclass(frozen=True)
class BuiltCommit:
    """
    A commit read from the API, with the lines its files change against its first parent.

    Attributes:
        parents (tuple[str, ...]): The parent commit SHAs in GitHub's order (the first is the base of a merge commit).
        changed_lines (dict[str, Optional[frozenset[int]]]): Per file, the new-side line numbers the commit adds or
            modifies, with the same meaning as in PullRequestFiles. Removed files are absent.
    """

    parents: tuple[str, ...] = ()
    changed_lines: dict[str, Optional[frozenset[int]]] = field(default_factory=dict)
