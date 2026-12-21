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


# pr_path and uncovered_changed_ranges


def test_pr_path_defaults_to_none():
    assert FileCoverage("n", "p", *_counters()).pr_path is None


def _file_for_uncovered(lines, changed_lines):
    instruction, branch, line, complexity, method, clazz = _counters()
    return FileCoverage(
        "n",
        "p",
        instruction,
        branch,
        line,
        complexity,
        method,
        clazz,
        lines=lines,
        changed_lines=changed_lines,
        pr_path="src/n.java",
    )


# 10 covered; 11 partly covered (instruction and branch missed, line covered); 12 has an entry with no
# counter; 13 missed; 14 only a branch missed; 15 changed with no entry.
_RULE_LINES = {
    10: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=2),
    11: LineCoverage(missed_instructions=2, covered_instructions=1, missed_branches=1, covered_branches=0),
    12: LineCoverage(missed_instructions=0, covered_instructions=0, missed_branches=0, covered_branches=0),
    13: LineCoverage(missed_instructions=4, covered_instructions=0, missed_branches=0, covered_branches=0),
    14: LineCoverage(missed_instructions=0, covered_instructions=0, missed_branches=2, covered_branches=0),
}


@pytest.mark.parametrize(
    ("metric_type", "expected"),
    [
        ("instruction", [(11, 11), (13, 13)]),
        ("branch", [(11, 11), (14, 14)]),
        ("line", [(13, 13)]),
    ],
)
def test_uncovered_ranges_follow_the_metric_rule(metric_type, expected):
    file_coverage = _file_for_uncovered(_RULE_LINES, frozenset({10, 11, 12, 13, 14, 15}))

    assert file_coverage.uncovered_changed_ranges(metric_type) == expected


@pytest.mark.parametrize("metric_type", ["complexity", "method", "class", "unknown"])
def test_uncovered_ranges_are_empty_for_metrics_without_line_mapping(metric_type):
    file_coverage = _file_for_uncovered(_RULE_LINES, frozenset({11, 13}))

    assert file_coverage.uncovered_changed_ranges(metric_type) == []


def test_uncovered_ranges_are_empty_without_changed_lines_or_line_data():
    assert _file_for_uncovered(_RULE_LINES, None).uncovered_changed_ranges("instruction") == []
    assert _file_for_uncovered(None, frozenset({13})).uncovered_changed_ranges("instruction") == []


def test_uncovered_ranges_are_empty_when_every_changed_line_is_covered():
    file_coverage = _file_for_uncovered(_RULE_LINES, frozenset({10, 12, 15}))

    assert file_coverage.uncovered_changed_ranges("instruction") == []


def test_uncovered_ranges_bridge_a_gap_without_line_entries():
    # 21 is changed but has no <line> entry (blank line or comment), so 20 and 22 join into one range.
    lines = {
        20: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
        22: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
    }
    file_coverage = _file_for_uncovered(lines, frozenset({22, 20, 21}))

    assert file_coverage.uncovered_changed_ranges("instruction") == [(20, 22)]


def test_uncovered_ranges_split_at_an_unchanged_line_with_an_entry():
    # 21 has a <line> entry but is not changed: it is covered, so 20 and 22 stay apart.
    lines = {
        20: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
        21: LineCoverage(missed_instructions=0, covered_instructions=1, missed_branches=0, covered_branches=0),
        22: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
    }
    file_coverage = _file_for_uncovered(lines, frozenset({20, 22}))

    assert file_coverage.uncovered_changed_ranges("instruction") == [(20, 20), (22, 22)]


def test_uncovered_ranges_split_at_a_covered_changed_line():
    lines = {
        20: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
        21: LineCoverage(missed_instructions=0, covered_instructions=1, missed_branches=0, covered_branches=0),
        22: LineCoverage(missed_instructions=1, covered_instructions=0, missed_branches=0, covered_branches=0),
    }
    file_coverage = _file_for_uncovered(lines, frozenset({20, 21, 22}))

    assert file_coverage.uncovered_changed_ranges("instruction") == [(20, 20), (22, 22)]


# has_executable_changed_lines


def test_has_executable_changed_lines_is_none_without_changed_lines():
    assert _file_with_changed_lines(_sample_lines(), None).has_executable_changed_lines() is None


def test_has_executable_changed_lines_is_none_without_line_data():
    assert _file_with_changed_lines(None, frozenset({5})).has_executable_changed_lines() is None


def test_has_executable_changed_lines_is_false_for_an_empty_changed_line_set():
    # A deletion-only diff, a pure rename or a mode change: no changed line is executable.
    assert _file_with_changed_lines(_sample_lines(), frozenset()).has_executable_changed_lines() is False


def test_has_executable_changed_lines_is_none_for_an_empty_changed_line_set_without_line_data():
    assert _file_with_changed_lines(None, frozenset()).has_executable_changed_lines() is None


def test_has_executable_changed_lines_is_false_when_changed_lines_have_no_entry():
    # 100 and 101 are changed but have no <line> entry (blank lines, comments, imports).
    file_coverage = _file_with_changed_lines(_sample_lines(), frozenset({100, 101}))
    assert file_coverage.has_executable_changed_lines() is False


def test_has_executable_changed_lines_is_false_when_changed_lines_have_no_instructions():
    lines = {
        20: LineCoverage(missed_instructions=0, covered_instructions=0, missed_branches=0, covered_branches=0),
        21: LineCoverage(missed_instructions=0, covered_instructions=0, missed_branches=2, covered_branches=0),
    }
    file_coverage = _file_with_changed_lines(lines, frozenset({20, 21, 100}))
    assert file_coverage.has_executable_changed_lines() is False


def test_has_executable_changed_lines_is_true_when_a_changed_line_has_missed_instructions():
    file_coverage = _file_with_changed_lines(_sample_lines(), frozenset({11, 9}))
    assert file_coverage.has_executable_changed_lines() is True


def test_has_executable_changed_lines_is_true_when_a_changed_line_has_covered_instructions_only():
    lines = {
        20: LineCoverage(missed_instructions=0, covered_instructions=3, missed_branches=0, covered_branches=0),
    }
    file_coverage = _file_with_changed_lines(lines, frozenset({20}))
    assert file_coverage.has_executable_changed_lines() is True


def test_has_executable_changed_lines_is_true_when_one_of_several_changed_lines_is_executable():
    file_coverage = _file_with_changed_lines(_sample_lines(), frozenset({100, 101, 5}))
    assert file_coverage.has_executable_changed_lines() is True
