import pytest

from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.counter import Counter
from jacoco_report.model.line_coverage import LineCoverage


@pytest.fixture
def file_coverage():
    instruction = Counter(missed=5, covered=10)
    branch = Counter(missed=3, covered=7)
    line = Counter(missed=2, covered=8)
    complexity = Counter(missed=1, covered=9)
    method = Counter(missed=4, covered=6)
    clazz = Counter(missed=0, covered=5)
    return FileCoverage(
        file_name="test_file.py",
        file_path="src/test_file.py",
        instruction=instruction,
        branch=branch,
        line=line,
        complexity=complexity,
        method=method,
        clazz=clazz,
    )


# __init__


def test_initialization():
    instruction = Counter(missed=5, covered=10)
    branch = Counter(missed=3, covered=7)
    line = Counter(missed=2, covered=8)
    complexity = Counter(missed=1, covered=9)
    method = Counter(missed=4, covered=6)
    clazz = Counter(missed=0, covered=5)

    file_coverage = FileCoverage(
        file_name="file_name",
        file_path="file_path",
        instruction=instruction,
        branch=branch,
        line=line,
        complexity=complexity,
        method=method,
        clazz=clazz,
    )

    assert file_coverage.file_name == "file_name"
    assert file_coverage.file_path == "file_path"
    assert file_coverage.instruction == instruction
    assert file_coverage.branch == branch
    assert file_coverage.line == line
    assert file_coverage.complexity == complexity
    assert file_coverage.method == method
    assert file_coverage.clazz == clazz


def test_str(file_coverage):
    expected_str = (
        "File: test_file.py, Path: src/test_file.py, "
        "Instruction: Missed: 5, Covered: 10, Branch: Missed: 3, Covered: 7, "
        "Line: Missed: 2, Covered: 8, Complexity: Missed: 1, Covered: 9, "
        "Method: Missed: 4, Covered: 6, Class: Missed: 0, Covered: 5"
    )
    assert str(file_coverage) == expected_str


# positional construction and equality


def _counters():
    return [
        Counter(missed=5, covered=10),
        Counter(missed=3, covered=7),
        Counter(missed=2, covered=8),
        Counter(missed=1, covered=9),
        Counter(missed=4, covered=6),
        Counter(missed=0, covered=5),
    ]


def test_positional_construction_assigns_fields_in_order():
    instruction, branch, line, complexity, method, clazz = _counters()

    file_coverage = FileCoverage("n", "p", instruction, branch, line, complexity, method, clazz)

    assert file_coverage.file_name == "n"
    assert file_coverage.file_path == "p"
    assert file_coverage.instruction == instruction
    assert file_coverage.branch == branch
    assert file_coverage.line == line
    assert file_coverage.complexity == complexity
    assert file_coverage.method == method
    assert file_coverage.clazz == clazz


def test_equal_when_all_fields_equal():
    assert FileCoverage("n", "p", *_counters()) == FileCoverage("n", "p", *_counters())


def test_not_equal_when_only_file_path_differs():
    assert FileCoverage("n", "p1", *_counters()) != FileCoverage("n", "p2", *_counters())


def test_not_equal_to_coverage_with_same_counters():
    assert FileCoverage("n", "p", *_counters()) != Coverage(*_counters())


# lines and counter_for_lines


def _file_with_lines(lines):
    instruction, branch, line, complexity, method, clazz = _counters()
    return FileCoverage("n", "p", instruction, branch, line, complexity, method, clazz, lines=lines)


def _sample_lines():
    return {
        # fully covered: ci > 0, mi == 0
        5: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
        # partly covered: ci > 0 and mi > 0, branches 1 of 2 covered
        7: LineCoverage(missed_instructions=2, covered_instructions=2, missed_branches=1, covered_branches=1),
        # missed: ci == 0, mi > 0
        9: LineCoverage(missed_instructions=4, covered_instructions=0, missed_branches=2, covered_branches=0),
        # neither: ci == 0 and mi == 0
        11: LineCoverage(missed_instructions=0, covered_instructions=0, missed_branches=0, covered_branches=0),
    }


def test_lines_default_to_none():
    assert FileCoverage("n", "p", *_counters()).lines is None


def test_not_equal_when_only_lines_differ():
    assert _file_with_lines(None) != _file_with_lines({})


def test_counter_for_lines_is_none_without_line_data():
    assert FileCoverage("n", "p", *_counters()).counter_for_lines("instruction", {5}) is None


def test_counter_for_lines_instruction_sums_selected_lines():
    file_coverage = _file_with_lines(_sample_lines())
    assert file_coverage.counter_for_lines("instruction", frozenset({5, 7, 9})) == Counter(missed=6, covered=5)


def test_counter_for_lines_branch_sums_selected_lines():
    file_coverage = _file_with_lines(_sample_lines())
    assert file_coverage.counter_for_lines("branch", frozenset({7, 9})) == Counter(missed=3, covered=1)


def test_counter_for_lines_line_counts_jacoco_covered_and_missed_lines():
    file_coverage = _file_with_lines(_sample_lines())
    # 5 covered, 7 covered (partly covered line counts as covered), 9 missed, 11 neither
    assert file_coverage.counter_for_lines("line", frozenset({5, 7, 9, 11})) == Counter(missed=1, covered=2)


def test_counter_for_lines_line_ignores_line_numbers_without_entry():
    file_coverage = _file_with_lines(_sample_lines())
    assert file_coverage.counter_for_lines("line", frozenset({5, 6, 100})) == Counter(missed=0, covered=1)


def test_counter_for_lines_empty_selection_is_zero():
    file_coverage = _file_with_lines(_sample_lines())
    assert file_coverage.counter_for_lines("instruction", frozenset()) == Counter(missed=0, covered=0)


@pytest.mark.parametrize("metric_type", ["complexity", "method", "class", "unknown"])
def test_counter_for_lines_is_none_for_metrics_without_line_mapping(metric_type):
    assert _file_with_lines(_sample_lines()).counter_for_lines(metric_type, frozenset({5})) is None


# changed_lines and changed_lines_counter


def _file_with_changed_lines(lines, changed_lines):
    instruction, branch, line, complexity, method, clazz = _counters()
    return FileCoverage(
        "n", "p", instruction, branch, line, complexity, method, clazz, lines=lines, changed_lines=changed_lines
    )


def test_changed_lines_default_to_none():
    assert FileCoverage("n", "p", *_counters()).changed_lines is None


def test_changed_lines_counter_is_none_without_changed_lines():
    assert _file_with_changed_lines(_sample_lines(), None).changed_lines_counter("instruction") is None


def test_changed_lines_counter_is_none_without_line_data():
    assert _file_with_changed_lines(None, frozenset({5})).changed_lines_counter("instruction") is None


@pytest.mark.parametrize(
    ("metric_type", "expected"),
    [
        ("instruction", Counter(missed=6, covered=5)),
        ("branch", Counter(missed=3, covered=1)),
        ("line", Counter(missed=1, covered=2)),
    ],
)
def test_changed_lines_counter_sums_only_changed_lines(metric_type, expected):
    # Lines 5, 7, 9 and 11 have entries in _sample_lines; only the changed ones count.
    file_coverage = _file_with_changed_lines(_sample_lines(), frozenset({5, 7, 9, 11}))
    assert file_coverage.changed_lines_counter(metric_type) == expected


def test_changed_lines_without_line_entries_give_zero_counter():
    file_coverage = _file_with_changed_lines(_sample_lines(), frozenset({100}))
    assert file_coverage.changed_lines_counter("instruction") == Counter(missed=0, covered=0)


@pytest.mark.parametrize("metric_type", ["complexity", "method", "class"])
def test_changed_lines_counter_is_none_for_metrics_without_line_mapping(metric_type):
    assert _file_with_changed_lines(_sample_lines(), frozenset({5})).changed_lines_counter(metric_type) is None


def test_not_equal_when_only_changed_lines_differ():
    assert _file_with_changed_lines(None, frozenset({5})) != _file_with_changed_lines(None, frozenset({6}))
