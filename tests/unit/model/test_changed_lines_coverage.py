import pytest

from jacoco_report.model.changed_lines_coverage import (
    ChangedLinesCoverage,
    UncoveredLines,
    changed_lines_passed,
)
from jacoco_report.model.counter import Counter


def test_empty_is_not_measurable_and_reaches_zero():
    changed_lines = ChangedLinesCoverage()

    assert changed_lines.counter == Counter(missed=0, covered=0)
    assert changed_lines.files == {}
    assert changed_lines.excluded == []
    assert changed_lines.measurable is False
    assert changed_lines.reached == 0.0


def test_default_instances_do_not_share_state():
    first = ChangedLinesCoverage()
    second = ChangedLinesCoverage()

    first.add_file("a.java", Counter(missed=1, covered=1))
    first.add_excluded("b.java")

    assert second.counter == Counter(missed=0, covered=0)
    assert second.files == {}
    assert second.excluded == []


def test_add_file_sums_counter_and_records_its_percentage():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_file("a.java", Counter(missed=1, covered=3))
    changed_lines.add_file("b.java", Counter(missed=2, covered=2))

    assert changed_lines.counter == Counter(missed=3, covered=5)
    assert changed_lines.files == {"a.java": 75.0, "b.java": 50.0}
    assert changed_lines.measurable is True
    assert changed_lines.reached == 62.5


def test_add_file_with_zero_weight_adds_nothing():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_file("a.java", Counter(missed=0, covered=0))

    assert changed_lines.counter == Counter(missed=0, covered=0)
    assert changed_lines.files == {}
    assert changed_lines.measurable is False


def test_add_excluded_keeps_order():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_excluded("b.java")
    changed_lines.add_excluded("a.java")

    assert changed_lines.excluded == ["b.java", "a.java"]


def test_merge_sums_counters_unions_files_and_joins_excluded():
    first = ChangedLinesCoverage()
    first.add_file("a.java", Counter(missed=1, covered=1))
    first.add_excluded("x.java")
    second = ChangedLinesCoverage()
    second.add_file("b.java", Counter(missed=0, covered=2))
    second.add_excluded("y.java")

    first.merge(second)

    assert first.counter == Counter(missed=1, covered=3)
    assert first.files == {"a.java": 50.0, "b.java": 100.0}
    assert first.excluded == ["x.java", "y.java"]
    assert second.counter == Counter(missed=0, covered=2)


def test_merge_keeps_excluded_unique_in_first_seen_order():
    first = ChangedLinesCoverage()
    first.add_excluded("x.java")
    first.add_excluded("y.java")
    second = ChangedLinesCoverage()
    second.add_excluded("y.java")
    second.add_excluded("z.java")

    first.merge(second)

    assert first.excluded == ["x.java", "y.java", "z.java"]


def test_add_excluded_ignores_a_key_already_excluded():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_excluded("x.java")
    changed_lines.add_excluded("x.java")

    assert changed_lines.excluded == ["x.java"]


def test_clone_copies_every_field_independently():
    original = ChangedLinesCoverage()
    original.add_file("a.java", Counter(missed=1, covered=1))
    original.add_excluded("x.java")

    copy = original.clone()
    copy.add_file("b.java", Counter(missed=5, covered=0))
    copy.add_excluded("y.java")

    assert copy.counter == Counter(missed=6, covered=1)
    assert original.counter == Counter(missed=1, covered=1)
    assert original.files == {"a.java": 50.0}
    assert original.excluded == ["x.java"]
    assert original.clone().files == original.files


def test_to_dict_has_the_json_shape():
    changed_lines = ChangedLinesCoverage()
    changed_lines.add_file("a.java", Counter(missed=1, covered=11))
    changed_lines.add_excluded("x.java")

    assert changed_lines.to_dict() == {
        "coverage_reached": 91.67,
        "coverage": {"missed": 1, "covered": 11},
        "files_coverage_reached": {"a.java": 91.67},
        "excluded_files": ["x.java"],
    }


def test_to_dict_without_measurable_lines_reports_zero():
    assert ChangedLinesCoverage().to_dict() == {
        "coverage_reached": 0.0,
        "coverage": {"missed": 0, "covered": 0},
        "files_coverage_reached": {},
        "excluded_files": [],
    }


@pytest.mark.parametrize(
    "value, threshold, expected",
    [
        pytest.param(80.0, 80.0, True, id="equal-passes"),
        pytest.param(80.1, 80.0, True, id="above-passes"),
        pytest.param(79.9, 80.0, False, id="below-fails"),
        pytest.param(0.0, 80.0, False, id="zero-coverage-fails"),
    ],
)
def test_changed_lines_passed_compares_value_with_threshold(value, threshold, expected):
    assert changed_lines_passed(value, threshold) is expected


def test_changed_lines_passed_is_none_when_threshold_is_off():
    assert changed_lines_passed(50.0, 0.0) is None


def test_changed_lines_passed_is_none_when_nothing_is_measurable():
    assert changed_lines_passed(None, 80.0) is None


# uncovered: the ranges of uncovered changed lines per file key, kept out of to_dict


def test_add_uncovered_records_path_and_ranges_per_key():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_uncovered("a.java", "src/A.java", ((3, 4), (9, 9)))

    assert changed_lines.uncovered == {"a.java": UncoveredLines(path="src/A.java", ranges=((3, 4), (9, 9)))}


def test_default_instances_do_not_share_uncovered_state():
    first = ChangedLinesCoverage()
    second = ChangedLinesCoverage()

    first.add_uncovered("a.java", "src/A.java", ((1, 1),))

    assert second.uncovered == {}


def test_merge_keeps_uncovered_entries_of_both_sides():
    first = ChangedLinesCoverage()
    first.add_uncovered("a.java", "src/A.java", ((1, 1),))
    second = ChangedLinesCoverage()
    second.add_uncovered("b.java", "src/B.java", ((2, 3),))

    first.merge(second)

    assert first.uncovered == {
        "a.java": UncoveredLines(path="src/A.java", ranges=((1, 1),)),
        "b.java": UncoveredLines(path="src/B.java", ranges=((2, 3),)),
    }
    assert second.uncovered == {"b.java": UncoveredLines(path="src/B.java", ranges=((2, 3),))}


def test_merge_drops_stale_uncovered_ranges_when_the_other_side_has_the_file_fully_covered():
    first = ChangedLinesCoverage()
    first.add_file("a.java", Counter(missed=1, covered=0))
    first.add_uncovered("a.java", "src/A.java", ((11, 11),))
    second = ChangedLinesCoverage()
    second.add_file("a.java", Counter(missed=0, covered=1))

    first.merge(second)

    assert first.files == {"a.java": 100.0}
    assert "a.java" not in first.uncovered


def test_clone_copies_uncovered_entries_independently():
    original = ChangedLinesCoverage()
    original.add_uncovered("a.java", "src/A.java", ((1, 1),))

    copy = original.clone()
    copy.add_uncovered("b.java", "src/B.java", ((2, 2),))

    assert set(copy.uncovered) == {"a.java", "b.java"}
    assert set(original.uncovered) == {"a.java"}


def test_to_dict_does_not_carry_uncovered_lines():
    changed_lines = ChangedLinesCoverage()
    changed_lines.add_file("a.java", Counter(missed=1, covered=11))
    changed_lines.add_uncovered("a.java", "src/A.java", ((5, 5),))

    assert changed_lines.to_dict() == {
        "coverage_reached": 91.67,
        "coverage": {"missed": 1, "covered": 11},
        "files_coverage_reached": {"a.java": 91.67},
        "excluded_files": [],
    }


def test_not_measured_defaults_to_empty_and_instances_do_not_share_it():
    first = ChangedLinesCoverage()
    second = ChangedLinesCoverage()

    first.add_not_measured("a.java")

    assert second.not_measured == []


def test_add_not_measured_keeps_each_key_once_in_first_seen_order():
    changed_lines = ChangedLinesCoverage()

    changed_lines.add_not_measured("b.java")
    changed_lines.add_not_measured("a.java")
    changed_lines.add_not_measured("b.java")

    assert changed_lines.not_measured == ["b.java", "a.java"]


def test_merge_unions_the_not_measured_keys_of_the_other_side_without_duplicates():
    first = ChangedLinesCoverage()
    first.add_not_measured("x.java")
    second = ChangedLinesCoverage()
    second.add_not_measured("y.java")
    second.add_not_measured("x.java")

    first.merge(second)

    assert first.not_measured == ["x.java", "y.java"]
    assert second.not_measured == ["y.java", "x.java"]


def test_clone_copies_not_measured_keys_independently():
    original = ChangedLinesCoverage()
    original.add_not_measured("a.java")

    copy = original.clone()
    copy.add_not_measured("b.java")

    assert copy.not_measured == ["a.java", "b.java"]
    assert original.not_measured == ["a.java"]


def test_to_dict_does_not_carry_not_measured_keys():
    changed_lines = ChangedLinesCoverage()
    changed_lines.add_file("a.java", Counter(missed=1, covered=11))
    changed_lines.add_not_measured("b.java")

    assert set(changed_lines.to_dict()) == {"coverage_reached", "coverage", "files_coverage_reached", "excluded_files"}
