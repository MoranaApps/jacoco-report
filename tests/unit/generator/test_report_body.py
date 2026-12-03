import dataclasses
import logging

import pytest

from jacoco_report.generator.report_body import (
    EXCLUDED_LOG_HEADER,
    UNGROUPED_LOG_HEADER,
    ReportParts,
    comment_rules,
    excluded_files_note,
    fit_to_limit,
    split_excluded,
    split_ungrouped,
)


def test_excluded_files_note_names_each_file_as_an_item():
    note = excluded_files_note(["a/A.java", "b/B.java"])

    assert note.startswith("<details><summary>⚠️ Warning: 2 changed file(s) not in changed-lines coverage</summary>")
    assert "- `a/A.java`\n- `b/B.java`" in note
    assert note.endswith("</details>")


@pytest.mark.parametrize(
    "path, item",
    [
        ("a`[x](https://e)", "- ``a`[x](https://e)``"),
        ("a``b", "- ```a``b```"),
        ("`a`", "- `` `a` ``"),
    ],
)
def test_excluded_files_note_wraps_each_path_in_a_code_span_longer_than_its_backticks(path, item):
    note = excluded_files_note([path])

    assert f"\n{item}\n" in note


def test_split_excluded_keeps_the_frame_and_the_items_apart():
    section = split_excluded(excluded_files_note(["a", "b"]))

    assert section.log_header == EXCLUDED_LOG_HEADER
    assert section.rows == ["- `a`", "- `b`"]
    assert section.header[0].startswith("<details><summary>")
    assert section.trailing == ["", "</details>"]
    assert section.frame_kept is True


def test_split_ungrouped_still_names_its_own_log_header():
    section = split_ungrouped("<details>\n- `x.xml`\n</details>")

    assert section.log_header == UNGROUPED_LOG_HEADER
    assert section.rows == ["- `x.xml`"]


def test_cut_keeps_the_excluded_frame_and_logs_the_omitted_items(caplog):
    paths = [f"module/File{index}.java" for index in range(5)]
    note = excluded_files_note(paths)
    parts = ReportParts("head", [split_excluded(note)], "footer")
    rules = comment_rules(False, "")
    full_body = fit_to_limit(parts, rules)
    # Four characters under the full body leaves room for the first item only (an item is about 21 characters).
    rules = dataclasses.replace(rules, limit=len(full_body) - 4)

    with caplog.at_level(logging.INFO, logger="jacoco_report.generator.report_body"):
        body = fit_to_limit(parts, rules)

    assert "<details><summary>⚠️ Warning: 5 changed file(s) not in changed-lines coverage</summary>" in body
    assert "</details>" in body
    kept = [path for path in paths if f"- `{path}`" in body]
    assert 0 < len(kept) < len(paths)
    assert f"{EXCLUDED_LOG_HEADER}\n" in caplog.text
    for path in paths:
        if path not in kept:
            assert f"- `{path}`" in caplog.text
