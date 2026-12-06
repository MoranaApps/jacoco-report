import pytest

from jacoco_report.generator.uncovered_lines import uncovered_lines_cell
from jacoco_report.model.changed_lines_coverage import UncoveredLines

_BLOB = "https://github.com/owner/repo/blob/" + "a" * 40


def _entry(path: str, *ranges: tuple[int, int]) -> UncoveredLines:
    return UncoveredLines(path=path, ranges=tuple(ranges))


def test_ranges_are_listed_with_links_to_the_head_commit():
    entry = _entry("src/A.java", (10, 14), (31, 31))

    assert uncovered_lines_cell(entry, _BLOB) == (
        f"[L10–L14]({_BLOB}/src/A.java#L10-L14), [L31]({_BLOB}/src/A.java#L31)"
    )


def test_ranges_are_plain_text_without_a_blob_base():
    assert uncovered_lines_cell(_entry("src/A.java", (10, 14), (31, 31)), None) == "L10–L14, L31"


def test_links_use_the_given_server_base_for_github_enterprise():
    ghes_blob = "https://ghes.example.com/owner/repo/blob/" + "b" * 40

    assert uncovered_lines_cell(_entry("A.java", (7, 7)), ghes_blob) == f"[L7]({ghes_blob}/A.java#L7)"


def test_at_most_ten_ranges_are_shown_without_a_suffix():
    entry = _entry("A.java", *[(number, number) for number in range(1, 11)])

    cell = uncovered_lines_cell(entry, None)

    assert cell == "L1, L2, L3, L4, L5, L6, L7, L8, L9, L10"
    assert "more" not in cell


def test_an_eleventh_range_is_counted_as_more():
    entry = _entry("A.java", *[(number, number) for number in range(1, 12)])

    cell = uncovered_lines_cell(entry, _BLOB)

    assert cell.endswith(", +1 more")
    assert cell.count("](") == 10
    assert cell.split(", +1 more")[0].endswith(f"[L10]({_BLOB}/A.java#L10)")


def test_hidden_ranges_are_counted_in_the_suffix():
    entry = _entry("A.java", *[(number, number) for number in range(1, 26)])

    assert uncovered_lines_cell(entry, None).endswith(", +15 more")


@pytest.mark.parametrize(
    ("path", "encoded"),
    [
        ("src/a b#c?d(e)|f.java", "src/a%20b%23c%3Fd%28e%29%7Cf.java"),
        ("src/Ü.java", "src/%C3%9C.java"),
    ],
)
def test_path_is_percent_encoded_so_the_link_and_row_stay_intact(path, encoded):
    cell = uncovered_lines_cell(_entry(path, (3, 3)), _BLOB)

    assert cell == f"[L3]({_BLOB}/{encoded}#L3)"
    assert "|" not in cell
    assert "\n" not in cell


def test_no_entry_gives_an_empty_cell():
    assert uncovered_lines_cell(None, _BLOB) == ""


def test_entry_without_ranges_gives_an_empty_cell():
    assert uncovered_lines_cell(_entry("A.java"), _BLOB) == ""
