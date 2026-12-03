# JaCoCo Report GitHub Action — Developer Guide

- [Project Setup](#project-setup)
- [Branch Naming Convention](#branch-naming-convention)
- [Run Scripts Locally](#run-scripts-locally)
- [Run Pylint Check Locally](#run-pylint-check-locally)
- [Run Black Tool Locally](#run-black-tool-locally)
- [Run Mypy Locally](#run-mypy-locally)
- [Run Tests](#run-tests)
  - [Unit Tests](#unit-tests)
  - [Integration Tests (offline)](#integration-tests-offline)
  - [Live Integration Tests](#live-integration-tests)
  - [Action Self-Test (CI only)](#action-self-test-ci-only)
  - [Regenerate Golden Snapshots](#regenerate-golden-snapshots)
- [Code Coverage](#code-coverage)
- [Releasing](#releasing)

---

## Project Setup

### Prepare the Environment

```shell
python3 --version   # Python 3.11+ required
```

### Set Up Python Virtual Environment

```shell
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

---

## Update Dependencies

- Runtime dependencies (installed into callers' jobs): list top-level pins in `requirements.in`. The
  hash-checked lock `requirements.txt` is generated; never edit it by hand.
- Dev tools: pin them in `requirements-dev.txt` (not hashed; it starts with `-r requirements.in`).
- After changing `requirements.in`, regenerate the lock from the repo root with Python 3.11. The command needs
  `uv` (`uv` fetches Python 3.11 and pip-tools itself; `make setup` does not install it). Or, in a Python 3.11
  venv with `pip install pip-tools`, run the `pip-compile` part alone:

  ```shell
  uvx --python 3.11 --from pip-tools pip-compile --generate-hashes --output-file=requirements.txt requirements.in
  # or, in the pip-tools venv:
  pip-compile --generate-hashes --output-file=requirements.txt requirements.in
  ```

- Renovate opens runtime updates as PRs that never automerge. Review and merge them by hand. Dev-tool
  minor and patch updates automerge once you approve them; nothing in CI approves a PR. GitHub Actions bumps (any PR changing `.github/workflows/`) also
  never automerge and need a manual review and merge; they open only after a 7-day wait. See `CONTEXT.md` →
  "Invariants and gotchas".

---

## Branch Naming Convention

| Type | Pattern | Example |
|------|---------|---------|
| Feature | `feature/<issue-number>-<short-description>` | `feature/112-skip-unchanged-filter` |
| Bug fix | `fix/<issue-number>-<short-description>` | `fix/95-remove-pylint-disables` |
| Docs | `docs/<short-description>` | `docs/update-developer-md` |
| Chore | `chore/<short-description>` | `chore/add-fixture-factories` |
| Spike | `spike/<issue-number>-<short-description>` | `spike/71-auto-detect-modules` |

---

## Run Scripts Locally

Create a shell script in the project root to simulate a GitHub Actions run locally.

### Create the Shell Script

```shell
touch run_script.sh
chmod +x run_script.sh
```

### Minimal script (no groups)

```bash
#!/bin/sh

# INPUT_TOKEN must be provided externally, e.g.:
export INPUT_PATHS="**/jacoco.xml"
export INPUT_EXCLUDE_PATHS=""
export INPUT_GLOBAL_THRESHOLDS="80*70*0"
export INPUT_REPORT_THRESHOLDS_DEFAULT="0*0*60"
export INPUT_TITLE="JaCoCo Coverage Report"
export INPUT_PR_NUMBER="1"
export INPUT_METRIC="instruction"
export INPUT_COMMENT_LEVEL="full"
export INPUT_REPORT_GROUPS=""
export INPUT_SKIP_UNCHANGED="false"
export INPUT_EVALUATE_UNCHANGED="true"
export INPUT_BASELINE_PATHS=""
export INPUT_UPDATE_COMMENT="false"
export INPUT_FAIL_ON_THRESHOLD="overall,changed-files-average,per-changed-file,changed-lines"
export INPUT_MAX_DECREASE="0.0"
export INPUT_CHANGED_LINES_THRESHOLD="0"
export INPUT_PASS_SYMBOL="✅"
export INPUT_FAIL_SYMBOL="❌"
export INPUT_DEBUG="false"
export INPUT_CA_BUNDLE=""

# Required GitHub context variables
export GITHUB_REPOSITORY="MoranaApps/jacoco-report-dev"
export GITHUB_EVENT_NAME="pull_request"

python3 main.py
```

### Script with report groups

```bash
#!/bin/sh

# INPUT_TOKEN must be provided externally, e.g.:
export INPUT_GLOBAL_THRESHOLDS="80*70*0"
export INPUT_REPORT_THRESHOLDS_DEFAULT="75*60*0"
export INPUT_COMMENT_LEVEL="full"
export INPUT_REPORT_GROUPS="
- name: backend
  paths:
    - backend/**/jacoco.xml
  thresholds: '80*70*60'
- name: frontend
  paths:
    - frontend/**/jacoco.xml
  thresholds: '75*65*50'
"
export INPUT_SKIP_UNCHANGED="false"
export INPUT_EVALUATE_UNCHANGED="true"
export INPUT_PR_NUMBER="1"
export INPUT_UPDATE_COMMENT="false"
export INPUT_FAIL_ON_THRESHOLD="overall,changed-files-average,per-changed-file,changed-lines"
export INPUT_MAX_DECREASE="0.0"
export INPUT_CHANGED_LINES_THRESHOLD="0"
export INPUT_PASS_SYMBOL="✅"
export INPUT_FAIL_SYMBOL="❌"
export INPUT_DEBUG="true"
export INPUT_CA_BUNDLE=""

export GITHUB_REPOSITORY="MoranaApps/jacoco-report-dev"
export GITHUB_EVENT_NAME="pull_request"

python3 main.py
```

### Run the Script

```shell
./run_script.sh
```

---

## Run Pylint Check Locally

This project uses [Pylint](https://pypi.org/project/pylint/) for static code analysis.
Configuration is in `.pylintrc`. The gate is **no messages**: `fail-under=10` makes pylint exit non-zero on any
message, matching CI's gate.

```shell
pylint $(git ls-files '*.py')
```

To lint a single file:

```shell
pylint jacoco_report/jacoco_report.py
```

Expected output on a clean run (no messages, exit code 0):

```text
------------------------------------------------------------------
Your code has been rated at 10.00/10
```

---

## Run Black Tool Locally

This project uses [Black](https://github.com/psf/black) for code formatting (line length 120,
target Python 3.11). Configuration is in `pyproject.toml`.

Check formatting without modifying files:

```shell
black --check $(git ls-files '*.py')
```

Apply formatting:

```shell
black $(git ls-files '*.py')
```

---

## Run Mypy Locally

This project uses [mypy](https://mypy.readthedocs.io/) for static type checking.
Configuration is in `pyproject.toml`.

```shell
mypy .
```

All source files, including `tests/`, must pass with zero errors before merging.

---

## Run Tests

### Unit Tests

Unit tests cover individual functions and classes in isolation.

```shell
pytest tests/unit/
```

Run a specific test:

```shell
pytest tests/unit/evaluator/test_coverage_evaluator.py::test_evaluate_overall_coverage
```

### Integration Tests (offline)

Integration tests exercise the full action pipeline without a GitHub token.
They use fixture XML files from `tests/data/` and `tests/data_baseline/`.

```shell
pytest tests/integration/ --ignore=tests/integration/live
```

These tests include:

- **Golden snapshot tests** (`test_golden_snapshots.py`): assert that the generated PR comment
  matches a stored golden file in `tests/integration/fixtures/`.
- **Matrix tests** (`test_matrix_skip_unchanged_comment_level.py`): verify all
  `skip-unchanged` × `comment-level` combinations (12 cases).

### Live Integration Tests

Live tests post a real comment to a GitHub PR and require `GITHUB_TOKEN`, `GITHUB_REPOSITORY`,
and a PR-shaped `GITHUB_REF` (`refs/pull/<n>/merge`).
They are skipped automatically on forks.

```shell
GITHUB_TOKEN=ghp_... \
GITHUB_REPOSITORY=owner/repo \
GITHUB_REF=refs/pull/123/merge \
pytest tests/integration/live/
```

In CI these run only when `github.event.pull_request.head.repo.full_name == github.repository`.

### Action Self-Test (CI only)

The `self-test` job in `.github/workflows/static_analysis_and_tests.yml` runs the composite action
itself (`uses: ./`) on ubuntu for every pull request, so a break in `action.yml` (install step, input
pass-through, output mapping) fails CI instead of reaching users. It runs read-only
(`comment-level: none`, `update-comment: false`), so it also runs on fork PRs, and asserts exact
output values computed from fixture XMLs in `tests/data/test_project/`. If you change those fixtures,
update the expected values in the job's "Assert action outputs" step.

The job also runs the action once more with `report-target: summary`, `comment-level: full`, the default
`update-comment` and the title `Self-test job summary`. This run makes no comment API call, so it needs no write
permission. The assert step checks that this step's outcome is `success` and that its outputs equal those of the
first run. The summary content can only be checked by hand in the run's UI (Actions → run → Summary), because each
step gets its own summary file.

### Regenerate Golden Snapshots

When the PR comment output intentionally changes (e.g. after a feature update), regenerate the
golden snapshot files instead of manually editing them:

```shell
WRITE_SNAPSHOTS=1 pytest tests/integration/test_golden_snapshots.py
```

This writes the current action output to `tests/integration/fixtures/snapshot_*.md`.
Commit the updated files alongside your feature change.

---

## Code Coverage

This project uses [pytest-cov](https://pypi.org/project/pytest-cov/). The minimum coverage
threshold is **80 %** (measured over `tests/unit/` and `tests/integration/` combined,
excluding `tests/integration/live/`).

Generate a coverage report:

```shell
pytest --cov=. tests/ --ignore=tests/integration/live --cov-fail-under=80 --cov-report=html -vv
```

Open the report:

```shell
open htmlcov/index.html
```

Full local QA gate (stricter single command):

```shell
pytest --cov=. tests/ --ignore=tests/integration/live --cov-fail-under=80 && \
pylint $(git ls-files '*.py') && \
black --check $(git ls-files '*.py') && \
mypy .
```

---

## Releasing

This project uses GitHub Actions for release draft creation via `.github/workflows/release_draft.yml`.

1. **Trigger the workflow** — run `release_draft.yml` via `workflow_dispatch`.
2. **Review the draft release** — add a title, description, and changelog notes.
3. **Publish the release** — once the draft is finalised, publish it.

The `v3` tag is moved automatically by `.github/workflows/update-v3-tag.yml` when a `v3.*`
release is published. v2 is no longer maintained, so the `v2` tag stays at `v2.1.3`.
