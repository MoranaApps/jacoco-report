"""
The uncovered-lines cell of the changed-files table: the changed lines of a file that lack coverage, as ranges.
"""

from typing import Optional
from urllib.parse import quote

from jacoco_report.model.changed_lines_coverage import UncoveredLines

UNCOVERED_LINES_HEADER = "Uncovered lines"
# Ranges listed per file; the rest are counted as "+N more".
MAX_RANGES_PER_FILE = 10


def _range_text(first: int, last: int) -> str:
    """The visible text of a range: L10–L14, or L31 for one line."""
    return f"L{first}" if first == last else f"L{first}–L{last}"


def _range_anchor(first: int, last: int) -> str:
    """The URL fragment of a range: #L10-L14, or #L31 for one line."""
    return f"#L{first}" if first == last else f"#L{first}-L{last}"


def uncovered_lines_cell(entry: Optional[UncoveredLines], blob_base: Optional[str]) -> str:
    """
    Renders the uncovered changed lines of one file as a table cell.

    Each range links to the file at the head commit when blob_base is set, otherwise it is plain text. The
    path is percent-encoded, so a file name cannot break the link or the table row.

    Parameters:
        entry (Optional[UncoveredLines]): The file's uncovered ranges, None when it has none
        blob_base (Optional[str]): "{server}/{repo}/blob/{head_sha}", or None when the head commit is unknown

    Returns:
        str: The cell text, "" when there is nothing uncovered
    """
    if entry is None or not entry.ranges:
        return ""
    quoted_path = quote(entry.path, safe="/")
    parts: list[str] = []
    for first, last in entry.ranges[:MAX_RANGES_PER_FILE]:
        text = _range_text(first, last)
        if blob_base is None:
            parts.append(text)
        else:
            parts.append(f"[{text}]({blob_base}/{quoted_path}{_range_anchor(first, last)})")
    hidden = len(entry.ranges) - MAX_RANGES_PER_FILE
    if hidden > 0:
        parts.append(f"+{hidden} more")
    return ", ".join(parts)
