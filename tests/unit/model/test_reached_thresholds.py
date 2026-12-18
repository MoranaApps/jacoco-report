import dataclasses

from jacoco_report.model.reached_thresholds import ReachedThresholds


def test_reached_thresholds_default_to_reached():
    flags = ReachedThresholds()

    assert all(getattr(flags, field.name) is True for field in dataclasses.fields(ReachedThresholds))


def test_none_reached_is_false_for_every_field():
    flags = ReachedThresholds.none_reached()

    assert all(getattr(flags, field.name) is False for field in dataclasses.fields(ReachedThresholds))
