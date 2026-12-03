# `global-thresholds`, `report-thresholds-default`, and `fail-on-threshold`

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
75*60*50   →  overall ≥ 75 %, avg ≥ 60 %, each changed file ≥ 50 %
0*0*60     →  only per-changed-file enforced per report
0*0*0      →  no per-report enforcement (default)
```

Each value is a float from 0 to 100, inclusive. Values outside that range fail validation.

### `fail-on-threshold`

Comma- or newline-separated list of dimension names:

| Value | Dimension |
|-------|-----------|
| `overall` | Global overall coverage |
| `changed-files-average` | Global average over changed files |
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
0     →  off (default); the Changed lines row shows `—` for threshold and status
80    →  the run's changed-lines coverage must reach 80 %
```

A float from 0 to 100, inclusive. Empty or whitespace-only means `0`. Other values fail validation with
`'changed-lines-threshold' must be a float between 0 and 100 (inclusive).`

- The check uses the same value as the Changed lines row. A value equal to the threshold passes.
- The Changed lines row shows the threshold and ✅/❌ only when the threshold is above `0` and a changed line is
  measurable. Otherwise its Threshold and Status cells show `—`.
- With no measurable changed line, the check passes.
- The comment shows ❌ below the threshold. The step fails only when `fail-on-threshold` has `changed-lines`.
- With `changed-lines` selected and a `metric` that has no per-line coverage (`complexity`, `method`, `class`), the
  check is skipped and passes, and the step prints one `::notice::` that says so.
- Groups and reports have no changed-lines threshold; see [report-groups.md](report-groups.md).

### `no-decrease` rules

- Checks only the **overall coverage** of the global row, each group and each report, using the same Δ the
  comment shows. Changed-files coverage and per-file coverage are not checked.
- The Δ has two decimals, as in the comment. The global and group rows round the exact change, so a drop below
  0.005 percentage points shows as `0.0` and passes. A report row subtracts the rounded coverages, as the comment's
  report row does, so its Δ can differ from the exact change by up to 0.01: a drop of 0.004 points (80.005 % →
  80.001 %, shown as 80.01 % → 80.0 %) shows as `-0.01` and fails with `max-decrease: 0.0`. Set `max-decrease: 0.01`
  to ignore such rounding steps.
- A row fails when its Δ is below `-max-decrease` **and** its missed count of the selected `metric` is higher
  than in the baseline. A drop of exactly `max-decrease` passes.
- Deleting covered code lowers the covered count but not the missed count, so it passes.
- A report or group without a matching baseline is skipped, and an INFO log line names it.
- The step fails when there is no baseline at all: `baseline-paths` is unset, no baseline report is found, or
  every group is skipped for ambiguous inheritance of `baseline-paths` (see [baseline-paths.md](baseline-paths.md)).
  Groups skipped that way while others have a baseline are skipped like any group without a match.
- The step fails when baseline reports are found but none of the reports found in this run matches one by path or
  report name. Reports filtered by `skip-unchanged` count too, even when they are not checked, so a PR that only
  adds a new module (no baseline yet) passes while the unchanged modules match the baseline.
- Renaming a report (its `<title>`) or removing it takes it out of the comparison, because it no longer matches a
  baseline report. The gate guards against coverage regressions, not against a PR that changes its own reports.
- If `skip-unchanged` filters every report and they are not evaluated (`evaluate-unchanged: false` and no
  `fail-unchanged`), the gate passes. Otherwise the filtered reports are compared with the baseline too (see
  [skip-unchanged.md](skip-unchanged.md)).
- With `skip-unchanged: true`, `evaluate-unchanged: false` and `fail-unchanged` in the list, the filtered unchanged
  reports are checked as report rows. The global and group rows still cover only reports with changed files, and
  when every report is filtered, only the report rows are checked. If only unchanged reports match the baseline,
  the global row is skipped with an INFO log line.
- In the comment, a group or report row that dropped counts as failing for `comment-level: failed` and
  `failed-or-changed`, so it is shown; its Status column still shows the fixed threshold (see
  [comment-level.md](comment-level.md)).
- Baseline verification (`baseline-sha` with `baseline-metadata-path`): when the baseline is unverified, the gate is
  skipped and passes, with one warning and an INFO log line. No row counts as dropped. Without a baseline report at all,
  the step still fails. See [baseline-paths.md](baseline-paths.md#verify-the-baseline-commit).
- Without `no-decrease` in the list, none of this is computed and the baseline does not affect the exit code.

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
second time and is not set.

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco.xml'
    global-thresholds: '80*70'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file'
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
    fail-on-threshold: 'fail-unchanged'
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
