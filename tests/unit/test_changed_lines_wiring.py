import os

from pytest_mock import MockerFixture

from jacoco_report import jacoco_report as orchestrator_module
from jacoco_report.jacoco_report import JaCoCoReport
from jacoco_report.parser.jacoco_report_parser import JaCoCoReportParser
from tests.conftest import pr_files

_XML = os.path.join(os.getcwd(), "tests/data/module_c/target/jacoco_one_source_file.xml")
_KEY = "com/example/ExampleClass.java"


def test_run_builds_the_parser_with_the_lines_of_the_pr(jacoco_report: JaCoCoReport, mocker: MockerFixture) -> None:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_event_name", return_value="pull_request")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_run_id", return_value="")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_action_ref", return_value="")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_token", return_value="fake_token")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_title", return_value="Custom Title")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_metric", return_value="instruction")
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_comment_level", return_value="minimal")
    mocker.patch("jacoco_report.utils.github.GitHub.get_pr_number", return_value=35)
    mocker.patch.object(jacoco_report, "scan_jacoco_xml_files", return_value=[_XML])
    mocker.patch(
        "jacoco_report.utils.github.GitHub.get_pr_files",
        return_value=pr_files([_KEY], {_KEY: frozenset({5, 6})}),
    )
    mocker.patch("jacoco_report.utils.github.GitHub.get_comments", return_value=[])
    mocker.patch("jacoco_report.utils.github.GitHub.add_comment", return_value=None)
    spy = mocker.spy(orchestrator_module, "JaCoCoReportParser")

    jacoco_report.run()

    spy.assert_called_once_with([_KEY], {_KEY: frozenset({5, 6})})


def test_baseline_reports_get_no_changed_lines_while_current_reports_do(
    jacoco_report: JaCoCoReport, mocker: MockerFixture
) -> None:
    mocker.patch("jacoco_report.action_inputs.ActionInputs.get_baseline_paths", return_value=["base/**"])
    mocker.patch.object(jacoco_report, "scan_jacoco_xml_files", return_value=[_XML])
    parser = JaCoCoReportParser([_KEY], {_KEY: frozenset({5})})

    current = parser.parse(_XML).changed_files_coverage[_KEY]
    baseline_reports = jacoco_report._collect_baseline_reports(parser, [])
    baseline = baseline_reports[0].changed_files_coverage[_KEY]

    assert current.changed_lines == frozenset({5})
    assert baseline.changed_lines is None
    assert baseline.lines == current.lines
