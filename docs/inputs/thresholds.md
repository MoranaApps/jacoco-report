# `global-thresholds`, `report-thresholds-default`, `fail-on-threshold`, `max-decrease` and `changed-lines-threshold`

## Theory

The action runs **two independent threshold passes**:

1. **Global pass** — aggregates reports into a single overall and changed-files-average number
   and compares them against `global-thresholds`. When `report-groups` is configured,
   `global-overall-scope` controls which reports are included (default `all` — every report found
   by the top-level `paths` scan; `groups-only` — only grouped reports).
2. **Per-report / per-group pass** — evaluates each report or group individually using
   `report-thresholds-default` (or per-group `thresholds` when `report-groups` is configured).

`fail-on-threshold` selects which of the evaluated dimensions actually fail the action. This lets
you evaluate and display all dimensions in the comment while only enforcing a subset in CI.

## Changed files that are not measured

- A changed file whose diff has no executable line (for example comments, blank lines or imports) is not measured.
  It is left out of `changed-files-average`, the per-changed-file check and the changed-files table, for every
  `metric`.
- Its changed lines must be known and its report must have line data. A changed line without a `<line>` entry counts
  as not executable. A diff that only deletes lines or renames the file has no changed line, so its file is not
  measured too.
- Limit: JaCoCo often has no entry for the continuation lines of a multi-line statement, so an edit to only such a
  line can leave its file not measured.
- The changed lines are the ones of the commit that was built, the same as the changed-lines coverage (see
  [README](../../README.md#which-commit-the-changed-lines-come-from)).
- Unknown changed lines or missing line data keep the whole-file check; for a `metric` with changed-lines coverage,
  the changed-lines warning names those files. Not-measured files get their own job-log warning, once per run,
  naming the first five such files, then `and N more`.

## Input formats

### `global-thresholds`

```text
overall * changed-files-average
```

```text
80*70  →  overall ≥ 80 %, changed-files average ≥ 70 %
80*0   →  overall only
0*0    →  no global enforcement (default)
```

Each value is a float from 0 to 100, inclusive. Values outside that range fail validation.

### `report-thresholds-default`

```text
overall * changed-files-average * per-changed-file
```

**Primary role: field-level fallback for `report-groups`.** When a group omits one or more fields
from its `thresholds`, the missing values come from `report-thresholds-default`. This lets you set
a baseline once and override only where groups differ.

**Threshold resolution order (per field):**

```text
per-group threshold field
    → report-thresholds-default field
        → 0.0
```

`global-thresholds` is a **separate evaluation pass** over the aggregated total and is never part
of this chain.

**Without `report-groups`:** `report-thresholds-default` becomes the threshold applied to each
report file individually. For a single-module project this duplicates `global-thresholds` — the
same data is evaluated twice. For multi-module projects without groups it does add value: a
low-coverage module cannot be masked by others at the global level.

```text
75*60*50   →  overall ≥ 75 %, avg ≥ 60 %, each measured changed file ≥ 50 %
0*0*60     →  only per-changed-file enforced per report
0*0*0      →  no per-report enforcement (default)
```

Each value is a float from 0 to 100, inclusive. Values outside that range fail validation.

### `fail-on-threshold`

Comma- or newline-separated list of dimension names:

| Value | Dimension |
|-------|-----------|
| `overall` | Global overall coverage |
| `changed-files-average` | Global coverage of all measured changed files counted together (a larger file weighs more) |
| `per-changed-file` | Global per-changed-file and per-report / per-group per-changed-file threshold |
| `fail-unchanged` | Unchanged reports filtered by `skip-unchanged` still fail |
| `no-decrease` | Overall coverage must not drop against `baseline-paths` by more than `max-decrease`. See [`no-decrease` rules](#no-decrease-rules) |
| `changed-lines` | Changed-lines coverage of the run must reach `changed-lines-threshold`. See [`changed-lines-threshold`](#changed-lines-threshold) |

Leave empty (`fail-on-threshold: ''`) to disable all threshold-based failures.

Default: `overall,changed-files-average,per-changed-file,changed-lines`

Setting the value replaces the default list. To keep the other dimensions, list them as well.

### `max-decrease`

Largest allowed drop of the overall coverage against the baseline, in percentage points. Used only with
`no-decrease`; the input is validated even when `no-decrease` is not selected.

```text
0.0   →  any drop that shows in the Δ column fails (default)
0.5   →  a drop of up to 0.5 percentage points passes
```

A float from 0 to 100, inclusive. Empty or whitespace-only means `0.0`. Other values fail validation with
`'max-decrease' must be a float between 0 and 100 (inclusive).`

### `changed-lines-threshold`

Minimum coverage, in percent, of the lines the PR adds or modifies, for the run as a whole. The step fails below it
only when `fail-on-threshold` has `changed-lines`; the input is validated either way.

```text
0     →  off (default)
80    →  the run's changed-lines coverage must reach 80 %
```

A float from 0 to 100, inclusive. Empty or whitespace-only means `0`. Other values fail validation with
`'changed-lines-threshold' must be a float between 0 and 100 (inclusive).`

- The check uses the same value as the Changed lines row. A value equal to the threshold passes.
- Row display of the threshold and status: [comment-level.md](comment-level.md#changed-lines-in-the-comment).
- With no measurable changed line, the check passes.
- The step fails below the threshold only when `fail-on-threshold` has `changed-lines`.
- Not applied when the changed lines are skipped (see
  [README](../../README.md#which-commit-the-changed-lines-come-from)).
- With `changed-lines` selected and a `metric` that has no changed-lines coverage (see [metric.md](metric.md)), the
  check is skipped and passes, and the step prints one `::notice::` that says so.
- Groups and reports have no changed-lines threshold; see [report-groups.md](report-groups.md).

### `no-decrease` rules

A row fails when its overall coverage fell by more than `max-decrease` percentage points **and** its missed count
rose against the baseline. The missed count is the number of uncovered units of the selected `metric`: missed
instructions for `instruction`, missed branches for `branch`, and so on.

Fail messages (the step fails with them):

```text
<Global overall coverage | Group 'name' overall coverage | Report 'name' overall coverage> dropped from 80.0 to 79.0 (-1.0 percentage points) against the baseline, more than 'max-decrease' 0.0.
'no-decrease' needs a baseline, but no baseline report was found. Set 'baseline-paths' to the JaCoCo reports of the base branch.
'no-decrease' found baseline reports, but none matches a current report by path or report name, so no coverage drop could be checked.
```

- Checks the overall coverage of the global row, each group and each report, with the Δ the comment shows.
  Changed-files and per-file coverage are not checked.
- A drop of exactly `max-decrease` passes. Δ rounding can show a drop of `0.01` for a smaller real change; set
  `max-decrease: 0.01` to ignore such steps. Details: [baseline-paths.md](baseline-paths.md).
- Deleting covered code lowers the covered count but not the missed count, so it passes.
- A row with no matching baseline is skipped, with an INFO log line. Renaming or removing a report (its `<title>`)
  takes it out of the comparison.
- The step fails when there is no baseline at all: `baseline-paths` is unset, no baseline report is found, or every
  group's `baseline-paths` inheritance is ambiguous (see [baseline-paths.md](baseline-paths.md)). Groups skipped that
  way while others have a baseline are skipped like any group without a match.
- The step fails when baseline reports are found but none matches a report of this run by path or report name.
  Reports filtered by `skip-unchanged` count as matches too, so a PR that only adds a module passes. How filtered
  reports are checked: [skip-unchanged.md](skip-unchanged.md#no-decrease-for-filtered-reports).
- With an unverified baseline (`baseline-sha` and `baseline-metadata-path`), the gate is skipped and passes, with one
  warning. A missing baseline report still fails. See [baseline-paths.md](baseline-paths.md#verify-the-baseline-commit).
- Without `no-decrease` in `fail-on-threshold`, none of this is computed and the baseline does not affect the exit code.

## Impact

- `global-thresholds` drives the global summary row in the PR comment header.
- `report-thresholds-default` (and per-group `thresholds`) drive the per-report and per-group rows.
- `fail-on-threshold` controls the exit code — a dimension can appear as ❌ in the comment
  without failing the action if it is not in the `fail-on-threshold` list.
- `changed-lines-threshold` drives the Threshold and Status cells of the Changed lines row and the `changed-lines`
  check. It is global only.

## When to use which

| Scenario | Use |
|----------|-----|
| Single-module project | `global-thresholds` only. `report-thresholds-default` evaluates the same data and adds no value. |
| Multi-module without `report-groups` | `global-thresholds` for the aggregate; `report-thresholds-default` to prevent a weak module from being masked by stronger ones. |
| Multi-module with `report-groups` | `global-thresholds` for the aggregate; `report-thresholds-default` as the baseline each group inherits when it omits a field; per-group `thresholds` for group-specific overrides. |

## Examples

### Single-module project

Only `global-thresholds` is needed. `report-thresholds-default` would evaluate the same report a
second time and is not set. The default `fail-on-threshold` already applies. The tested workflow is
[basic.yml](../examples/basic.yml).

```yaml
with:
  paths: '**/jacoco.xml'
  global-thresholds: '80*70'
```

### Multi-module with `report-groups` — shared baseline, group overrides

`report-thresholds-default` sets the baseline all groups inherit. Groups override only where they
differ; `global-thresholds` guards the aggregated total independently.

```yaml
    global-thresholds: '75*0'
    report-thresholds-default: '70*60*50'
    report-groups: |
      - name: backend
        paths:
          - backend/**/jacoco.xml
        thresholds: '80*70*60'   # explicit for all three fields
      - name: frontend
        paths:
          - frontend/**/jacoco.xml
        thresholds: '75**'       # overall=75; avg and per-file from report-thresholds-default
      - name: shared-libs
        paths:
          - libs/**/jacoco.xml
        # no thresholds — fully inherits report-thresholds-default (70*60*50)
```

### Enforce overall only

```yaml
    global-thresholds: '80*0'
    fail-on-threshold: 'overall'
```

### Enforce failures for unchanged reports filtered by `skip-unchanged`

```yaml
    skip-unchanged: 'true'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file,changed-lines,fail-unchanged'
```

### Disable all threshold failures (comment only)

```yaml
    fail-on-threshold: ''
```

### Coverage must not drop

Fails when overall coverage drops against the baseline. Set `baseline-paths` (see
[baseline-paths.md](baseline-paths.md)) and list `no-decrease`.

```yaml
    exclude-paths: 'baseline/**'
    baseline-paths: 'baseline/master/jacoco/**/*.xml'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file,changed-lines,no-decrease'
```

### Allow a small drop

```yaml
    exclude-paths: 'baseline/**'
    baseline-paths: 'baseline/master/jacoco/**/*.xml'
    fail-on-threshold: 'no-decrease'
    max-decrease: '0.5'
```

## See also

- [report-groups.md](report-groups.md) — per-group threshold configuration
- [global-overall-scope.md](global-overall-scope.md) — which reports feed the global pass when groups are configured
- [skip-unchanged.md](skip-unchanged.md) — `fail-unchanged` threshold dimension
- [basic.yml](../examples/basic.yml) — tested single-module workflow
- [no-decrease.yml](../examples/no-decrease.yml) — tested workflow for the coverage-must-not-drop gate
