import logging
import os
import time
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from jacoco_report.evaluator.coverage_evaluator import CoverageEvaluator
from jacoco_report.generator.uncovered_lines import uncovered_lines_cell
from jacoco_report.parser.jacoco_report_parser import JaCoCoReportParser, _index_workspace_files
from jacoco_report.model.counter import Counter
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage


@pytest.fixture
def sample_jacoco_report(tmp_path):
    report_content = """
    <report name="Example Report Name">
        <package name="com/example">
            <sourcefile name="Example.java">
                <counter type="INSTRUCTION" missed="1" covered="9"/>
                <counter type="BRANCH" missed="0" covered="7"/>
                <counter type="LINE" missed="2" covered="8"/>
                <counter type="COMPLEXITY" missed="1" covered="9"/>
                <counter type="METHOD" missed="4" covered="6"/>
                <counter type="CLASS" missed="0" covered="5"/>
            </sourcefile>
        </package>
        <counter type="INSTRUCTION" missed="5" covered="10"/>
        <counter type="BRANCH" missed="3" covered="7"/>
        <counter type="LINE" missed="2" covered="8"/>
        <counter type="COMPLEXITY" missed="1" covered="9"/>
        <counter type="METHOD" missed="4" covered="6"/>
        <counter type="CLASS" missed="0" covered="5"/>
    </report>
    """
    report_path = tmp_path / "jacoco_report.xml"
    report_path.write_text(report_content)
    return str(report_path)


@pytest.fixture
def parser():
    return JaCoCoReportParser(changed_files=["com/example/Example.java"])


def test_parse_overall_stats(parser, sample_jacoco_report):
    report_coverage = parser.parse(report_path := sample_jacoco_report)
    assert isinstance(report_coverage, ReportFileCoverage)
    assert report_coverage.path == report_path
    assert report_coverage.name == "Example Report Name"
    assert report_coverage.overall_coverage.instruction == Counter(missed=5, covered=10)
    assert report_coverage.overall_coverage.branch == Counter(missed=3, covered=7)
    assert report_coverage.overall_coverage.line == Counter(missed=2, covered=8)
    assert report_coverage.overall_coverage.complexity == Counter(missed=1, covered=9)
    assert report_coverage.overall_coverage.method == Counter(missed=4, covered=6)
    assert report_coverage.overall_coverage.clazz == Counter(missed=0, covered=5)


def test_parse_overall_stats_with_group_name(parser, sample_jacoco_report):
    report_coverage = parser.parse(report_path := sample_jacoco_report, group_name="my-group")
    assert isinstance(report_coverage, ReportFileCoverage)
    assert report_coverage.path == report_path
    assert report_coverage.name == "Example Report Name"
    assert report_coverage.group_name == "my-group"
    assert report_coverage.overall_coverage.instruction == Counter(missed=5, covered=10)
    assert report_coverage.overall_coverage.branch == Counter(missed=3, covered=7)
    assert report_coverage.overall_coverage.line == Counter(missed=2, covered=8)
    assert report_coverage.overall_coverage.complexity == Counter(missed=1, covered=9)
    assert report_coverage.overall_coverage.method == Counter(missed=4, covered=6)
    assert report_coverage.overall_coverage.clazz == Counter(missed=0, covered=5)


def test_parse_changed_files_stats(parser, sample_jacoco_report):
    report_coverage = parser.parse(sample_jacoco_report)
    assert "com/example/Example.java" in report_coverage.changed_files_coverage
    file_coverage = report_coverage.changed_files_coverage["com/example/Example.java"]
    assert file_coverage.instruction == Counter(missed=1, covered=9)
    assert file_coverage.branch == Counter(missed=0, covered=7)
    assert file_coverage.line == Counter(missed=2, covered=8)
    assert file_coverage.complexity == Counter(missed=1, covered=9)
    assert file_coverage.method == Counter(missed=4, covered=6)
    assert file_coverage.clazz == Counter(missed=0, covered=5)


_GROUPED_PACKAGE = """
<package name="com/example">
    <sourcefile name="Example.java">
        <counter type="INSTRUCTION" missed="3" covered="17"/>
        <counter type="BRANCH" missed="1" covered="5"/>
        <counter type="LINE" missed="4" covered="12"/>
        <counter type="COMPLEXITY" missed="2" covered="6"/>
        <counter type="METHOD" missed="1" covered="3"/>
        <counter type="CLASS" missed="0" covered="1"/>
    </sourcefile>
</package>
"""


@pytest.mark.parametrize(
    "report_body",
    [
        pytest.param(f'<group name="module-a">{_GROUPED_PACKAGE}</group>', id="one-group-level"),
        pytest.param(
            f'<group name="app"><group name="module-a">{_GROUPED_PACKAGE}</group></group>', id="two-nested-group-levels"
        ),
    ],
)
def test_parse_changed_files_stats_finds_packages_inside_groups(parser, tmp_path, report_body):
    report_path = tmp_path / "jacoco.xml"
    report_path.write_text(f'<report name="Aggregate Report">{report_body}</report>')

    report_coverage = parser.parse(str(report_path))

    assert list(report_coverage.changed_files_coverage) == ["com/example/Example.java"]
    file_coverage = report_coverage.changed_files_coverage["com/example/Example.java"]
    assert file_coverage.instruction == Counter(missed=3, covered=17)
    assert file_coverage.branch == Counter(missed=1, covered=5)
    assert file_coverage.line == Counter(missed=4, covered=12)
    assert file_coverage.complexity == Counter(missed=2, covered=6)
    assert file_coverage.method == Counter(missed=1, covered=3)
    assert file_coverage.clazz == Counter(missed=0, covered=1)


@pytest.mark.parametrize(
    "changed_file, is_match",
    [
        pytest.param("com/example/Example.java", True, id="same-path"),
        pytest.param("src/main/java/com/example/Example.java", True, id="suffix-on-directory-boundary"),
        pytest.param("src/xcom/example/Example.java", False, id="suffix-inside-directory-name"),
        pytest.param("src/main/java/com/example/Example.javax", False, id="prefix-of-file-name"),
    ],
)
def test_changed_file_matches_on_directory_boundary(
    sample_jacoco_report, tmp_path, monkeypatch, changed_file, is_match
):
    monkeypatch.chdir(tmp_path)  # no source on disk, so the key is the report path "com/example/Example.java"
    boundary_parser = JaCoCoReportParser(changed_files=[changed_file])

    report_coverage = boundary_parser.parse(sample_jacoco_report)

    assert ("com/example/Example.java" in report_coverage.changed_files_coverage) is is_match


def test_changed_file_in_default_package_matches(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no source on disk, so the key comes from the report alone
    report_path = tmp_path / "jacoco.xml"
    report_path.write_text(
        '<report name="Default Package Report"><package name="">'
        '<sourcefile name="Example.java"><counter type="LINE" missed="1" covered="3"/></sourcefile>'
        "</package></report>"
    )
    default_package_parser = JaCoCoReportParser(changed_files=["src/main/java/Example.java"])

    report_coverage = default_package_parser.parse(str(report_path))

    assert list(report_coverage.changed_files_coverage) == ["Example.java"]
    assert report_coverage.changed_files_coverage["Example.java"].line == Counter(missed=1, covered=3)


def test_file_not_in_changed_files(sample_jacoco_report, caplog):
    non_matching_parser = JaCoCoReportParser(changed_files=["com/example/NonExistent.java"])

    with caplog.at_level(logging.DEBUG):
        non_matching_parser.parse(sample_jacoco_report)

    assert "File 'com/example/Example.java' is not in the list of changed files." in caplog.text


def test_parse_counter_value_error_invalid(parser, sample_jacoco_report, caplog):
    # Modify the report to include an invalid counter value
    invalid_report_content = """
    <report name="Example Report Name">
        <package name="com/example">
            <sourcefile name="Example.java">
                <counter type="INSTRUCTION" missed="invalid" covered="9"/>
                <counter type="BRANCH" missed="0" covered="7"/>
                <counter type="LINE" missed="2" covered="8"/>
                <counter type="COMPLEXITY" missed="1" covered="9"/>
                <counter type="METHOD" missed="4" covered="6"/>
                <counter type="CLASS" missed="0" covered="5"/>
            </sourcefile>
        </package>
        <counter type="INSTRUCTION" missed="5" covered="10"/>
        <counter type="BRANCH" missed="3" covered="7"/>
        <counter type="LINE" missed="2" covered="8"/>
        <counter type="COMPLEXITY" missed="1" covered="9"/>
        <counter type="METHOD" missed="4" covered="6"/>
        <counter type="CLASS" missed="0" covered="5"/>
    </report>
    """
    report_path = sample_jacoco_report
    with open(report_path, "w") as f:
        f.write(invalid_report_content)

    with caplog.at_level(logging.ERROR):
        report_coverage = parser.parse(report_path)

    assert "Failed to parse INSTRUCTION counter from JaCoCo report." in caplog.text


def test_parse_counter_value_error_missing(parser, sample_jacoco_report, caplog):
    # Modify the report to include an invalid counter value
    invalid_report_content = """
    <report name="Example Report Name">
        <package name="com/example">
            <sourcefile name="Example.java">
                <counter type="INSTRUCTION" covered="9"/>
                <counter type="BRANCH" missed="0" covered="7"/>
                <counter type="LINE" missed="2" covered="8"/>
                <counter type="COMPLEXITY" missed="1" covered="9"/>
                <counter type="METHOD" missed="4" covered="6"/>
                <counter type="CLASS" missed="0" covered="5"/>
            </sourcefile>
        </package>
        <counter type="INSTRUCTION" missed="5" covered="10"/>
        <counter type="BRANCH" missed="3" covered="7"/>
        <counter type="LINE" missed="2" covered="8"/>
        <counter type="COMPLEXITY" missed="1" covered="9"/>
        <counter type="METHOD" missed="4" covered="6"/>
        <counter type="CLASS" missed="0" covered="5"/>
    </report>
    """

    report_path = sample_jacoco_report
    with open(report_path, "w") as f:
        f.write(invalid_report_content)

    with caplog.at_level(logging.ERROR):
        report_coverage = parser.parse(report_path)

    assert "Failed to find INSTRUCTION counter in JaCoCo report." in caplog.text


def _write_report(path, packages):
    """Writes a JaCoCo report with one <package> per (package name, source file name) pair."""
    body = "".join(
        f'<package name="{package}"><sourcefile name="{file_name}">'
        '<counter type="LINE" missed="1" covered="3"/></sourcefile></package>'
        for package, file_name in packages
    )
    path.write_text(f'<report name="Index Report">{body}</report>')
    return str(path)


def test_source_file_in_module_subdirectory_is_keyed_by_workspace_path(tmp_path, monkeypatch):
    source = tmp_path / "module-a" / "src" / "main" / "java" / "com" / "example" / "Example.java"
    source.parent.mkdir(parents=True)
    source.write_text("class Example {}")
    monkeypatch.chdir(tmp_path)
    module_parser = JaCoCoReportParser(changed_files=["module-a/src/main/java/com/example/Example.java"])
    report = _write_report(tmp_path / "jacoco.xml", [("com/example", "Example.java")])

    report_coverage = module_parser.parse(report)

    assert list(report_coverage.changed_files_coverage) == ["module-a/src/main/java/com/example/Example.java"]


def test_default_package_source_file_on_disk_is_keyed_by_workspace_path(tmp_path, monkeypatch):
    source = tmp_path / "src" / "main" / "java" / "Example.java"
    source.parent.mkdir(parents=True)
    source.write_text("class Example {}")
    monkeypatch.chdir(tmp_path)
    default_package_parser = JaCoCoReportParser(changed_files=["src/main/java/Example.java"])
    report = _write_report(tmp_path / "jacoco.xml", [("", "Example.java")])

    report_coverage = default_package_parser.parse(report)

    assert list(report_coverage.changed_files_coverage) == ["src/main/java/Example.java"]


def test_source_file_matching_only_inside_a_directory_name_is_not_found(tmp_path, monkeypatch):
    source = tmp_path / "src" / "xcom" / "example" / "Example.java"
    source.parent.mkdir(parents=True)
    source.write_text("class Example {}")
    monkeypatch.chdir(tmp_path)
    boundary_parser = JaCoCoReportParser(changed_files=["src/xcom/example/Example.java"])
    report = _write_report(tmp_path / "jacoco.xml", [("com/example", "Example.java")])

    report_coverage = boundary_parser.parse(report)

    assert report_coverage.changed_files_coverage == {}


def test_source_file_under_git_directory_is_not_found(tmp_path, monkeypatch):
    source = tmp_path / ".git" / "com" / "example" / "Example.java"
    source.parent.mkdir(parents=True)
    source.write_text("class Example {}")
    monkeypatch.chdir(tmp_path)
    git_parser = JaCoCoReportParser(changed_files=[".git/com/example/Example.java"])
    report = _write_report(tmp_path / "jacoco.xml", [("com/example", "Example.java")])

    report_coverage = git_parser.parse(report)

    assert list(report_coverage.changed_files_coverage) == ["com/example/Example.java"]


def test_workspace_index_lists_root_and_nested_files_in_walk_order_without_git(tmp_path):
    for relative in (
        "Root.java",
        "Util.java",
        "module-a/Util.java",
        "module-a/src/com/example/Util.java",
        "module-a/src/com/example/Example.java",
        ".git/objects/Util.java",
        ".git/HEAD",
    ):
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_text("")

    index = _index_workspace_files(str(tmp_path))

    assert index == {
        "Root.java": ["Root.java"],
        "Util.java": ["Util.java", "module-a/Util.java", "module-a/src/com/example/Util.java"],
        "Example.java": ["module-a/src/com/example/Example.java"],
    }


def test_workspace_index_computes_relative_paths_per_directory_not_per_file(tmp_path, mocker: MockerFixture):
    (tmp_path / "src").mkdir()
    for index in range(50):
        (tmp_path / "src" / f"File{index:02d}.java").write_text("")
    relpath_spy = mocker.spy(os.path, "relpath")

    _index_workspace_files(str(tmp_path))

    assert relpath_spy.call_count <= 2, "expected at most one call per directory (workspace root and src)"


def test_workspace_is_walked_once_for_all_reports_of_a_parser(tmp_path, monkeypatch, mocker: MockerFixture):
    (tmp_path / "com" / "example").mkdir(parents=True)
    (tmp_path / "com" / "example" / "Example.java").write_text("class Example {}")
    monkeypatch.chdir(tmp_path)
    shared_parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])
    report = _write_report(tmp_path / "jacoco.xml", [("com/example", "Example.java")])
    walk_spy = mocker.spy(os, "walk")

    shared_parser.parse(report)
    shared_parser.parse(report, group_name="baseline")
    shared_parser.parse(report)

    assert walk_spy.call_count == 1


def test_parse_with_2000_directories_and_200_source_files_is_fast(tmp_path, monkeypatch):
    module_names = [f"m{i:03d}" for i in range(200)]
    for module in module_names:
        (tmp_path / module / "com" / "example").mkdir(parents=True)
    for index, module in enumerate(module_names):
        (tmp_path / module / "com" / "example" / f"File{index:03d}.java").write_text("class File {}")
    for extra in range(1400):
        (tmp_path / f"extra{extra:04d}").mkdir()
    monkeypatch.chdir(tmp_path)
    changed = [f"{module}/com/example/File{index:03d}.java" for index, module in enumerate(module_names)]
    perf_parser = JaCoCoReportParser(changed_files=changed)
    report = _write_report(
        tmp_path / "jacoco.xml",
        [(f"{module}/com/example", f"File{index:03d}.java") for index, module in enumerate(module_names)],
    )

    started = time.perf_counter()
    report_coverage = perf_parser.parse(report)
    elapsed = time.perf_counter() - started

    assert len(report_coverage.changed_files_coverage) == 200
    assert elapsed < 1.0, f"parse took {elapsed:.2f}s"


def _write_util_sources(root):
    """Writes com/x/Util.java into module-a and module-b, both under the workspace root."""
    for module in ("module-a", "module-b"):
        source = root / module / "src" / "main" / "java" / "com" / "x" / "Util.java"
        source.parent.mkdir(parents=True)
        source.write_text("class Util {}")


_MODULE_A_UTIL = "module-a/src/main/java/com/x/Util.java"
_MODULE_B_UTIL = "module-b/src/main/java/com/x/Util.java"


def test_module_report_without_its_changed_source_drops_the_other_modules_match(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    parser_for_b = JaCoCoReportParser(changed_files=[_MODULE_B_UTIL])
    report = tmp_path / "module-a" / "target" / "site" / "jacoco" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = parser_for_b.parse(report_path)

    assert report_coverage.changed_files_coverage == {}


def test_module_report_keeps_only_its_own_changed_source(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    parser_for_b = JaCoCoReportParser(changed_files=[_MODULE_B_UTIL])
    report = tmp_path / "module-b" / "target" / "site" / "jacoco" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = parser_for_b.parse(report_path)

    assert list(report_coverage.changed_files_coverage) == [_MODULE_B_UTIL]


def test_each_module_report_keeps_only_its_own_key_when_both_sources_changed(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    for module in ("module-a", "module-b"):
        (tmp_path / module / "target" / "site" / "jacoco").mkdir(parents=True)
    report_a = _write_report(
        tmp_path / "module-a" / "target" / "site" / "jacoco" / "jacoco.xml", [("com/x", "Util.java")]
    )
    report_b = _write_report(
        tmp_path / "module-b" / "target" / "site" / "jacoco" / "jacoco.xml", [("com/x", "Util.java")]
    )

    assert list(both_changed.parse(report_a).changed_files_coverage) == [_MODULE_A_UTIL]
    assert list(both_changed.parse(report_b).changed_files_coverage) == [_MODULE_B_UTIL]


def test_gradle_build_report_keeps_only_its_own_module_source(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report = tmp_path / "module-b" / "build" / "reports" / "jacoco" / "test" / "x.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = both_changed.parse(report_path)

    assert list(report_coverage.changed_files_coverage) == [_MODULE_B_UTIL]


def test_nested_module_report_keeps_only_sources_under_its_module_directory(tmp_path, monkeypatch):
    for module in ("parent/module-a", "parent/module-b"):
        source = tmp_path / module / "src" / "main" / "java" / "com" / "x" / "Util.java"
        source.parent.mkdir(parents=True)
        source.write_text("class Util {}")
    monkeypatch.chdir(tmp_path)
    changed = ["parent/module-a/src/main/java/com/x/Util.java", "parent/module-b/src/main/java/com/x/Util.java"]
    parser_for_a = JaCoCoReportParser(changed_files=changed)
    report = tmp_path / "parent" / "module-a" / "target" / "site" / "jacoco" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = parser_for_a.parse(report_path)

    assert list(report_coverage.changed_files_coverage) == ["parent/module-a/src/main/java/com/x/Util.java"]


def test_aggregate_report_without_a_match_under_its_directory_keeps_all_matches(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report = tmp_path / "aggregate" / "target" / "site" / "jacoco-aggregate" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = both_changed.parse(report_path)

    assert sorted(report_coverage.changed_files_coverage) == [_MODULE_A_UTIL, _MODULE_B_UTIL]


def test_report_without_target_or_build_segment_keeps_all_matches(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report_path = _write_report(tmp_path / "jacoco.xml", [("com/x", "Util.java")])

    report_coverage = both_changed.parse(report_path)

    assert sorted(report_coverage.changed_files_coverage) == [_MODULE_A_UTIL, _MODULE_B_UTIL]


def test_report_outside_the_workspace_keeps_all_matches(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    _write_util_sources(workspace)
    monkeypatch.chdir(workspace)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report = tmp_path / "elsewhere" / "module-a" / "target" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = both_changed.parse(report_path)

    assert sorted(report_coverage.changed_files_coverage) == [_MODULE_A_UTIL, _MODULE_B_UTIL]


def test_report_under_target_at_the_workspace_root_keeps_all_matches(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    both_changed = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report = tmp_path / "target" / "site" / "jacoco" / "jacoco.xml"
    report.parent.mkdir(parents=True)
    report_path = _write_report(report, [("com/x", "Util.java")])

    report_coverage = both_changed.parse(report_path)

    assert sorted(report_coverage.changed_files_coverage) == [_MODULE_A_UTIL, _MODULE_B_UTIL]


# per-line coverage of changed files

_ALL_COUNTERS = """
        <counter type="INSTRUCTION" missed="1" covered="9"/>
        <counter type="BRANCH" missed="0" covered="7"/>
        <counter type="LINE" missed="2" covered="8"/>
        <counter type="COMPLEXITY" missed="1" covered="9"/>
        <counter type="METHOD" missed="4" covered="6"/>
        <counter type="CLASS" missed="0" covered="5"/>
"""


def _write_line_report(path, line_elements: str, source_name: str = "Example.java") -> str:
    content = f"""
    <report name="Line Report">
        <package name="com/example">
            <sourcefile name="{source_name}">
                {_ALL_COUNTERS}
                {line_elements}
            </sourcefile>
        </package>
        {_ALL_COUNTERS}
    </report>
    """
    path.write_text(content)
    return str(path)


def test_changed_file_with_line_data_gets_line_coverage(tmp_path):
    report_path = _write_line_report(
        tmp_path / "jacoco.xml",
        '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>'
        '<line nr="7" mi="2" ci="0" mb="1" cb="0"/>'
        '<line nr="9" mi="1" ci="2" mb="0" cb="2"/>',
    )
    parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.lines == {
        5: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
        7: LineCoverage(missed_instructions=2, covered_instructions=0, missed_branches=1, covered_branches=0),
        9: LineCoverage(missed_instructions=1, covered_instructions=2, missed_branches=0, covered_branches=2),
    }


def test_changed_file_without_line_elements_has_no_line_data(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", "")
    parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.lines is None
    assert file_coverage.line == Counter(missed=2, covered=8)


def test_nested_group_report_gives_line_data_to_changed_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report_path = str(Path(__file__).resolve().parents[2] / "data" / "report_aggregate" / "jacoco.xml")
    parser = JaCoCoReportParser(
        changed_files=[
            "com/example/aggregate/alpha/AlphaService.java",
            "com/example/aggregate/beta/BetaRepository.java",
        ]
    )

    changed = parser.parse(report_path).changed_files_coverage

    assert set(changed) == {
        "com/example/aggregate/alpha/AlphaService.java",
        "com/example/aggregate/beta/BetaRepository.java",
    }
    assert changed["com/example/aggregate/alpha/AlphaService.java"].lines == {
        5: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
    }
    assert changed["com/example/aggregate/beta/BetaRepository.java"].lines == {
        7: LineCoverage(missed_instructions=0, covered_instructions=4, missed_branches=0, covered_branches=0),
    }


@pytest.mark.parametrize(
    "line_elements",
    [
        pytest.param('<line nr="5" mi="0" ci="3" mb="0"/>', id="missing-attribute"),
        pytest.param('<line nr="5" mi="0" ci="x" mb="0" cb="0"/>', id="non-integer"),
        pytest.param('<line nr="5" mi="0" ci="-1" mb="0" cb="0"/>', id="negative-count"),
        pytest.param('<line nr="0" mi="0" ci="1" mb="0" cb="0"/>', id="nr-below-one"),
        pytest.param(
            '<line nr="5" mi="0" ci="1" mb="0" cb="0"/><line nr="5" mi="0" ci="2" mb="0" cb="0"/>',
            id="duplicate-nr",
        ),
    ],
)
def test_malformed_line_makes_line_data_unavailable_with_one_warning(tmp_path, caplog, line_elements):
    report_path = _write_line_report(
        tmp_path / "jacoco.xml",
        '<line nr="3" mi="0" ci="1" mb="0" cb="0"/>' + line_elements,
    )
    parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])

    with caplog.at_level(logging.WARNING, logger="jacoco_report.parser.jacoco_report_parser"):
        file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.lines is None
    assert file_coverage.instruction == Counter(missed=1, covered=9)
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "com/example/Example.java" in warnings[0].getMessage()


def _write_two_sourcefile_report(path, first_lines: str, second_lines: str) -> str:
    """A report with two sourcefiles in package com/example: Example.java and Other.java."""
    content = f"""
    <report name="Two Files">
        <package name="com/example">
            <sourcefile name="Example.java">
                {_ALL_COUNTERS}
                {first_lines}
            </sourcefile>
            <sourcefile name="Other.java">
                {_ALL_COUNTERS}
                {second_lines}
            </sourcefile>
        </package>
        {_ALL_COUNTERS}
    </report>
    """
    path.write_text(content)
    return str(path)


def test_source_file_with_several_keys_is_read_once_and_warns_once(tmp_path, monkeypatch, caplog):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    parser = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report_path = tmp_path / "reports" / "jacoco.xml"
    report_path.parent.mkdir()
    _write_report(report_path, [("com/x", "Util.java")])
    report_path.write_text(
        report_path.read_text().replace("</sourcefile>", '<line nr="1" mi="0" ci="1"/></sourcefile>')
    )

    with caplog.at_level(logging.WARNING, logger="jacoco_report.parser.jacoco_report_parser"):
        changed = parser.parse(str(report_path)).changed_files_coverage

    assert set(changed) == {_MODULE_A_UTIL, _MODULE_B_UTIL}
    assert changed[_MODULE_A_UTIL].lines is None
    assert changed[_MODULE_B_UTIL].lines is None
    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1


def test_source_file_with_several_keys_shares_its_line_data(tmp_path, monkeypatch):
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    parser = JaCoCoReportParser(changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL])
    report_path = tmp_path / "reports" / "jacoco.xml"
    report_path.parent.mkdir()
    _write_report(report_path, [("com/x", "Util.java")])
    report_path.write_text(
        report_path.read_text().replace("</sourcefile>", '<line nr="1" mi="0" ci="1" mb="0" cb="0"/></sourcefile>')
    )

    changed = parser.parse(str(report_path)).changed_files_coverage

    expected = {1: LineCoverage(missed_instructions=0, covered_instructions=1, missed_branches=0, covered_branches=0)}
    assert changed[_MODULE_A_UTIL].lines == expected
    assert changed[_MODULE_B_UTIL].lines == expected


def test_source_file_with_two_changed_keys_gets_none_changed_lines(tmp_path, monkeypatch):
    # Both module copies are in the PR and the aggregate report does not narrow them: the one XML entry
    # cannot be scored against either file's changed lines.
    _write_util_sources(tmp_path)
    monkeypatch.chdir(tmp_path)
    parser = JaCoCoReportParser(
        changed_files=[_MODULE_A_UTIL, _MODULE_B_UTIL],
        changed_lines={_MODULE_A_UTIL: frozenset({1}), _MODULE_B_UTIL: frozenset({1})},
    )
    report_path = tmp_path / "reports" / "jacoco.xml"
    report_path.parent.mkdir()
    _write_report(report_path, [("com/x", "Util.java")])

    changed = parser.parse(str(report_path)).changed_files_coverage

    assert set(changed) == {_MODULE_A_UTIL, _MODULE_B_UTIL}
    assert changed[_MODULE_A_UTIL].changed_lines is None
    assert changed[_MODULE_B_UTIL].changed_lines is None


def test_malformed_line_in_an_unchanged_source_file_does_not_warn(tmp_path, caplog):
    report_path = tmp_path / "jacoco.xml"
    _write_two_sourcefile_report(
        report_path,
        first_lines="",
        second_lines='<line nr="0" mi="0" ci="1" mb="0" cb="0"/>',
    )
    parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])

    with caplog.at_level(logging.WARNING, logger="jacoco_report.parser.jacoco_report_parser"):
        changed = parser.parse(str(report_path)).changed_files_coverage

    assert set(changed) == {"com/example/Example.java"}
    assert [record for record in caplog.records if record.levelno == logging.WARNING] == []


# changed_lines: the PR's added or modified lines attached to changed files


def test_changed_file_gets_the_changed_lines_of_its_pr_file(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": frozenset({5, 6})},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.changed_lines == frozenset({5, 6})


def test_changed_file_whose_pr_file_has_unknown_lines_gets_none(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": None},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.changed_lines is None
    assert file_coverage.lines == {5: LineCoverage(0, 3, 0, 0)}


def test_changed_lines_default_to_none_without_a_map(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(changed_files=["com/example/Example.java"])

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.changed_lines is None


def test_changed_lines_are_none_when_attach_changed_lines_is_false(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": frozenset({5})},
    )

    file_coverage = parser.parse(report_path, attach_changed_lines=False).changed_files_coverage[
        "com/example/Example.java"
    ]

    assert file_coverage.changed_lines is None
    assert file_coverage.lines == {5: LineCoverage(0, 3, 0, 0)}


def test_fallback_key_matching_two_pr_files_gets_none_changed_lines(tmp_path, monkeypatch):
    # No source on disk, so the key is the report's <package>/<sourcefile>, which both PR files end with.
    monkeypatch.chdir(tmp_path)
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["module-a/com/example/Example.java", "module-b/com/example/Example.java"],
        changed_lines={
            "module-a/com/example/Example.java": frozenset({5}),
            "module-b/com/example/Example.java": frozenset({5}),
        },
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.changed_lines is None
    assert file_coverage.lines == {5: LineCoverage(0, 3, 0, 0)}


def test_changed_file_gets_the_pr_file_name_it_matched(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": frozenset({5})},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.pr_path == "com/example/Example.java"


def test_pr_path_is_the_full_pr_file_name_when_the_key_is_a_suffix(tmp_path, monkeypatch):
    # No source on disk, so the key is the report's <package>/<sourcefile> and matches the PR file by suffix.
    monkeypatch.chdir(tmp_path)
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["src/main/java/com/example/Example.java"],
        changed_lines={"src/main/java/com/example/Example.java": frozenset({5})},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.pr_path == "src/main/java/com/example/Example.java"


def test_pr_path_is_none_when_the_key_matches_two_pr_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["module-a/com/example/Example.java", "module-b/com/example/Example.java"],
        changed_lines={
            "module-a/com/example/Example.java": frozenset({5}),
            "module-b/com/example/Example.java": frozenset({5}),
        },
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.pr_path is None


def test_pr_path_is_none_when_attach_changed_lines_is_false(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": frozenset({5})},
    )

    file_coverage = parser.parse(report_path, attach_changed_lines=False).changed_files_coverage[
        "com/example/Example.java"
    ]

    assert file_coverage.pr_path is None


def test_pr_path_is_none_when_the_pr_file_has_unknown_lines(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"com/example/Example.java": None},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.pr_path is None


def test_changed_lines_of_a_file_not_in_the_map_are_none(tmp_path):
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="0" ci="3" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(
        changed_files=["com/example/Example.java"],
        changed_lines={"other/Unrelated.java": frozenset({5})},
    )

    file_coverage = parser.parse(report_path).changed_files_coverage["com/example/Example.java"]

    assert file_coverage.changed_lines is None


def test_hostile_pr_file_name_reaches_the_uncovered_cell_percent_encoded(tmp_path, monkeypatch, mocker: MockerFixture):
    # No source on disk, so the key is the report's <package>/<sourcefile>, which the PR file name ends with.
    monkeypatch.chdir(tmp_path)
    pr_file = "src/a (1)|x/com/example/Example.java"
    report_path = _write_line_report(tmp_path / "jacoco.xml", '<line nr="5" mi="1" ci="0" mb="0" cb="0"/>')
    parser = JaCoCoReportParser(changed_files=[pr_file], changed_lines={pr_file: frozenset({5})})
    report = parser.parse(report_path)
    key = "com/example/Example.java"
    assert report.changed_files_coverage[key].pr_path == pr_file

    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value="instruction")
    evaluator = CoverageEvaluator(
        report_files_coverage=[report],
        global_min_coverage_overall=0.0,
        global_min_coverage_changed_files=0.0,
        report_groups=None,
        report_thresholds_default=(0.0, 0.0, 0.0),
    )
    evaluator.evaluate()
    (evaluated,) = evaluator.evaluated_reports_coverage.values()

    cell = uncovered_lines_cell(
        evaluated.changed_lines.uncovered[key], "https://github.com/owner/repo/blob/" + "d" * 40
    )

    assert cell == (
        f"[L5](https://github.com/owner/repo/blob/{'d' * 40}/src/a%20%281%29%7Cx/com/example/Example.java#L5)"
    )
