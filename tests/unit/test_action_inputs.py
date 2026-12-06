import logging

import pytest
import requests
from pytest_mock import MockerFixture

from jacoco_report.action_inputs import ActionInputs
from jacoco_report.utils.enums import CommentLevelEnum, FailOnThresholdEnum, MetricTypeEnum, ReportTargetEnum
from jacoco_report.utils.github import GitHub

# Data-driven test cases
success_case = {
    "get_token": "ghp_abcdefghijklmnopqrstuvwxyZ1234567890",
    # "get_token": "github_pat_12345ABCDE67890FGHIJKL_12345ABCDE67890FGHIJKL12345ABCDE67890FGHIJKL123456789012345",
    "get_paths": "path1,path2",
    "get_exclude_paths": "path1,path2",
    "get_global_thresholds": "0.0*0.0",
    "get_global_overall_threshold": 80.0,
    "get_global_changed_files_average_threshold": 70.0,
    "get_global_overall_scope": "all",
    "get_report_thresholds_default": "0.0*0.0*0.0",
    "get_title": "Custom Title",
    "get_metric": "instruction",
    "get_comment_level": "full",
    "get_report_target": "comment",
    "get_report_groups": "",
    "get_skip_unchanged": True,
    "get_evaluate_unchanged": True,
    "get_update_comment": True,
    "get_pass_symbol": "**Passed**",
    "get_fail_symbol": "❗",
    "get_fail_on_threshold": ["overall", "changed-files-average", "per-changed-file"],
    "get_max_decrease": 0.0,
    "get_baseline_sha": "",
    "get_baseline_metadata_path": "",
    "get_debug": True,
}


failure_cases = [
    ("get_token", "", "'token' must be a non-empty string."),
    ("get_token", 1, "'token' must be a non-empty string."),
    ("get_paths", None, "'paths' must be defined."),
    ("get_paths", 1, "'paths' must be a list of strings."),
    (
        "get_global_thresholds",
        "x",
        "'global-thresholds' must be in the format 'overall*changed-files-average'. Where overall is the minimum coverage overall and changed-files-average is the minimum average coverage of changed files.",
    ),
    (
        "get_global_thresholds",
        "x*0",
        "'global-thresholds' overall value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "0*x",
        "'global-thresholds' changed-files-average value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "-1*0",
        "'global-thresholds' overall value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "0*-1",
        "'global-thresholds' changed-files-average value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "101*0",
        "'global-thresholds' overall value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "0*101",
        "'global-thresholds' changed-files-average value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_global_thresholds",
        "1*2*3",
        "'global-thresholds' must be in the format 'overall*changed-files-average' " "with exactly two components.",
    ),
    ("get_global_thresholds", True, "'global-thresholds' must be a string or not defined."),
    (
        "get_report_thresholds_default",
        "x",
        "'report-thresholds-default' must be in the format 'overall*changed-files-average*per-changed-file'.",
    ),
    (
        "get_report_thresholds_default",
        "1*2*3*4",
        "'report-thresholds-default' must be in the format 'overall*changed-files-average*per-changed-file' with exactly three components.",
    ),
    (
        "get_report_thresholds_default",
        "x*0*0",
        "'report-thresholds-default' overall value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_report_thresholds_default",
        "0*x*0",
        "'report-thresholds-default' changed-files-average value must be a float between 0 and 100 (inclusive).",
    ),
    (
        "get_report_thresholds_default",
        "0*0*x",
        "'report-thresholds-default' per-changed-file value must be a float between 0 and 100 (inclusive).",
    ),
    ("get_report_thresholds_default", True, "'report-thresholds-default' must be a string or not defined."),
    (
        "get_metric",
        "",
        "'metric' must be a string from these options: 'instruction', 'line', 'branch', 'complexity', 'method', 'class'.",
    ),
    (
        "get_metric",
        1,
        "'metric' must be a string from these options: 'instruction', 'line', 'branch', 'complexity', 'method', 'class'.",
    ),
    (
        "get_comment_level",
        "",
        "'comment-level' must be a string from these options: "
        "'none', 'minimal', 'full', 'changed', 'failed', 'failed-or-changed'.",
    ),
    (
        "get_comment_level",
        1,
        "'comment-level' must be a string from these options: "
        "'none', 'minimal', 'full', 'changed', 'failed', 'failed-or-changed'.",
    ),
    ("get_report_groups", "not_a_list", "'report-groups' must be a YAML list."),
    ("get_report_groups", "- name: ''\n  paths: ['**']", "'report-groups' entry #1 must have a non-empty 'name'."),
    (
        "get_report_groups",
        "- name: group1\n  paths: []",
        "'report-groups' entry #1 must have a non-empty 'paths' list of non-empty strings.",
    ),
    (
        "get_report_groups",
        "- name: group1\n  paths: ['**']\n  thresholds: '80'",
        "'report-groups' entry #1 'thresholds' must be in format 'O*A*P' (e.g. '80*70*60').",
    ),
    (
        "get_report_groups",
        "- name: group1\n  paths: ['**']\n  thresholds: 'x*70*60'",
        "'report-groups' entry #1 'thresholds' overall value 'x' must be a float in [0, 100].",
    ),
    ("get_global_overall_scope", "invalid", "'global-overall-scope' must be 'all' or 'groups-only'."),
    ("get_pass_symbol", "", "'pass-symbol' must be a non-empty string and have a length from 1."),
    ("get_pass_symbol", 1, "'pass-symbol' must be a non-empty string and have a length from 1."),
    ("get_fail_symbol", "", "'fail-symbol' must be a non-empty string and have a length from 1."),
    ("get_fail_symbol", 1, "'fail-symbol' must be a non-empty string and have a length from 1."),
]


def apply_mocks(case, mocker: MockerFixture):
    patchers = []
    for key, value in case.items():
        patcher = mocker.patch(f"jacoco_report.action_inputs.ActionInputs.{key}", return_value=value)
        patcher.start()
        patchers.append(patcher)
    return patchers


def stop_mocks(patchers):
    for patcher in patchers:
        patcher.stop()


def test_validate_inputs_success(mocker: MockerFixture):
    patchers = apply_mocks(success_case, mocker)
    try:
        ActionInputs.validate_inputs()
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize(
    "comment_level",
    ["none", "minimal", "full", "changed", "failed", "failed-or-changed"],
)
def test_validate_inputs_accepts_all_comment_levels(comment_level, mocker: MockerFixture):
    case = success_case.copy()
    case["get_comment_level"] = comment_level
    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize(
    "method, value",
    [
        ("get_global_thresholds", "100*0"),
        ("get_global_thresholds", "0*100"),
        ("get_global_thresholds", "100*100"),
        ("get_report_thresholds_default", "100*0*0"),
        ("get_report_thresholds_default", "0*100*0"),
        ("get_report_thresholds_default", "0*0*100"),
    ],
)
def test_validate_inputs_accepts_threshold_100(method, value, mocker: MockerFixture):
    case = success_case.copy()
    case[method] = value
    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize(
    "method, value, expected_error",
    [
        (
            "get_global_thresholds",
            "100.01*0",
            "'global-thresholds' overall value must be a float between 0 and 100 (inclusive).",
        ),
        (
            "get_global_thresholds",
            "0*100.01",
            "'global-thresholds' changed-files-average value must be a float between 0 and 100 (inclusive).",
        ),
        (
            "get_report_thresholds_default",
            "100.01*0*0",
            "'report-thresholds-default' overall value must be a float between 0 and 100 (inclusive).",
        ),
        (
            "get_report_thresholds_default",
            "0*100.01*0",
            "'report-thresholds-default' changed-files-average value must be a float between 0 and 100 (inclusive).",
        ),
        (
            "get_report_thresholds_default",
            "0*0*100.01",
            "'report-thresholds-default' per-changed-file value must be a float between 0 and 100 (inclusive).",
        ),
        (
            "get_report_thresholds_default",
            "0*0*-1",
            "'report-thresholds-default' per-changed-file value must be a float between 0 and 100 (inclusive).",
        ),
    ],
)
def test_validate_inputs_rejects_threshold_above_100_or_below_0(method, value, expected_error, mocker: MockerFixture):
    case = success_case.copy()
    case[method] = value
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", expected_error)
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize("comment_level", ["failing", "change and failing", "detailed"])
def test_validate_inputs_rejects_noncanonical_comment_level_aliases(comment_level, mocker: MockerFixture):
    case = success_case.copy()
    case["get_comment_level"] = comment_level
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call(
            "%s",
            "'comment-level' must be a string from these options: "
            "'none', 'minimal', 'full', 'changed', 'failed', 'failed-or-changed'.",
        )
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize("method, value, expected_error", failure_cases)
def test_validate_inputs_failure(method, value, expected_error, mocker: MockerFixture):
    case = success_case.copy()
    case[method] = value
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", expected_error)
        mock_exit.assert_called_once_with(1)

    finally:
        stop_mocks(patchers)


def test_validate_inputs_logs_errors_in_validation_order(tmp_path, mocker: MockerFixture):
    """Every validated input is invalid at once, so the logged errors pin the full validation order."""
    raising_getters = {
        "get_skip_unchanged": "'skip-unchanged' must be a boolean ('true' or 'false').",
        "get_evaluate_unchanged": "'evaluate-unchanged' must be a boolean ('true' or 'false').",
        "get_update_comment": "'update-comment' must be a boolean ('true' or 'false').",
        "get_fail_on_threshold": "Unsupported threshold levels: bogus",
        "get_max_decrease": "'max-decrease' must be a float between 0 and 100 (inclusive).",
        "get_debug": "'debug' must be a boolean ('true' or 'false').",
    }
    missing_ca_bundle = str(tmp_path / "missing.pem")
    case = {key: value for key, value in success_case.items() if key not in raising_getters}
    case.update(
        {
            "get_token": "",
            "get_paths": None,
            "get_global_thresholds": "101*0",
            "get_report_thresholds_default": "0*0*101",
            "get_metric": "bogus",
            "get_comment_level": "bogus",
            "get_report_target": "bogus",
            "get_report_groups": "- name: ''\n  paths: ['**']",
            "get_global_overall_scope": "invalid",
            "get_pass_symbol": "",
            "get_fail_symbol": "",
            "get_ca_bundle": missing_ca_bundle,
            "get_baseline_sha": "abc123",
            "get_baseline_metadata_path": "baseline/metadata.json",
        }
    )
    patchers = apply_mocks(case, mocker)
    try:
        for getter, message in raising_getters.items():
            mocker.patch(f"jacoco_report.action_inputs.ActionInputs.{getter}", side_effect=ValueError(message))
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        expected_errors = [
            "'token' must be a non-empty string.",
            "'paths' must be defined.",
            "'global-thresholds' overall value must be a float between 0 and 100 (inclusive).",
            "'report-thresholds-default' per-changed-file value must be a float between 0 and 100 (inclusive).",
            "'metric' must be a string from these options: "
            "'instruction', 'line', 'branch', 'complexity', 'method', 'class'.",
            "'comment-level' must be a string from these options: "
            "'none', 'minimal', 'full', 'changed', 'failed', 'failed-or-changed'.",
            "'report-target' must be one of: 'comment', 'summary', 'both'.",
            "'report-groups' entry #1 must have a non-empty 'name'.",
            raising_getters["get_skip_unchanged"],
            raising_getters["get_evaluate_unchanged"],
            "'global-overall-scope' must be 'all' or 'groups-only'.",
            raising_getters["get_update_comment"],
            "'pass-symbol' must be a non-empty string and have a length from 1.",
            "'fail-symbol' must be a non-empty string and have a length from 1.",
            raising_getters["get_fail_on_threshold"],
            raising_getters["get_max_decrease"],
            "'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters).",
            raising_getters["get_debug"],
            f"'ca-bundle' must be a path to an existing PEM file: '{missing_ca_bundle}'.",
        ]
        assert [call.args for call in mock_error.call_args_list] == [("%s", error) for error in expected_errors]
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_get_token(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="some_token")
    assert "some_token" == ActionInputs.get_token()


def test_get_token_strips_surrounding_whitespace(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="  some_token\n")
    assert "some_token" == ActionInputs.get_token()


def test_get_token_strips_optional_bearer_prefix(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="Bearer some_token")
    assert "some_token" == ActionInputs.get_token()


def test_validate_inputs_accepts_short_non_empty_token(mocker: MockerFixture):
    """Token validation no longer enforces a format — any non-empty string is accepted."""
    case = success_case.copy()
    case["get_token"] = "-1"
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_error.assert_not_called()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_get_paths(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_paths()


def test_get_paths_with_comment(mocker: MockerFixture):
    data = """
    test/path1
    test/path2      # another comment
    # test/path3    
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_paths()


def test_get_paths_raw(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert data == ActionInputs.get_paths(raw=True)


def test_get_paths_none(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=None)
    assert [] == ActionInputs.get_paths()


def test_get_exclude_paths(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_exclude_paths()


def test_get_exclude_paths_with_comment(mocker: MockerFixture):
    data = """
    test/path1
    test/path2      # another comment
    #test/path3    
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_exclude_paths()


def test_get_exclude_paths_raw(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert data == ActionInputs.get_exclude_paths(raw=True)


def test_get_global_overall_threshold(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="0")
    assert 0.0 == ActionInputs.get_global_overall_threshold()


def test_get_global_changed_files_average_threshold(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="0")
    assert 0.0 == ActionInputs.get_global_changed_files_average_threshold()


report_thresholds_default_cases = [
    ("75.0*60.0*40.0", (75.0, 60.0, 40.0)),
    ("0.0*0.0*0.0", (0.0, 0.0, 0.0)),
    ("50*30*10", (50.0, 30.0, 10.0)),
]


@pytest.mark.parametrize("raw_input, expected_tuple", report_thresholds_default_cases)
def test_get_report_thresholds_default_parsed(raw_input, expected_tuple, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw_input)
    assert ActionInputs.get_report_thresholds_default() == expected_tuple


def test_get_report_thresholds_default_raw(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="75.0*60.0*40.0")
    assert ActionInputs.get_report_thresholds_default(raw=True) == "75.0*60.0*40.0"


def test_get_report_thresholds_default_missing_uses_zeros(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="0.0*0.0*0.0")
    result = ActionInputs.get_report_thresholds_default()
    assert result == (0.0, 0.0, 0.0)


def test_get_report_thresholds_default_two_components_warns_per_changed_file(mocker: MockerFixture):
    mock_warning = mocker.patch("jacoco_report.action_inputs.logger.warning")
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="80*70")

    result = ActionInputs.get_report_thresholds_default()

    assert result == (80.0, 70.0, 0.0)
    warning_messages = [
        (str(call.args[0]) % tuple(call.args[1:])) if len(call.args) > 1 else str(call.args[0])
        for call in mock_warning.call_args_list
    ]
    assert any("Adding default value for per-changed-file threshold." in message for message in warning_messages)


def test_get_global_thresholds_two_components_parsed(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="80*70")

    result = ActionInputs.get_global_thresholds()

    assert result == (80.0, 70.0)


def test_get_global_thresholds_invalid_component_logs_warning_without_warning_prefix(mocker: MockerFixture):
    mock_warning = mocker.patch("jacoco_report.action_inputs.logger.warning")
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="x*1")

    result = ActionInputs.get_global_thresholds()

    assert result == (0.0, 1.0)
    warning_messages = [
        (str(call.args[0]) % tuple(call.args[1:])) if len(call.args) > 1 else str(call.args[0])
        for call in mock_warning.call_args_list
    ]
    assert any(
        "Cannot convert 'overall' part ('x') to float. Defaulting to 0.0." in message for message in warning_messages
    )
    assert not any("Warning: Cannot convert" in message for message in warning_messages)


@pytest.mark.parametrize(
    "method, input_label, expected",
    [
        ("get_global_thresholds", "global-thresholds", (0.0, 0.0)),
        ("get_report_thresholds_default", "report-thresholds-default", (0.0, 0.0, 0.0)),
    ],
)
def test_thresholds_without_separator_fall_back_to_default_and_warn(
    method, input_label, expected, mocker: MockerFixture
):
    mock_warning = mocker.patch("jacoco_report.action_inputs.logger.warning")
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="80")

    result = getattr(ActionInputs, method)()

    assert result == expected
    warning_messages = [
        (str(call.args[0]) % tuple(call.args[1:])) if len(call.args) > 1 else str(call.args[0])
        for call in mock_warning.call_args_list
    ]
    assert f"'{input_label}' input is not formatted correctly." in warning_messages


def test_get_report_thresholds_default_invalid_third_component_logs_per_changed_file_label(mocker: MockerFixture):
    mock_warning = mocker.patch("jacoco_report.action_inputs.logger.warning")
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="1*2*x")

    result = ActionInputs.get_report_thresholds_default()

    assert result == (1.0, 2.0, 0.0)
    warning_messages = [
        (str(call.args[0]) % tuple(call.args[1:])) if len(call.args) > 1 else str(call.args[0])
        for call in mock_warning.call_args_list
    ]
    assert any(
        "Cannot convert 'per-changed-file' part ('x') to float. Defaulting to 0.0." in message
        for message in warning_messages
    )


failure_cases_modes = [
    ("", "JaCoCo Coverage Report"),
    ("   ", "JaCoCo Coverage Report"),
    ("Custom title", "Custom title"),
]


@pytest.mark.parametrize("input_title, expected_title", failure_cases_modes)
def test_get_title(input_title, expected_title, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=input_title)

    assert expected_title == ActionInputs.get_title()


def test_get_comment_level(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="full")
    assert "full" == ActionInputs.get_comment_level()


def test_get_report_groups_empty(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    assert [] == ActionInputs.get_report_groups()


def test_get_report_groups_valid_yaml(mocker: MockerFixture):
    yaml_input = """
- name: backend
  paths:
    - backend/**/jacoco.xml
  thresholds: 80*70*60
"""
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=yaml_input)
    groups = ActionInputs.get_report_groups()
    assert len(groups) == 1
    assert groups[0].name == "backend"
    assert groups[0].paths == ["backend/**/jacoco.xml"]
    assert groups[0].min_coverage_overall == 80.0
    assert groups[0].min_coverage_changed_files == 70.0
    assert groups[0].min_coverage_per_changed_file == 60.0


def test_get_report_groups_raw(mocker: MockerFixture):
    raw = "- name: g\n  paths: ['**']"
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw)
    assert raw == ActionInputs.get_report_groups(raw=True)


def test_validate_report_groups_valid(mocker: MockerFixture):
    yaml_input = "- name: g\n  paths: ['**/jacoco.xml']"
    errors = ActionInputs.validate_report_groups(yaml_input)
    assert errors == []


def test_validate_report_groups_empty(mocker: MockerFixture):
    assert ActionInputs.validate_report_groups("") == []


def test_validate_report_groups_not_list(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("not_a_list")
    assert "'report-groups' must be a YAML list." in errors


def test_validate_report_groups_missing_name(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: ''\n  paths: ['**']")
    assert any("non-empty 'name'" in e for e in errors)


def test_validate_report_groups_whitespace_only_name_invalid(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: '   '\n  paths: ['**']")
    assert any("non-empty 'name'" in e for e in errors)


def test_validate_report_groups_missing_paths(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: group1")
    assert any("non-empty 'paths'" in e for e in errors)


def test_validate_report_groups_whitespace_only_paths_item(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: group1\n  paths: ['  ']")
    assert any("non-empty 'paths'" in e for e in errors)


def test_validate_report_groups_duplicate_names(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups(
        "- name: group1\n  paths: ['**/a.xml']\n- name: group1\n  paths: ['**/b.xml']"
    )
    assert any("duplicate 'name' value 'group1'" in e for e in errors)


def test_validate_report_groups_duplicate_names_after_strip(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups(
        "- name: group1\n  paths: ['**/a.xml']\n- name: ' group1 '\n  paths: ['**/b.xml']"
    )
    assert any("duplicate 'name' value 'group1'" in e for e in errors)


def test_validate_report_groups_invalid_threshold_format(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '80'")
    assert any("O*A*P" in e for e in errors)


def test_validate_report_groups_invalid_threshold_value_overall_label(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: 'x*70*60'")
    assert any("overall value" in e and "[0, 100]" in e for e in errors)


def test_validate_report_groups_invalid_threshold_value_changed_files_average_label(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '80*x*60'")
    assert any("changed-files-average value" in e and "[0, 100]" in e for e in errors)


def test_validate_report_groups_invalid_threshold_value_changed_file_label(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '80*70*x'")
    assert any("changed-file value" in e and "[0, 100]" in e for e in errors)


def test_validate_report_groups_thresholds_accepts_100(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '100*100*100'")
    assert errors == []


def test_validate_report_groups_thresholds_rejects_above_100(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '100.01*70*60'")
    assert errors == ["'report-groups' entry #1 'thresholds' overall value '100.01' must be a float in [0, 100]."]


def test_validate_report_groups_thresholds_non_string_number(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: 0")
    assert any("'thresholds' must be a non-empty string" in e for e in errors)


def test_validate_report_groups_thresholds_non_string_boolean(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: false")
    assert any("'thresholds' must be a non-empty string" in e for e in errors)


def test_validate_report_groups_thresholds_empty_string(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: ''")
    assert any("'thresholds' must be a non-empty string" in e for e in errors)


def test_validate_report_groups_thresholds_whitespace_only(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  thresholds: '   '")
    assert any("'thresholds' must be a non-empty string" in e for e in errors)


def test_validate_report_groups_thresholds_missing_key_is_allowed(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']")
    assert not any("'thresholds'" in e for e in errors)


def test_validate_report_groups_invalid_baseline_paths_item_type(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  baseline-paths: [123]")
    assert any("baseline-paths" in e and "non-empty strings" in e for e in errors)


def test_validate_report_groups_invalid_baseline_paths_empty_item(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  baseline-paths: ['']")
    assert any("baseline-paths" in e and "non-empty strings" in e for e in errors)


def test_validate_report_groups_invalid_baseline_paths_null(mocker: MockerFixture):
    errors = ActionInputs.validate_report_groups("- name: g\n  paths: ['**']\n  baseline-paths: null")
    assert any("baseline-paths" in e and "must be a list" in e for e in errors)


def test_get_skip_unchanged_true(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="true")
    assert ActionInputs.get_skip_unchanged()


def test_get_skip_unchanged_false(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="false")
    assert not ActionInputs.get_skip_unchanged()


def test_get_skip_unchanged_mixed_case_true(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=" TrUe ")
    assert ActionInputs.get_skip_unchanged() is True


def test_get_skip_unchanged_invalid_literal_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="yes")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_skip_unchanged()

    assert "'skip-unchanged' must be a boolean ('true' or 'false')." in str(exc_info.value)


def test_get_evaluate_unchanged_true(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="true")
    assert ActionInputs.get_evaluate_unchanged()


def test_get_evaluate_unchanged_false(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="false")
    assert not ActionInputs.get_evaluate_unchanged()


def test_get_evaluate_unchanged_invalid_literal_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="on")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_evaluate_unchanged()

    assert "'evaluate-unchanged' must be a boolean ('true' or 'false')." in str(exc_info.value)


def test_get_update_comment_true(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="true")
    assert True == ActionInputs.get_update_comment()


def test_get_update_comment_false(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="false")
    assert False == ActionInputs.get_update_comment()


def test_get_update_comment_invalid_literal_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="enabled")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_update_comment()

    assert "'update-comment' must be a boolean ('true' or 'false')." in str(exc_info.value)


def test_get_pass_symbol(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="P")
    assert "P" == ActionInputs.get_pass_symbol()


def test_get_fail_symbol(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="F")
    assert "F" == ActionInputs.get_fail_symbol()


def test_get_fail_on_threshold_true_rejected(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="true")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_fail_on_threshold()

    assert "Boolean values for 'fail-on-threshold' are no longer supported." in str(exc_info.value)


def test_get_fail_on_threshold_false_rejected(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="false")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_fail_on_threshold()

    assert "Boolean values for 'fail-on-threshold' are no longer supported." in str(exc_info.value)


def test_get_fail_on_threshold_overall(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="overall")
    assert ActionInputs.get_fail_on_threshold() == [FailOnThresholdEnum.OVERALL]


def test_get_fail_on_threshold_overall_changed_average(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="overall\nchanged-files-average")
    assert ActionInputs.get_fail_on_threshold() == [
        FailOnThresholdEnum.OVERALL,
        FailOnThresholdEnum.CHANGED_FILES_AVERAGE,
    ]


def test_get_fail_on_threshold_accepts_fail_unchanged(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="overall,fail-unchanged")
    assert ActionInputs.get_fail_on_threshold() == [FailOnThresholdEnum.OVERALL, FailOnThresholdEnum.FAIL_UNCHANGED]


def test_get_fail_on_threshold_empty_string_returns_empty_list(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    assert ActionInputs.get_fail_on_threshold() == []


def test_get_fail_on_threshold_whitespace_only_returns_empty_list(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="  \n  ")
    assert ActionInputs.get_fail_on_threshold() == []


def test_get_fail_on_threshold_invalid_format(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="not supported")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_fail_on_threshold()

    assert "Unsupported threshold levels: not supported" in str(exc_info.value)


def test_get_fail_on_threshold_accepts_no_decrease(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="overall,no-decrease")
    assert ActionInputs.get_fail_on_threshold() == [FailOnThresholdEnum.OVERALL, FailOnThresholdEnum.NO_DECREASE]


def test_get_fail_on_threshold_accepts_changed_lines(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="changed-lines")
    assert ActionInputs.get_fail_on_threshold() == [FailOnThresholdEnum.CHANGED_LINES]


def test_get_fail_on_threshold_default_includes_changed_lines(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", side_effect=lambda _name, default: default)
    assert FailOnThresholdEnum.CHANGED_LINES in ActionInputs.get_fail_on_threshold()


@pytest.mark.parametrize(
    "raw, expected",
    [
        pytest.param("0", 0.0, id="zero"),
        pytest.param("2.5", 2.5, id="fraction"),
        pytest.param(" 1.5 ", 1.5, id="surrounding-whitespace"),
        pytest.param("100", 100.0, id="upper-bound"),
        pytest.param("", 0.0, id="empty-defaults-to-zero"),
        pytest.param("  \n ", 0.0, id="whitespace-defaults-to-zero"),
    ],
)
def test_get_max_decrease(raw, expected, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw)
    assert ActionInputs.get_max_decrease() == expected


@pytest.mark.parametrize("raw", ["-0.1", "100.1", "abc", "nan", "inf"])
def test_get_max_decrease_rejects_values_outside_zero_to_hundred(raw, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw)

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_max_decrease()

    assert str(exc_info.value) == "'max-decrease' must be a float between 0 and 100 (inclusive)."


def test_validate_inputs_logs_max_decrease(mocker: MockerFixture, caplog):
    case = success_case.copy()
    case["get_max_decrease"] = 2.5
    patchers = apply_mocks(case, mocker)
    try:
        caplog.set_level(logging.INFO, logger="jacoco_report.action_inputs")
        ActionInputs.validate_inputs()
        assert "Max decrease: 2.5" in caplog.text
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize(
    "raw, expected",
    [
        pytest.param("0", 0.0, id="zero-means-off"),
        pytest.param("80.5", 80.5, id="fraction"),
        pytest.param(" 100 ", 100.0, id="upper-bound-surrounding-whitespace"),
        pytest.param("", 0.0, id="empty-defaults-to-zero"),
    ],
)
def test_get_changed_lines_threshold(raw, expected, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw)
    assert ActionInputs.get_changed_lines_threshold() == expected


def test_get_changed_lines_threshold_default_is_zero(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", side_effect=lambda _name, default: default)
    assert ActionInputs.get_changed_lines_threshold() == 0.0


@pytest.mark.parametrize("raw", ["-1", "100.1", "101", "abc", "nan", "inf"])
def test_get_changed_lines_threshold_rejects_values_outside_zero_to_hundred(raw, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw)

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_changed_lines_threshold()

    assert str(exc_info.value) == "'changed-lines-threshold' must be a float between 0 and 100 (inclusive)."


def test_validate_inputs_records_changed_lines_threshold_error(mocker: MockerFixture):
    message = "'changed-lines-threshold' must be a float between 0 and 100 (inclusive)."
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_changed_lines_threshold",
            side_effect=ValueError(message),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", message)
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_orders_changed_lines_threshold_error_after_max_decrease(mocker: MockerFixture):
    max_decrease_message = "'max-decrease' must be a float between 0 and 100 (inclusive)."
    changed_lines_message = "'changed-lines-threshold' must be a float between 0 and 100 (inclusive)."
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_max_decrease",
            side_effect=ValueError(max_decrease_message),
        )
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_changed_lines_threshold",
            side_effect=ValueError(changed_lines_message),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        assert [call.args for call in mock_error.call_args_list] == [
            ("%s", max_decrease_message),
            ("%s", changed_lines_message),
        ]
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_logs_changed_lines_threshold(mocker: MockerFixture, caplog):
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch("jacoco_report.action_inputs.ActionInputs.get_changed_lines_threshold", return_value=80.5)
        caplog.set_level(logging.INFO, logger="jacoco_report.action_inputs")
        ActionInputs.validate_inputs()
        assert "Changed lines threshold: 80.5" in caplog.text
    finally:
        stop_mocks(patchers)


def test_get_debug_true(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="true")
    assert True == ActionInputs.get_debug()


def test_get_debug_false(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="false")
    assert False == ActionInputs.get_debug()


def test_get_debug_invalid_literal_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="1")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_debug()

    assert "'debug' must be a boolean ('true' or 'false')." in str(exc_info.value)


def test_validate_inputs_rejects_invalid_skip_unchanged_literal(mocker: MockerFixture):
    case = success_case.copy()
    patchers = apply_mocks(case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_skip_unchanged",
            side_effect=ValueError("'skip-unchanged' must be a boolean ('true' or 'false')."),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", "'skip-unchanged' must be a boolean ('true' or 'false').")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_rejects_invalid_evaluate_unchanged_literal(mocker: MockerFixture):
    case = success_case.copy()
    patchers = apply_mocks(case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_evaluate_unchanged",
            side_effect=ValueError("'evaluate-unchanged' must be a boolean ('true' or 'false')."),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", "'evaluate-unchanged' must be a boolean ('true' or 'false').")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_rejects_invalid_update_comment_literal(mocker: MockerFixture):
    case = success_case.copy()
    patchers = apply_mocks(case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_update_comment",
            side_effect=ValueError("'update-comment' must be a boolean ('true' or 'false')."),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", "'update-comment' must be a boolean ('true' or 'false').")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_rejects_invalid_debug_literal(mocker: MockerFixture):
    case = success_case.copy()
    patchers = apply_mocks(case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_debug",
            side_effect=ValueError("'debug' must be a boolean ('true' or 'false')."),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", "'debug' must be a boolean ('true' or 'false').")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


@pytest.mark.parametrize("legacy_value", ["true", "false"])
def test_validate_inputs_rejects_boolean_fail_on_threshold(mocker: MockerFixture, legacy_value):
    case = success_case.copy()
    patchers = apply_mocks(case, mocker)
    try:
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_fail_on_threshold",
            side_effect=ValueError("Boolean values for 'fail-on-threshold' are no longer supported."),
        )
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", "Boolean values for 'fail-on-threshold' are no longer supported.")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_get_baseline_paths(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_baseline_paths()


def test_get_baseline_paths_with_comment(mocker: MockerFixture):
    data = """
    test/path1
    test/path2      # another comment
    #test/path3
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert ["test/path1", "test/path2"] == ActionInputs.get_baseline_paths()


def test_get_baseline_paths_raw(mocker: MockerFixture):
    data = """
    test/path1
    test/path2
    """
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=data)
    assert data == ActionInputs.get_baseline_paths(raw=True)


_HEAD = "a" * 40
_OTHER_HEAD = "b" * 40
_HEAD_WARNING = "Head commit of PR #5 is unknown ({reason}); uncovered lines are listed without links."
_API_REASON = "pr-number input is set, but the API gave no valid head.sha"
_EVENT_REASON = "the event payload has no valid pull_request.head.sha"


def test_get_head_sha_uses_the_api_when_pr_number_input_is_set(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="5")
    gh = mocker.Mock(spec=GitHub)
    gh.get_pull_request_head_sha.return_value = _HEAD
    gh.get_head_sha_from_event.return_value = _OTHER_HEAD

    assert ActionInputs.get_head_sha(gh, 5) == _HEAD

    gh.get_pull_request_head_sha.assert_called_once_with(5)
    gh.get_head_sha_from_event.assert_not_called()


def test_get_head_sha_uses_the_event_payload_without_pr_number_input(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    gh = mocker.Mock(spec=GitHub)
    gh.get_head_sha_from_event.return_value = _HEAD

    assert ActionInputs.get_head_sha(gh, 5) == _HEAD

    gh.get_pull_request_head_sha.assert_not_called()


def test_get_head_sha_accepts_a_sha256_head(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    gh = mocker.Mock(spec=GitHub)
    gh.get_head_sha_from_event.return_value = "c" * 64

    assert ActionInputs.get_head_sha(gh, 5) == "c" * 64


def test_get_head_sha_never_reads_github_sha(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", _HEAD)
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    gh = mocker.Mock(spec=GitHub)
    gh.get_head_sha_from_event.return_value = None

    assert ActionInputs.get_head_sha(gh, 5) is None


@pytest.mark.parametrize(
    "bad_value",
    ["abc", "g" * 40, "a" * 41, "a" * 40 + "\n", "a" * 40 + "/../x"],
)
def test_get_head_sha_rejects_an_invalid_event_value_with_one_warning(
    mocker: MockerFixture, caplog: pytest.LogCaptureFixture, bad_value
):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    gh = mocker.Mock(spec=GitHub)
    gh.get_head_sha_from_event.return_value = bad_value

    with caplog.at_level(logging.WARNING, logger="jacoco_report.action_inputs"):
        assert ActionInputs.get_head_sha(gh, 5) is None

    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings == [_HEAD_WARNING.format(reason=_EVENT_REASON)]
    assert bad_value not in warnings[0]


def test_get_head_sha_warns_when_the_api_gives_no_sha(mocker: MockerFixture, caplog: pytest.LogCaptureFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="5")
    gh = mocker.Mock(spec=GitHub)
    gh.get_pull_request_head_sha.return_value = None

    with caplog.at_level(logging.WARNING, logger="jacoco_report.action_inputs"):
        assert ActionInputs.get_head_sha(gh, 5) is None

    warnings = [record.getMessage() for record in caplog.records if record.levelno == logging.WARNING]
    assert warnings == [_HEAD_WARNING.format(reason=_API_REASON)]


def _warning_records(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Messages of every WARNING record, from any logger."""
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_get_head_sha_unreadable_event_file_logs_one_warning(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv("INPUT_PR_NUMBER", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "missing.json"))
    caplog.set_level(logging.DEBUG)

    assert ActionInputs.get_head_sha(GitHub("fake_token"), 5) is None

    assert _warning_records(caplog) == [_HEAD_WARNING.format(reason=_EVENT_REASON)]


def test_get_head_sha_non_json_api_response_logs_one_warning(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("INPUT_PR_NUMBER", "5")
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock(status_code=200)
    response.json.side_effect = ValueError("not json")
    mocker.patch("requests.Session.get", return_value=response)
    caplog.set_level(logging.DEBUG)

    assert ActionInputs.get_head_sha(GitHub("fake_token"), 5) is None

    assert _warning_records(caplog) == [_HEAD_WARNING.format(reason=_API_REASON)]


def test_get_head_sha_failed_api_request_logs_one_warning(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("INPUT_PR_NUMBER", "5")
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch("requests.Session.get", side_effect=requests.ConnectionError("network down"))
    caplog.set_level(logging.DEBUG)

    assert ActionInputs.get_head_sha(GitHub("fake_token"), 5) is None

    assert _warning_records(caplog) == [_HEAD_WARNING.format(reason=_API_REASON)]


def test_get_pr_number(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="123")
    gh = mocker.Mock(spec=GitHub)
    assert ActionInputs.get_pr_number(gh) == 123

    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=None)
    gh.get_pr_number.return_value = 456
    assert ActionInputs.get_pr_number(gh) == 456

    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=None)
    gh.get_pr_number.return_value = None
    mock_logger = mocker.patch("jacoco_report.action_inputs.logger")
    assert ActionInputs.get_pr_number(gh) is None
    mock_logger.error.assert_called_once_with("The PR number not detected.")

    # Test invalid non-numeric pr_input
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="not_a_number")
    gh = mocker.Mock(spec=GitHub)
    gh.get_pr_number.return_value = None
    mock_logger = mocker.patch("jacoco_report.action_inputs.logger")
    assert ActionInputs.get_pr_number(gh) is None
    mock_logger.error.assert_called_once_with("'pr-number' input '%s' is not a valid integer.", "not_a_number")


def test_get_metric(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="branch")
    assert ActionInputs.get_metric() == "branch"


def test_get_event_name(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="push")
    assert ActionInputs.get_event_name() == "push"


@pytest.mark.parametrize(
    "action_path, expected_ref",
    [
        ("/home/runner/work/_actions/MoranaApps/jacoco-report/v3", "v3"),
        (
            "/home/runner/work/_actions/MoranaApps/jacoco-report/3f2a9c1d8e7b6a5f4e3d2c1b0a9f8e7d6c5b4a39",
            "3f2a9c1d8e7b6a5f4e3d2c1b0a9f8e7d6c5b4a39",
        ),
        ("/home/runner/work/_actions/MoranaApps/jacoco-report/feature/x", "feature/x"),
        ("/Users/runner/work/_actions/MoranaApps/jacoco-report/v3.0.0", "v3.0.0"),
        ("/home/runner/work/jacoco-report/jacoco-report", ""),
        ("", ""),
    ],
)
def test_get_action_ref_parses_ref_from_action_path(monkeypatch, action_path, expected_ref):
    if action_path:
        monkeypatch.setenv("GITHUB_ACTION_PATH", action_path)
    else:
        monkeypatch.delenv("GITHUB_ACTION_PATH", raising=False)
    assert ActionInputs.get_action_ref() == expected_ref


# --- Issue 6: whitespace-only paths ---
def test_validate_inputs_paths_whitespace_only_allowed_without_groups(mocker: MockerFixture):
    case = success_case.copy()
    case["get_paths"] = "  \n  "
    case["get_report_groups"] = ""

    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_paths",
            side_effect=lambda raw=False: "  \n  " if raw else [],
        )

        ActionInputs.validate_inputs()

        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_paths_whitespace_only_allowed_with_groups(mocker: MockerFixture):
    case = success_case.copy()
    case["get_paths"] = "  \n  "
    case["get_report_groups"] = "- name: g1\n  paths: ['**']"

    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        mocker.patch(
            "jacoco_report.action_inputs.ActionInputs.get_paths",
            side_effect=lambda raw=False: "  \n  " if raw else [],
        )

        ActionInputs.validate_inputs()

        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


# --- Issue 7: yaml.YAMLError handling ---
def test_get_report_groups_yaml_syntax_error_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="invalid: yaml: [")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "is not valid YAML" in str(exc_info.value)


# --- Issue 8: entry validation in get_report_groups ---
def test_get_report_groups_entry_not_mapping_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value='["not-a-dict"]')

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "mapping" in str(exc_info.value).lower() or "dict" in str(exc_info.value).lower()


def test_get_report_groups_missing_name_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="- paths: ['**']")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "name" in str(exc_info.value).lower()


def test_get_report_groups_missing_paths_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="- name: g1")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "paths" in str(exc_info.value).lower()


def test_get_report_groups_paths_not_list_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="- name: g1\n  paths: single-string")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "list" in str(exc_info.value).lower()


def test_get_report_groups_empty_paths_raises_value_error(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="- name: g1\n  paths: []")

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "non-empty" in str(exc_info.value).lower() or "empty" in str(exc_info.value).lower()


def test_get_report_groups_invalid_threshold_format_raises_value_error(mocker: MockerFixture):
    mocker.patch(
        "jacoco_report.action_inputs.get_action_input", return_value="- name: g1\n  paths: ['**']\n  thresholds: '80'"
    )

    with pytest.raises(ValueError) as exc_info:
        ActionInputs.get_report_groups(raw=False)

    assert "thresholds" in str(exc_info.value).lower()
    assert "o*a*p" in str(exc_info.value).lower()


def test_get_report_groups_normalizes_name_and_paths(mocker: MockerFixture):
    yaml_input = "- name: '  backend  '\n  paths:\n    - '  backend/**/jacoco.xml  '\n  thresholds: 80*70*60"
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=yaml_input)

    groups = ActionInputs.get_report_groups()

    assert len(groups) == 1
    assert groups[0].name == "backend"
    assert groups[0].paths == ["backend/**/jacoco.xml"]


def test_get_report_groups_normalizes_baseline_paths(mocker: MockerFixture):
    yaml_input = (
        "- name: backend\n"
        "  paths:\n"
        "    - backend/**/jacoco.xml\n"
        "  baseline-paths:\n"
        "    - '  baseline/**/jacoco.xml  '"
    )
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=yaml_input)

    groups = ActionInputs.get_report_groups()

    assert len(groups) == 1
    assert groups[0].baseline_paths == ["baseline/**/jacoco.xml"]


failure_cases_defaults = [
    # ("get_token", ""),    # There are no defaults for token, it must be provided.
    # ("get_paths", ""),    # There are no defaults for paths, it must be provided.
    ("get_exclude_paths", []),
    ("get_title", "JaCoCo Coverage Report"),
    ("get_metric", MetricTypeEnum.INSTRUCTION),
    ("get_comment_level", CommentLevelEnum.FULL),
    ("get_report_groups", []),
    ("get_skip_unchanged", False),
    ("get_evaluate_unchanged", True),
    ("get_update_comment", True),
    ("get_pass_symbol", "✅"),
    ("get_fail_symbol", "❌"),
    (
        "get_fail_on_threshold",
        [
            FailOnThresholdEnum.OVERALL,
            FailOnThresholdEnum.CHANGED_FILES_AVERAGE,
            FailOnThresholdEnum.PER_CHANGED_FILE,
            FailOnThresholdEnum.CHANGED_LINES,
        ],
    ),
    ("get_max_decrease", 0.0),
    ("get_debug", False),
    ("get_global_thresholds", (0.0, 0.0)),
    ("get_global_overall_threshold", 0.0),
    ("get_global_changed_files_average_threshold", 0.0),
]


@pytest.mark.parametrize("method, expected_value", failure_cases_defaults)
def test_validate_inputs_default(method, expected_value, mocker: MockerFixture):
    case = success_case.copy()
    case.pop(method)

    if method in ("get_global_overall_threshold", "get_global_changed_files_average_threshold"):
        case["get_global_thresholds"] = (0.0, 0.0)

    patchers = apply_mocks(case, mocker)
    try:
        # ActionInputs.validate_inputs()
        assert getattr(ActionInputs, method)() == expected_value
    finally:
        stop_mocks(patchers)


def test_validate_inputs_allows_empty_paths_when_report_groups_configured(mocker: MockerFixture):
    case = success_case.copy()
    case["get_paths"] = ""
    case["get_report_groups"] = "- name: group1\n  paths: ['**/jacoco.xml']"

    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_allows_empty_paths_when_report_groups_not_configured(mocker: MockerFixture):
    case = success_case.copy()
    case["get_paths"] = ""
    case["get_report_groups"] = ""

    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()

        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_allows_empty_paths_when_report_groups_is_empty_yaml_list(mocker: MockerFixture):
    case = success_case.copy()
    case["get_paths"] = ""
    case["get_report_groups"] = "[]"

    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()

        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


# ---------------------------------------------------------------------------
# global-overall-scope
# ---------------------------------------------------------------------------


def test_get_global_overall_scope_default(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="all")
    assert ActionInputs.get_global_overall_scope() == "all"


def test_get_global_overall_scope_groups_only(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="groups-only")
    assert ActionInputs.get_global_overall_scope() == "groups-only"


def test_get_global_overall_scope_strips_and_lowercases(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="  ALL  ")
    assert ActionInputs.get_global_overall_scope() == "all"


def test_validate_inputs_accepts_all_scope(mocker: MockerFixture):
    case = success_case.copy()
    case["get_global_overall_scope"] = "all"
    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_accepts_groups_only_scope(mocker: MockerFixture):
    case = success_case.copy()
    case["get_global_overall_scope"] = "groups-only"
    patchers = apply_mocks(case, mocker)
    try:
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_rejects_invalid_global_overall_scope(mocker: MockerFixture):
    case = success_case.copy()
    case["get_global_overall_scope"] = "invalid"
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_error.assert_any_call("%s", "'global-overall-scope' must be 'all' or 'groups-only'.")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


# get_ca_bundle


@pytest.mark.parametrize(
    "raw_value, expected",
    [
        ("/etc/ssl/corp-ca.pem", "/etc/ssl/corp-ca.pem"),
        ("  /etc/ssl/corp-ca.pem \n", "/etc/ssl/corp-ca.pem"),
        ("", ""),
        ("   ", ""),
    ],
)
def test_get_ca_bundle(raw_value, expected, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=raw_value)
    assert ActionInputs.get_ca_bundle() == expected


def test_validate_inputs_rejects_missing_ca_bundle_file(tmp_path, mocker: MockerFixture):
    missing = str(tmp_path / "missing.pem")
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch.object(ActionInputs, "get_ca_bundle", return_value=missing)
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_any_call("%s", f"'ca-bundle' must be a path to an existing PEM file: '{missing}'.")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_accepts_existing_ca_bundle_file(tmp_path, mocker: MockerFixture):
    pem = tmp_path / "corp-ca.pem"
    pem.write_text("-----BEGIN CERTIFICATE-----\n", encoding="utf-8")
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch.object(ActionInputs, "get_ca_bundle", return_value=str(pem))
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_not_called()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_accepts_unset_ca_bundle(mocker: MockerFixture):
    patchers = apply_mocks(success_case, mocker)
    try:
        mocker.patch.object(ActionInputs, "get_ca_bundle", return_value="")
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")

        ActionInputs.validate_inputs()

        mock_error.assert_not_called()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


# ---------------------------------------------------------------------------
# report-target
# ---------------------------------------------------------------------------


def test_get_report_target_default_is_comment(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="comment")
    assert ActionInputs.get_report_target() == ReportTargetEnum.COMMENT


@pytest.mark.parametrize("value", ["comment", "summary", "both"])
def test_get_report_target_returns_each_valid_value(mocker: MockerFixture, value):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=value)
    assert ActionInputs.get_report_target() == value


def test_get_report_target_strips_and_lowercases(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="  SUMMARY \n")
    assert ActionInputs.get_report_target() == ReportTargetEnum.SUMMARY


def test_get_report_target_empty_value_means_comment(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="   ")
    assert ActionInputs.get_report_target() == ReportTargetEnum.COMMENT


def test_get_report_target_reads_the_input_with_default_comment(mocker: MockerFixture):
    mock_get = mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="comment")
    ActionInputs.get_report_target()
    mock_get.assert_called_once_with("report-target", "comment")


@pytest.mark.parametrize("value", ["comment", "summary", "both"])
def test_validate_inputs_accepts_report_target(mocker: MockerFixture, value):
    case = success_case.copy()
    case["get_report_target"] = value
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_error.assert_not_called()
        mock_exit.assert_not_called()
    finally:
        stop_mocks(patchers)


def test_validate_inputs_rejects_invalid_report_target(mocker: MockerFixture):
    case = success_case.copy()
    case["get_report_target"] = "pr"
    patchers = apply_mocks(case, mocker)
    try:
        mock_error = mocker.patch("jacoco_report.action_inputs.logger.error")
        mock_exit = mocker.patch("sys.exit")
        ActionInputs.validate_inputs()
        mock_error.assert_any_call("%s", "'report-target' must be one of: 'comment', 'summary', 'both'.")
        mock_exit.assert_called_once_with(1)
    finally:
        stop_mocks(patchers)


def test_validate_inputs_logs_report_target_value(mocker: MockerFixture):
    case = success_case.copy()
    case["get_report_target"] = "summary"
    patchers = apply_mocks(case, mocker)
    try:
        mock_info = mocker.patch("jacoco_report.action_inputs.logger.info")
        ActionInputs.validate_inputs()
        logged = mock_info.call_args_list[0].args
        assert "Report target: %s\n" in logged[0]
        assert "summary" in logged
    finally:
        stop_mocks(patchers)


BASELINE_SHA = "0123456789abcdef0123456789abcdef01234567"
BASELINE_SHA_256 = BASELINE_SHA + "0123456789abcdef01234567"
BASELINE_METADATA = "baseline/metadata.json"


def test_get_baseline_sha_strips_surrounding_whitespace(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=f"  {BASELINE_SHA}\n")
    assert ActionInputs.get_baseline_sha() == BASELINE_SHA


def test_get_baseline_sha_defaults_to_empty(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value="")
    assert ActionInputs.get_baseline_sha() == ""


def test_get_baseline_metadata_path_strips_surrounding_whitespace(mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.get_action_input", return_value=f" {BASELINE_METADATA} \n")
    assert ActionInputs.get_baseline_metadata_path() == BASELINE_METADATA


@pytest.mark.parametrize(
    "sha, path, expected_errors",
    [
        pytest.param("", "", [], id="neither-set"),
        pytest.param(BASELINE_SHA, BASELINE_METADATA, [], id="both-set-40-hex"),
        pytest.param(BASELINE_SHA_256, BASELINE_METADATA, [], id="both-set-64-hex"),
        pytest.param(BASELINE_SHA.upper(), BASELINE_METADATA, [], id="upper-case-hex-accepted"),
        pytest.param(
            BASELINE_SHA,
            "",
            ["'baseline-sha' and 'baseline-metadata-path' must be set together, or both left empty."],
            id="only-sha-set",
        ),
        pytest.param(
            "",
            BASELINE_METADATA,
            ["'baseline-sha' and 'baseline-metadata-path' must be set together, or both left empty."],
            id="only-path-set",
        ),
        pytest.param(
            "abc1234",
            BASELINE_METADATA,
            ["'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters)."],
            id="short-sha",
        ),
        pytest.param(
            BASELINE_SHA + "0",
            BASELINE_METADATA,
            ["'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters)."],
            id="41-characters",
        ),
        pytest.param(
            "g" * 40,
            BASELINE_METADATA,
            ["'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters)."],
            id="not-hex",
        ),
        pytest.param(
            BASELINE_SHA_256 + "0",
            BASELINE_METADATA,
            ["'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters)."],
            id="65-characters",
        ),
    ],
)
def test_validate_baseline_verification(sha, path, expected_errors, mocker: MockerFixture):
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_baseline_sha", return_value=sha)
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_baseline_metadata_path", return_value=path)
    assert ActionInputs._validate_baseline_verification() == expected_errors


def test_validate_inputs_logs_baseline_verification(mocker: MockerFixture, caplog):
    case = success_case.copy()
    case["get_baseline_sha"] = BASELINE_SHA
    case["get_baseline_metadata_path"] = BASELINE_METADATA
    patchers = apply_mocks(case, mocker)
    try:
        caplog.set_level(logging.INFO, logger="jacoco_report.action_inputs")
        ActionInputs.validate_inputs()
        assert f"Baseline SHA: {BASELINE_SHA}" in caplog.text
        assert f"Baseline metadata path: {BASELINE_METADATA}" in caplog.text
    finally:
        stop_mocks(patchers)
