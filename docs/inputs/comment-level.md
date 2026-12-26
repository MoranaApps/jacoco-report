# `comment-level`

## Theory

`comment-level` controls how much information appears in the PR comment and in the job summary written by the action.
It applies to both channels; [report-target.md](report-target.md) chooses which channels are used.
All levels still run coverage evaluation and honour `fail-on-threshold`; only the report content
differs.

## Valid values

| Level | Global table | Groups table | Reports table | Changed-files table | Filter applied |
|-------|:---:|:---:|:---:|:---:|----------------|
| `none` | — | — | — | — | No comment posted, no job summary written |
| `minimal` | ✅ | — | — | — | None |
| `full` | ✅ | ✅* | ✅ | ✅ | None |
| `changed` | ✅ | ✅* | ✅ | ✅ | Hide rows with zero changed files |
| `failed` | ✅ | ✅* | ✅ | ✅ | Hide rows that pass their threshold |
| `failed-or-changed` | ✅ | ✅* | ✅ | ✅ | Show rows that have changes **or** fail |

\* Groups table is included only when `report-groups` is configured.

A group or report row whose changed files all have no data for the selected `metric` (for example
`metric: branch` and a change to a class without branches), or whose changed files are all not measured (see
[thresholds.md](thresholds.md#changed-files-that-are-not-measured)), is hidden at every level, unless it fails
its threshold or, with `no-decrease` in `fail-on-threshold`, dropped against the baseline. A not-measured file has no
row in the Changed-files table at any level.

Default: `full`

## Level descriptions

### `none`

No PR comment is posted. If `update-comment: true` and a previous JaCoCo comment with the same
title exists, that stale comment is deleted so the PR stays clean (`report-target: comment` or `both`;
`summary` never changes a comment). No job summary is written either (`report-target: summary` or `both`).

Use this when you need threshold enforcement in CI but do not want any comment noise.

```yaml
comment-level: 'none'
```

---

### `minimal`

A single global summary table is posted. Individual report and file rows are not shown.

```text
| Metric (instruction) | Coverage | Threshold | Status |
|----------------------|----------|-----------|--------|
| **Overall**          | 85.2%    | 80.0%     | ✅     |
| **Changed Files**    | 78.4%    | 80.0%     | ❌     |
| **Changed Lines**    | 91.7%    | —         | —      |
```

Use this when you only care about the aggregate pass/fail signal.

```yaml
comment-level: 'minimal'
```

---

### `full`

All tables are posted: global summary, groups (if configured), per-report, and per-changed-file.
This is the default.

```text
| Metric (instruction) | Coverage | Threshold | Δ Coverage | Status |
|----------------------|----------|-----------|------------|--------|
| **Overall**          | 85.2%    | 80.0%     | +1.3%      | ✅     |
| **Changed Files**    | 78.4%    | 80.0%     | -0.3%      | ❌     |
| **Changed Lines**    | 91.7%    | —         | —          | —      |

| Group      | Coverage (O/Ch) | Changed lines | Threshold (O/Ch) | Δ Coverage (O/Ch) | Status (O/Ch) |
|------------|-----------------|---------------|------------------|-------------------|---------------|
| `Group 1`  | 85.0% / 40.0%   | 88.9%         | 80.0% / 70.0%    | +1.0% / +0.5%     | ✅/✅          |
| `Group 2`  | 76.0% / 60.0%   | 70.0%         | 80.0% / 70.0%    | -0.5% / -1.0%     | ❌/✅          |

| Report          | Coverage (O/Ch) | Changed lines | Threshold (O/Ch) | Δ Coverage (O/Ch) | Status (O/Ch) |
|-----------------|-----------------|---------------|------------------|-------------------|---------------|
| `Report 1 name` | 87.5% / 35.2%   | 85.7%         | 60.0% / 80.0%    | -0.6% / +1.0%     | ✅/✅          |
| `Report 2 name` | 80.0% / 45.6%   | 72.4%         | 40.0% / 82.0%    | +0.3% / -2.1%     | ✅/✅          |
| `Report 3 name` | 76.3% / 76.4%   | —             | 50.0% / 76.0%    | -2.5% / -1.2%     | ❌/✅          |

| File Path    | Coverage | Changed lines | Uncovered lines | Threshold | Δ Coverage | Status |
|--------------|----------|---------------|-----------------|-----------|------------|--------|
| `File1.java` | 90.1%    | 100.0%        |                 | 80.0%     | +0.3%      | ✅     |
| `File2.java` | 70.5%    | 66.7%         | L12–L14, L31    | 80.0%     | -1.0%      | ❌     |
| `File3.java` | 82.1%    | —             | —               | 80.0%     | +2.7%      | ✅     |
```

> - **(O)** — Overall coverage. **(Ch)** — Coverage for changed files.
> - **Changed lines**, **Uncovered lines** and the changed-lines warning:
>   see [Changed lines in the comment](#changed-lines-in-the-comment).
> - **Δ Coverage** column appears only when `baseline-paths` is configured.
> - The groups table appears only when `report-groups` is configured.

```yaml
comment-level: 'full'
```

---

### `changed`

Same structure as `full`, but rows in the Groups, Reports, and Changed-files tables where
**changed files = 0** are hidden. The global summary table is always shown in full.

Use this to reduce comment noise in large repos where most modules are untouched in a given PR.

```yaml
comment-level: 'changed'
```

---

### `failed`

Same structure as `full`, but only rows that **fail** their threshold are shown in the Groups,
Reports, and Changed-files tables. The global summary table is always shown in full.

With `no-decrease` in `fail-on-threshold`, a group or report row whose overall coverage dropped
against the baseline counts as failing too, so it is shown even when it passes its fixed threshold.
Its Status column still reflects the fixed threshold; the drop shows in the Δ column. The same applies
to `failed-or-changed`. When the baseline is unverified (see
[baseline-paths.md](baseline-paths.md#verify-the-baseline-commit)), no row counts as dropped, so these levels hide it
as a passing row.

Use this in high-coverage projects where you only want the PR comment to highlight regressions.

```yaml
comment-level: 'failed'
```

---

### `failed-or-changed`

Union of `changed` and `failed`: a row is shown when it either has changed files **or** fails its
threshold. The global summary table is always shown in full.

This is the recommended level for most teams — full visibility into active work and any
regressions, without noise from stable untouched modules.

```yaml
comment-level: 'failed-or-changed'
```

---

## Changed lines in the comment

Changed lines are the lines a PR adds or modifies, in all its commits together, taken from GitHub's patch of each file.
Their line numbers are those of the commit that was built (see
[README](../../README.md#which-commit-the-line-numbers-come-from)). Their coverage uses the selected `metric`;
only some metric values have changed-lines coverage (see [metric.md](metric.md)). JaCoCo has no entry for
blank lines, comments and declarations, and often none for continuation lines of multi-line statements, so those lines
are not counted.

- **Changed Lines row** (global table): the run's changed-lines coverage. Its Threshold and Status cells show the
  `changed-lines-threshold` and ✅/❌ only when that is above `0` and a changed line is measurable; otherwise they
  show `—`. The rule is in [thresholds.md](thresholds.md#changed-lines-threshold).
- **Changed lines** column (groups, reports and changed-files tables): the changed-lines coverage of that row,
  `—` when nothing is measurable. Groups and reports have no threshold for it.
- **Uncovered lines** column (changed-files table, right after **Changed lines**): the changed lines that lower the
  file's changed-lines coverage, as ranges such as `L10–L14, L31`. Two uncovered lines join one range only when every
  line between them has no JaCoCo entry. Each range links to that file at the commit the line numbers come from. Up
  to 10 ranges per file are listed, then `+N more`. Empty when every changed line is covered; `—` when the file is not
  measurable.
- If the PR head commit is unknown, the ranges are plain text and the job log has a warning.
- **Changed-lines warning** (detail tables; not at `minimal`): lists the changed files left out of the changed-lines
  coverage, because GitHub gave no patch for them (for example, a very large diff) or the JaCoCo report has no line
  data for them. Their **Changed lines** cell is `—`. The job log warns once per run and names the first five files.
  When the run [skips changed lines](../../README.md#which-commit-the-line-numbers-come-from), the list gives that
  reason instead, and the job log names the checked-out commit, not the files.
- With `baseline-paths`, changed lines have no Δ: the Changed Lines row shows `—` in the Δ column.

---

## Interaction with `skip-unchanged`

`skip-unchanged: true` runs **before** `comment-level` filtering. Reports with no changed files
are removed from comment rows entirely. With `evaluate-unchanged: true` (default), those filtered
reports can still fail overall thresholds even though they do not appear in tables.

| `skip-unchanged` | `comment-level` | Effect |
|---|---|---|
| `false` | `changed` | Hide zero-changed rows in comment; still evaluated |
| `true` | `full` | Unchanged reports removed from comment rows before comment is built |
| `true` | `changed` | Equivalent to `true` / `full` for unchanged reports; remaining changed rows shown |

## Interaction with `baseline-paths`

When `baseline-paths` is configured, a **Δ Coverage** column appears in all tables.
The column is omitted only when no baseline evaluator data exists at all. Rows without a matching
baseline entry render a `0.0%` delta.

With an unverified baseline (`baseline-sha` and `baseline-metadata-path` set, see
[baseline-paths.md](baseline-paths.md#verify-the-baseline-commit)), the comment and the job summary show a
`⚠️ **Unverified baseline:**` note under the summary table, whenever the Δ column is shown. The note is never cut
by the length limit.

## Comment length limit

GitHub rejects a comment longer than 65,536 characters. When the report is longer than that, the
action still posts the comment, with the detail tables shortened:

- The title, the summary table, the "No rows match" line (when shown) and the footer are always shown in full.
- Rows are cut from the end, in this order: unassigned reports first, then files in the changed-lines warning,
  then changed-file rows, then report rows, then group rows. The rows that remain keep their order. A row is never
  split.
- A table whose rows are all cut is removed. The unassigned-reports box stays, showing the items that fit.
- Where rows were cut, the comment says how many were omitted, just before the footer, and points to the
  job log, for example `… 120 rows omitted (GitHub's 65,536-character comment limit), see the job log.`
- The job log has the omitted rows: a warning with the comment size and the number of omitted rows, then
  each cut table with its header, and the omitted unassigned reports under `Reports not assigned to any group:`.
  The log is shown at the default level; no `debug` input is needed.
- A file, report or group name with a line break in it is shown with the break replaced by a space.

In a very large report, the title and summary alone can still exceed the limit (for example, an extremely long
`title`). The comment is then cut at 65,536 characters, which can end in the middle of a line, and the job log
gets a second warning.

To show fewer rows from the start, use `changed`, `failed` or `failed-or-changed`. These levels filter
rows before the length limit applies.

## See also

- [report-target.md](report-target.md) — where the report goes: PR comment, job summary, or both
- [report-groups.md](report-groups.md) — configuring named report groups (affects Groups table)
- [skip-unchanged.md](skip-unchanged.md) — hides reports with no changed files from the comment rows
- [baseline-paths.md](baseline-paths.md) — enabling the Δ Coverage column
- [v2-v3-migration-guide.md](../v2-v3-migration-guide.md) — upgrading from v2
