"""
`docs/examples/*.yml` keep working: every `MoranaApps/jacoco-report` step uses only inputs that `action.yml`
defines, and its `with:` values pass `ActionInputs` validation. Nothing else in CI reads these files.
"""

import logging
import os
import re
from pathlib import Path
from typing import Any, Optional

import pytest
import yaml

from jacoco_report.action_inputs import ActionInputs

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = sorted((REPO_ROOT / "docs" / "examples").glob("*.yml"))
ACTION_INPUTS: dict[str, dict[str, Any]] = yaml.safe_load((REPO_ROOT / "action.yml").read_text(encoding="utf-8"))[
    "inputs"
]

ACTION_USES = "MoranaApps/jacoco-report@"
MAJOR_TAG = re.compile(r"v\d+")
EXPRESSION = re.compile(r"\$\{\{\s*(?P<expression>.*?)\s*\}\}")
FULL_SHA = "0123456789abcdef0123456789abcdef01234567"
# What the runner puts in for each expression an example may use in `with:`. Any other expression fails the test,
# so a new one is added here together with a value that passes validation.
EXPRESSION_VALUES = {
    "github.token": "ghs_exampletoken",
    "github.event.pull_request.base.sha": FULL_SHA,
    "github.workspace": "/home/runner/work/repo/repo",
}


def _action_steps(workflow: dict[str, Any]) -> list[dict[str, Any]]:
    steps = [step for job in workflow["jobs"].values() for step in job.get("steps", [])]
    return [step for step in steps if str(step.get("uses", "")).startswith(ACTION_USES)]


def _input_value(value: Any, errors: list[str]) -> str:
    """The string the runner hands the action for a `with:` value or a default: expressions filled in."""
    if value is None:
        return ""
    text = str(value).lower() if isinstance(value, bool) else str(value)

    def substitute(match: re.Match[str]) -> str:
        expression = match.group("expression")
        if expression not in EXPRESSION_VALUES:
            errors.append(f"unknown expression `{match.group(0)}`: add it to EXPRESSION_VALUES")
            return ""
        return EXPRESSION_VALUES[expression]

    return EXPRESSION.sub(substitute, text)


def _validation_errors(
    inputs: dict[str, str], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> list[str]:
    """The errors `ActionInputs.validate_inputs` logs for these `INPUT_*` values."""
    for name in [name for name in os.environ if name.startswith("INPUT_")]:
        monkeypatch.delenv(name)
    for name, value in inputs.items():
        monkeypatch.setenv(f"INPUT_{name.replace('-', '_').upper()}", value)

    # The CA file is on the runner image, not in this checkout: only its path is checked here.
    ca_bundle = inputs["ca-bundle"]
    real_isfile = os.path.isfile
    monkeypatch.setattr(os.path, "isfile", lambda path: bool(ca_bundle) and path == ca_bundle or real_isfile(path))

    caplog.clear()
    with caplog.at_level(logging.ERROR):
        try:
            ActionInputs.validate_inputs()
        except SystemExit:
            pass  # invalid inputs exit; the messages are in the log
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR]


def example_errors(path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> list[str]:
    """Every problem in the workflow at `path`; empty when it is a valid example."""
    steps = _action_steps(yaml.safe_load(path.read_text(encoding="utf-8")))
    if not steps:
        return [f"no step uses {ACTION_USES}<major tag>"]

    errors: list[str] = []
    for step in steps:
        if not MAJOR_TAG.fullmatch(step["uses"].removeprefix(ACTION_USES)):
            errors.append(f"`{step['uses']}` is not pinned by a major tag such as @v3")

        given = step.get("with") or {}
        unknown = sorted(set(given) - set(ACTION_INPUTS))
        if unknown:
            errors.append(f"inputs not defined in action.yml: {', '.join(unknown)}")

        # The runner sets every declared input: the example's value, else the default from action.yml.
        inputs = {
            name: _input_value(given[name] if name in given else spec.get("default", ""), errors)
            for name, spec in ACTION_INPUTS.items()
        }
        errors.extend(_validation_errors(inputs, monkeypatch, caplog))
    return errors


def _write_example(tmp_path: Path, with_values: Optional[dict[str, Any]], uses: str = f"{ACTION_USES}v3") -> Path:
    step: dict[str, Any] = {"uses": uses}
    if with_values is not None:
        step["with"] = with_values
    workflow = {
        "name": "Coverage",
        "on": "pull_request",
        "jobs": {"coverage": {"runs-on": "ubuntu-latest", "steps": [step]}},
    }
    path = tmp_path / "example.yml"
    path.write_text(yaml.safe_dump(workflow), encoding="utf-8")
    return path


def test_examples_are_found():
    assert EXAMPLES, "docs/examples/*.yml matched nothing, so the parametrized test below would run no case"


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda path: path.name)
def test_example_uses_only_inputs_the_action_accepts(example, monkeypatch, caplog):
    assert example_errors(example, monkeypatch, caplog) == []


def test_a_downloaded_baseline_is_the_run_of_the_base_commit():
    """`gh run list` without `--commit` takes the latest master run, which may be another commit than the PR's base:
    `baseline-sha` then does not match and `no-decrease` is skipped, so a coverage drop passes."""
    offenders = [
        path.name
        for path in EXAMPLES
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values()
        for step in job.get("steps", [])
        if "gh run list" in step.get("run", "") and "--commit" not in step["run"]
    ]

    assert not offenders, f"gh run list in these examples does not filter by --commit: {', '.join(offenders)}"


def test_readme_links_every_example():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")

    missing = [path.name for path in EXAMPLES if f"docs/examples/{path.name}" not in readme]

    assert not missing, f"README.md → Examples has no row for: {', '.join(missing)}"


def test_a_valid_example_has_no_errors(tmp_path, monkeypatch, caplog):
    path = _write_example(
        tmp_path,
        {
            "baseline-paths": "baseline/master/**/jacoco.xml",
            "baseline-sha": "${{ github.event.pull_request.base.sha }}",
            "baseline-metadata-path": "baseline/master/baseline-metadata.json",
            "fail-on-threshold": "overall,no-decrease",
            "update-comment": True,
            "ca-bundle": "/etc/ssl/certs/corp-root-ca.pem",
        },
    )

    assert example_errors(path, monkeypatch, caplog) == []


@pytest.mark.parametrize(
    ("with_values", "expected"),
    [
        pytest.param(
            {"fail-on-treshold": "overall"},
            "inputs not defined in action.yml: fail-on-treshold",
            id="input-missing-from-action-yml",
        ),
        pytest.param(
            {"global-thresholds": "150*70"},
            "'global-thresholds' overall value must be a float between 0 and 100",
            id="threshold-out-of-range",
        ),
        pytest.param({"report-target": "pr"}, "'report-target' must be one of", id="value-outside-the-enum"),
        pytest.param({"fail-on-threshold": "no-drop"}, "Unsupported threshold levels: no-drop", id="unknown-list-item"),
        pytest.param(
            {"baseline-sha": "${{ github.event.pull_request.base.sha }}"},
            "'baseline-sha' and 'baseline-metadata-path' must be set together",
            id="inputs-that-must-be-set-together",
        ),
        pytest.param(
            {"report-groups": "- name: backend"},
            "must have a non-empty 'paths' list",
            id="report-group-without-paths",
        ),
        pytest.param({"title": "${{ secrets.TITLE }}"}, "unknown expression", id="expression-without-a-value"),
    ],
)
def test_a_broken_example_fails(tmp_path, monkeypatch, caplog, with_values, expected):
    path = _write_example(tmp_path, with_values)

    errors = example_errors(path, monkeypatch, caplog)

    assert any(expected in error for error in errors), errors


def test_an_example_pinned_to_a_branch_fails(tmp_path, monkeypatch, caplog):
    path = _write_example(tmp_path, None, uses=f"{ACTION_USES}master")

    errors = example_errors(path, monkeypatch, caplog)

    assert any("is not pinned by a major tag" in error for error in errors), errors


def test_a_workflow_without_the_action_fails(tmp_path, monkeypatch, caplog):
    path = _write_example(tmp_path, None, uses="actions/checkout@v7")

    errors = example_errors(path, monkeypatch, caplog)

    assert any("no step uses" in error for error in errors), errors
