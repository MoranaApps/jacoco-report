"""
Reads the commit a checkout holds, from its `.git` files, without running git.
"""

import logging
import os
import re
from typing import Optional

from jacoco_report.utils.constants import COMMIT_SHA_REGEX

logger = logging.getLogger(__name__)

_COMMIT_SHA_PATTERN = re.compile(COMMIT_SHA_REGEX)
# Reads are bounded: a HEAD or loose ref is one line; packed-refs grows with the repository's tags and branches
_MAX_HEAD_BYTES = 4096
_MAX_PACKED_REFS_BYTES = 16 * 1024 * 1024
_SYMBOLIC_PREFIX = "ref: "


def _read_bounded_text(path: str, limit: int) -> Optional[str]:
    """Reads a UTF-8 text file of at most limit bytes; None when missing, unreadable, larger or not UTF-8."""
    try:
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    except (OSError, ValueError):  # ValueError: a NUL character in the path, which comes from HEAD
        return None
    if len(data) > limit:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _checkout_root_of(report_dir: str, workspace: str) -> Optional[str]:
    """
    Walks up from a report's directory to the nearest directory holding `.git`, never above the workspace.

    Returns:
        Optional[str]: That directory, or None when there is none or its `.git` is not a directory (a worktree file).
    """
    current = report_dir
    while True:
        git_entry = os.path.join(current, ".git")
        if os.path.lexists(git_entry):
            return current if os.path.isdir(git_entry) else None
        if current == workspace:
            return None
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def _resolve_head(git_dir: str) -> Optional[str]:
    """Returns the commit SHA a `.git` directory's HEAD points to, from its files only."""
    head = _read_bounded_text(os.path.join(git_dir, "HEAD"), _MAX_HEAD_BYTES)
    if head is None:
        return None
    value = head.strip()
    if not value.startswith(_SYMBOLIC_PREFIX):
        return value.lower() if _COMMIT_SHA_PATTERN.fullmatch(value) else None

    ref = value[len(_SYMBOLIC_PREFIX) :].strip()
    if not ref.startswith("refs/") or ".." in ref:
        return None

    loose = _read_bounded_text(os.path.join(git_dir, *ref.split("/")), _MAX_HEAD_BYTES)
    if loose is not None:
        loose_value = loose.strip()
        return loose_value.lower() if _COMMIT_SHA_PATTERN.fullmatch(loose_value) else None

    packed = _read_bounded_text(os.path.join(git_dir, "packed-refs"), _MAX_PACKED_REFS_BYTES)
    if packed is None:
        return None
    for line in packed.splitlines():
        if line.startswith(("#", "^")):
            continue
        sha, _, name = line.partition(" ")
        if name == ref and _COMMIT_SHA_PATTERN.fullmatch(sha):
            return sha.lower()
    return None


def read_built_commit(report_paths: list[str], workspace: Optional[str]) -> Optional[str]:
    """
    Gets the commit the checkout holds, as the commit SHA its HEAD names.

    The checkouts are those holding the reports inside the workspace (the workspace root when none does). Reports
    outside the workspace are ignored. Nothing is executed: the values are read from the `.git` files.

    Parameters:
        report_paths (list[str]): The JaCoCo report files; relative paths are taken from the workspace.
        workspace (Optional[str]): The workspace root (GITHUB_WORKSPACE). None or empty returns None.

    Returns:
        Optional[str]: The full commit SHA, or None when it is unknown (no `.git` directory, unreadable or invalid
            HEAD, a missing ref, or checkouts that hold different commits).
    """
    if not workspace:
        return None
    root = os.path.realpath(workspace)

    checkout_roots: set[str] = set()
    for report_path in report_paths:
        report = os.path.realpath(os.path.join(root, report_path))
        if os.path.commonpath([root, report]) != root:
            continue
        checkout = _checkout_root_of(os.path.dirname(report), root)
        if checkout is None:
            return None
        checkout_roots.add(checkout)
    if not checkout_roots:
        checkout = _checkout_root_of(root, root)
        if checkout is None:
            return None
        checkout_roots.add(checkout)

    commits = {_resolve_head(os.path.join(checkout, ".git")) for checkout in checkout_roots}
    if len(commits) != 1 or None in commits:
        return None
    return commits.pop()
