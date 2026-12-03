from pytest_mock import MockerFixture

from jacoco_report.utils.enums import CommentLevelEnum, MetricTypeEnum
from tests.unit.generator.test_changed_lines_tables import _file, _generator, _one_report_files, _report

_NOTE_TEXT = "not in changed-lines coverage"


def _body(gen, level: str) -> str:
    _, parts = gen._get_comment_content(level)
    return gen._comment_body(parts)


def test_note_lists_the_excluded_file_at_full_level(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    body = _body(gen, CommentLevelEnum.FULL)

    assert "Warning: 1 changed file(s) not in changed-lines coverage" in body
    assert "- `com/example/B.java`" in body


def test_note_is_shown_at_the_levels_that_show_tables_only(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")

    assert _NOTE_TEXT in _body(gen, CommentLevelEnum.FAILED_OR_CHANGED)
    assert _NOTE_TEXT not in _body(gen, CommentLevelEnum.MINIMAL)


def test_note_is_absent_for_a_metric_without_line_mapping(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], MetricTypeEnum.METHOD)

    assert _NOTE_TEXT not in _body(gen, CommentLevelEnum.FULL)


def test_note_is_absent_without_excluded_files(mocker: MockerFixture):
    files = {"com/example/A.java": _file("A.java", {}, frozenset())}
    gen = _generator(mocker, [_report("R1", "Unknown", files)], "instruction")

    assert _NOTE_TEXT not in _body(gen, CommentLevelEnum.FULL)


def test_note_comes_before_the_ungrouped_reports_warning(mocker: MockerFixture):
    gen = _generator(mocker, [_report("R1", "Unknown", _one_report_files())], "instruction")
    gen.ungrouped_reports = ["ungrouped.xml"]

    body = _body(gen, CommentLevelEnum.FULL)

    assert body.index(_NOTE_TEXT) < body.index("not assigned to any group")
