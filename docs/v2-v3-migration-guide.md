# v2 → v3 Migration Guide

This guide covers every breaking change between v2.1.x and v3.0.0,
plus the v3.4.0 changes in section 9 and the default changes made within v3.x in section 10.
Each section shows a before/after workflow snippet and explains the new behaviour.

---

## Summary of breaking changes

| # | Area | v2 input | v3 replacement |
|---|------|----------|---------------|
| 1 | Threshold inputs | [`min-coverage-overall`](#1-threshold-inputs-mapping-in-v3) / [`min-coverage-changed-files`](#1-threshold-inputs-mapping-in-v3) / [`min-coverage-per-changed-file`](#1-threshold-inputs-mapping-in-v3) | `global-thresholds` (overall + changed-files-average) + `report-thresholds-default` or group `thresholds` (per-changed-file) |
| 2 | Comment verbosity | [`sensitivity`](#2-sensitivity--removed) | Removed — detail is always on |
| 3 | Comment mode | [`comment-mode`](#3-comment-mode--removed) | Removed — single comment always |
| 4 | Module grouping | [`modules`](#4-modules--modules-thresholds--report-groups) + [`modules-thresholds`](#4-modules--modules-thresholds--report-groups) | `report-groups` (YAML) |
| 5 | Unchanged reports | [`skip-unchanged`](#5-skip-unchanged--hides-unchanged-reports-breaking-semantic-change) | Reworked — hidden from comment rows, still evaluated by default |
| 6 | Threshold failure | [`fail-on-threshold: true/false`](#6-fail-on-threshold--list-form-only) | Deprecated — use list form |
| 7 | Comment detail level | [`comment-level: minimal/full`](#7-comment-level--expanded-option-set) | Expanded to six levels |
| 8 | Input expansion (v3.4.0) | [`$VAR`, `$(…)` in inputs](#8-input-values--no-longer-shell-expanded) | Not expanded — use `${{ … }}` expressions |
| 9 | Other v3.4.0 changes | [inputs not exported, no `.venv`, `PYTHONPATH` ignored](#9-other-caller-visible-changes-in-v340) | See section 9 |
| 10 | Default changes within v3.x | [`global-overall-scope` and `paths` defaults](#10-default-changes-within-v3x) | See section 10 |

---

## 1. Threshold inputs mapping in v3

In v3, overall and changed-files-average thresholds map to `global-thresholds`.
Per-changed-file thresholds map to `report-thresholds-default` (or per-group `thresholds`).

**v2:**
```yaml
- uses: MoranaApps/jacoco-report@v2
  with:
    token: ${{ secrets.GITHUB_TOKEN }}
    paths: '**/jacoco.xml'
    min-coverage-overall: '80'
    min-coverage-changed-files: '70'
    min-coverage-per-changed-file: '60'
```

**v3:**
```yaml
- uses: MoranaApps/jacoco-report@v3
  with:
    token: ${{ secrets.GITHUB_TOKEN }}
    paths: '**/jacoco.xml'
    global-thresholds: '80*70'
    report-thresholds-default: '0*0*60'
```

`global-thresholds` uses `overall*changed-files-average`.
Per-changed-file checks come from report/group thresholds.

---

## 2. `sensitivity` — removed

The `sensitivity` input (`detail` / `summary` / `minimal`) no longer exists.
Detail output is always produced. Remove the input from your workflow.

**v2:**
```yaml
    sensitivity: 'summary'
```

**v3:** Delete the `sensitivity` line. Use `comment-level` (see section 7) to control detail.

---

## 3. `comment-mode` — removed

The `comment-mode` input (`single` / `multi` / `module`) no longer exists.
A single unified PR comment is always produced.

**v2:**
```yaml
    comment-mode: 'single'
```

**v3:** Delete the `comment-mode` line.

---

## 4. `modules` + `modules-thresholds` → `report-groups`

Module grouping is replaced by the `report-groups` input, which takes an inline YAML block.
Each group defines its own paths, optional per-group thresholds, and optional baseline paths.

**v2:**
```yaml
    modules: |
      backend=backend/**/jacoco.xml
      frontend=frontend/**/jacoco.xml
    modules-thresholds: |
      backend=80*70*60
      frontend=75*65*50
```

**v3:**
```yaml
    report-groups: |
      - name: backend
        paths:
          - backend/**/jacoco.xml
        thresholds: '80*70*60'
      - name: frontend
        paths:
          - frontend/**/jacoco.xml
        thresholds: '75*65*50'
```

### Group fields

| Field | Required | Description |
|-------|----------|-------------|
| `name` | Yes | Group label shown in the PR comment |
| `paths` | Yes | List of glob patterns for JaCoCo XML files |
| `thresholds` | No | `overall*changed-files-average*per-changed-file`; missing fields fall back to `report-thresholds-default` |
| `baseline-paths` | No | Per-group baseline XMLs; overrides top-level `baseline-paths` for this group |

---

## 5. `skip-unchanged` — hides unchanged reports (breaking semantic change)

In v2, `skip-unchanged` hid reports with no changed files from the comment and left them out of the
per-report and per-module threshold violations.

In v3, `skip-unchanged` removes a report with no changed files from the comment rows. By default
(`evaluate-unchanged: 'true'`) it is still checked against the overall threshold, so it can fail the action.
If all reports are filtered, no comment is posted. See [skip-unchanged](inputs/skip-unchanged.md).

**v2:**
```yaml
    skip-unchanged: 'true'
    # Effect: unchanged reports were hidden from the comment and left out of the per-report and per-module violations.
```

**v3:**
```yaml
    skip-unchanged: 'true'
    # Effect: unchanged reports are hidden from the comment rows.
    # They still count toward the overall threshold (evaluate-unchanged defaults to 'true').
```

### `evaluate-unchanged` (new)

`evaluate-unchanged` decides whether filtered reports still count toward the threshold checks.
Its default, `'true'`, keeps them:

```yaml
    skip-unchanged: 'true'
    evaluate-unchanged: 'true'   # default; filtered reports still checked against the overall threshold
```

Set `evaluate-unchanged: 'false'` to exclude filtered reports from evaluation (equivalent to the simplest
v2 skip behaviour), unless `fail-unchanged` is in `fail-on-threshold`. Full rules:
[skip-unchanged](inputs/skip-unchanged.md).

---

## 6. `fail-on-threshold` — list form only

Boolean `true` / `false` values for `fail-on-threshold` are not supported in v3.
Use a comma- or newline-separated list, or `''` to disable threshold-based failure.

| v2 value | v3 equivalent | Meaning |
|----------|--------------|---------|
| `true` | `overall,changed-files-average,per-changed-file` | Fail on any threshold breach |
| `false` | `''` | Never fail on threshold breach |

**v2:**
```yaml
    fail-on-threshold: 'true'
```

**v3 (comma-separated):**
```yaml
  fail-on-threshold: 'overall,changed-files-average,per-changed-file'
```

To fail only on the overall dimension (global overall plus report/group overall checks):
```yaml
  fail-on-threshold: 'overall'
```

Note: `overall` is not global-only; report/group overall failures also fail the action.

To enforce threshold failures for unchanged reports filtered by `skip-unchanged: 'true'`, add `fail-unchanged`.
The value must list the other checks too ([fail-on-threshold](inputs/thresholds.md#fail-on-threshold)):
```yaml
  skip-unchanged: 'true'
  fail-on-threshold: 'overall,changed-files-average,per-changed-file,changed-lines,fail-unchanged'
```

To disable threshold-based failure entirely:
```yaml
  fail-on-threshold: ''
```

---

## 7. `comment-level` — expanded option set

v3 adds four new levels. The existing `minimal` and `full` levels are unchanged.

| Level | What is shown |
|-------|--------------|
| `none` | No comment. A stale comment with the same title is deleted when `update-comment: true` |
| `minimal` | Global summary table only |
| `full` | All tables (Global, Groups if configured, Reports, Changed files) *(default)* |
| `changed` | All tables; rows with no changed files are hidden |
| `failed` | All tables; only rows failing their threshold are shown |
| `failed-or-changed` | All tables; union of `changed` and `failed` row sets |

The job summary follows the same level. The full table of levels is in [comment-level](inputs/comment-level.md).

**v2:**
```yaml
    comment-level: 'full'
```

**v3 — suppress comment entirely:**
```yaml
    comment-level: 'none'
```

**v3 — show only failing rows:**
```yaml
    comment-level: 'failed'
```

**v3 — show rows with changes or failures:**
```yaml
    comment-level: 'failed-or-changed'
```

---

## 8. Input values — no longer shell-expanded

Up to v3.3.x (and in v2), the action passed inputs through bash,
so `$VAR`, `$(…)` and backticks in an input were expanded by accident.
From v3.4.0, each input reaches the action as an environment variable, and the value is used exactly as written.
Workflows pinned to `v3` pick this up automatically.
A workflow that relied on that expansion now fails quietly: `paths` finds no files, or `title` shows the literal text.

Replace the shell syntax with a GitHub expression, which the runner evaluates before the action starts:

| Before v3.4.0 | From v3.4.0 |
|----------------|----------------|
| `$GITHUB_WORKSPACE/**/jacoco.xml` | `${{ github.workspace }}/**/jacoco.xml` |
| `$RUNNER_TEMP/reports/jacoco.xml` | `${{ runner.temp }}/reports/jacoco.xml` |
| `$MY_VAR` (set in the workflow `env:` block) | `${{ env.MY_VAR }}` |
| `$(date +%F)` | Compute it in an earlier step, expose it as an output, and use `${{ steps.<id>.outputs.<name> }}` |

```yaml
    paths: ${{ github.workspace }}/**/jacoco.xml
```

## 9. Other caller-visible changes in v3.4.0

- **Inputs are no longer exported to later steps.** The action no longer writes its inputs (`INPUT_*`, including
  `token`) to `$GITHUB_ENV`. Later steps in your job no longer see them. To pass a value on, write the same
  `${{ … }}` expression in that step's `env:` or `with:`, or use an [output](../README.md#outputs) of this action.
- **No `.venv` in your workspace.** Each call creates a fresh virtual environment in a temporary directory:
  `$RUNNER_TEMP`, else `$TMPDIR`, else `/tmp`. Do not rely on `.venv/bin/python` or
  `source .venv/bin/activate` after the action. A later step that needs Python creates its own environment.
- **`PYTHONPATH` from your job is ignored by the action.** The action clears it for its own Python process.
  Other `PYTHON*` variables, such as `PYTHONIOENCODING` and `PYTHONUTF8`, are still honored.
  Nothing to change for the action; set `PYTHONPATH` only in the steps that need it.
- **macOS runners are no longer supported.** CI no longer tests the action on `macos-*`. Nothing blocks them, so an
  existing workflow keeps running, but a macOS-only problem won't be fixed. Move the job to an `ubuntu-*` runner.
- **Runtime dependencies are hash-checked.** `setup` installs the locked runtime packages with `--require-hashes`.
  A pip mirror set through `PIP_INDEX_URL` must serve PyPI's files unchanged; a mirror that rebuilds a package fails
  the hash check. Byte-identical proxies (Artifactory, Nexus, devpi) work.
- **A failed read of PR comments changes no comment.** With `update-comment: true`, if the action can't read the
  PR's comments, it logs an error, emits a `::warning::` annotation, and leaves them as they are, so the PR can show
  an older report while the job passes. The same warning is emitted when a comment add, update or delete fails. With
  `update-comment: false`, it no longer reads comments and always appends a new one.

---

## 10. Default changes within v3.x

- **`global-overall-scope` defaults to `all` (since v3.1.0).** With `report-groups`, the action also scans the
  top-level `paths` and counts the reports no group matches in the global overall number, with one warning line
  for each. Set `global-overall-scope: 'groups-only'` to keep the earlier behaviour. See
  [global-overall-scope](inputs/global-overall-scope.md).
- **`paths` defaults to `**/jacoco.xml` (since v3.1.0).** Before v3.1.0 it had no default. Leave `paths` unset to
  use the default. With `report-groups` and `global-overall-scope: all`, `paths: ''` turns off the top-level scan.
  See [paths](inputs/paths.md).

---

## Complete before/after example

### v2 workflow
```yaml
- uses: MoranaApps/jacoco-report@v2
  with:
    token: ${{ secrets.GITHUB_TOKEN }}
    paths: '**/jacoco.xml'
    min-coverage-overall: '80'
    min-coverage-changed-files: '70'
    min-coverage-per-changed-file: '60'
    sensitivity: 'detail'
    comment-mode: 'single'
    modules: |
      backend=backend/**/jacoco.xml
      frontend=frontend/**/jacoco.xml
    modules-thresholds: |
      backend=80*70*60
      frontend=75*65*50
    skip-unchanged: 'true'
    fail-on-threshold: 'true'
    comment-level: 'full'
```

### v3 workflow
```yaml
- uses: MoranaApps/jacoco-report@v3
  with:
    token: ${{ secrets.GITHUB_TOKEN }}
    paths: '**/jacoco.xml'
    global-thresholds: '80*70'
    report-thresholds-default: '75*65*50'
    report-groups: |
      - name: backend
        paths:
          - backend/**/jacoco.xml
        thresholds: '80*70*60'
      - name: frontend
        paths:
          - frontend/**/jacoco.xml
        thresholds: '75*65*50'
    skip-unchanged: 'true'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file'
    comment-level: 'full'
```
