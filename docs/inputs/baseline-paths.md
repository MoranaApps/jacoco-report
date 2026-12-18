# `baseline-paths`, `baseline-sha` and `baseline-metadata-path`

## Theory

`baseline-paths` enables **Δ coverage comparison** — the PR comment and the job summary gain a
**Δ Coverage** column, and the action sets delta outputs, showing how coverage changed relative to an
established reference point, typically the `master` branch reports stored as build artifacts.

The action matches each scanned report to a baseline report by **path** first (same directory
structure), then by **report name** (the `name` of the JaCoCo XML's `<report>`, the Maven plugin's
`<title>`) for baselines kept in another directory. Each report should therefore have a unique name so
the name pairing is unambiguous. When a report has no matching baseline entry, its Δ column renders as
`0.0%` and its `reports-coverage` entry gets no `delta`.

Every Δ is a change in **percentage points**: the coverage now minus the coverage in the baseline. For
the global and group rows, reports without a baseline match count as unchanged, so a baseline that
covers only some reports still shows their change, weighted by the size of the whole set.

The comment shows Δ with two decimals. The global and group rows round the exact change. A report row subtracts
the two rounded coverages, so its Δ can differ from the exact change by up to 0.01 points. For example,
80.006 % → 80.002 % (an exact change of -0.004) is shown as 80.01 % → 80.0 %, a Δ of `-0.01`.

When `report-groups` is configured, per-group `baseline-paths` override the top-level value for
that specific group. If top-level `baseline-paths` is set and multiple groups omit their own
`baseline-paths`, inheritance is ambiguous and grouped baseline scans are skipped for those groups.

## Valid values

Newline-separated glob patterns resolved relative to the repository root.

```text
baseline/master/jacoco/**/*.xml
```

The current `paths` must not match the baseline files. The baseline reports are scanned separately; if `paths`
(or the default `**/jacoco.xml`) also matches them, they are parsed as current reports too. Each baseline report
then pairs with itself, the global Δ becomes 0, and `coverage-overall` counts it twice. `exclude-paths` filters
only the current scan and does not affect the baseline scan, so exclude the baseline folder with
`exclude-paths: 'baseline/**'`.

## Impact

- Adds a **Δ Coverage** column to all comment tables (global, groups, reports, changed-files). Changed lines have no
  Δ; see [Changed lines in the comment](comment-level.md#changed-lines-in-the-comment).
- The column is omitted only when no baseline data exists at all.
- Sets the outputs `coverage-overall-delta` and `coverage-changed-files-delta` (the global row's Δ,
  e.g. `-0.59`) and adds `delta` (`{"overall": …, "changed_files": …}`) to each matched entry of
  `reports-coverage` and `groups-coverage`. The outputs are empty, and no entry gets `delta`, when
  there is no baseline or no report matched one. See [README → Outputs](../../README.md#outputs).
- With `skip-unchanged` and `evaluate-unchanged: false`, the global Δ (comment and outputs) covers
  only the reports with changed files, while `coverage-overall` still counts the filtered ones.
- Has no effect on threshold evaluation unless `fail-on-threshold` includes `no-decrease`. Then the baseline is
  the reference of that gate. See [thresholds.md](thresholds.md#no-decrease-rules).
- With `baseline-sha` and `baseline-metadata-path` set and the baseline unverified, the Δ values stay as above, but
  `no-decrease` is skipped and the comment gets a note. See [Verify the baseline commit](#verify-the-baseline-commit).

## Verify the baseline commit

`no-decrease` compares against whatever baseline it finds. A baseline built from a different commit (for example,
a newer `master` build) can make the gate fail or pass for reasons outside the PR. Set both inputs to check that the
baseline comes from the PR's base commit.

The check is about consistency, not authenticity: the metadata file comes from the same artifact as the reports, so
whoever produced the artifact also chose its `sha`. Download baselines only from runs you trust, such as pushes to
`master` (the consumer in [no-decrease.yml](../examples/no-decrease.yml) uses `--event push`, so a pull-request run
from a fork's `master` is not picked).

| Input | Value |
|-------|-------|
| `baseline-sha` | The full commit SHA the baseline must come from: 40 hexadecimal characters, or 64 for SHA-256 repositories. Example: `${{ github.event.pull_request.base.sha }}` |
| `baseline-metadata-path` | A JSON file, relative to the workspace, with the baseline's commit: `{"sha": "<full sha>"}` |

Rules:

- Set both or neither. Setting only one fails input validation with
  `'baseline-sha' and 'baseline-metadata-path' must be set together, or both left empty.`
- `baseline-sha` must be a full SHA, else input validation fails with
  `'baseline-sha' must be a full commit SHA (40 or 64 hexadecimal characters).`
- The SHA is compared with the file's `sha` exactly, ignoring case and surrounding whitespace. A short SHA never
  matches.
- One SHA and one metadata file cover every baseline in the run: the top-level `baseline-paths` and each group's.
- Neither input set: the action works as without verification, and `baseline-verified` is empty.

Outcome:

| Case | Result |
|------|--------|
| The file's `sha` equals `baseline-sha` | Verified. An INFO log line is written; `baseline-verified` is `true`. |
| Unverified (see the list below) | One `::warning::` names the reason; `baseline-verified` is `false`. |

Unverified cases: the metadata file is missing, unreadable or not UTF-8 (a BOM is allowed), is larger than 65,536
characters, is not valid JSON, is not a JSON object, has no non-empty string `sha`, its `sha` is not a full commit SHA,
or its `sha` differs from `baseline-sha`. The warning shows the file's `sha` only when it is a full commit SHA.

When the baseline is unverified:

- The Δ columns and the `coverage-*-delta` outputs are unchanged. They are informational only.
- `no-decrease` is skipped and passes, with an INFO log line. Its rules do not run.
- Comment or job summary rows that dropped do not count as failing for `comment-level` (see
  [comment-level.md](comment-level.md#failed)).
- The comment and the job summary show a `⚠️ **Unverified baseline:**` note under the summary table, when the Δ column
  is shown. The SHA from the file is not written there.
- With no baseline report found at all, `no-decrease` still fails with `'no-decrease' needs a baseline`. The
  verification only decides whether the baseline that was found comes from the PR's base commit.

The output `baseline-verified` is `true`, `false`, or empty when verification is not configured.

## Examples

The examples read the master reports from `baseline/master/`. An earlier step must download them there: see
[Verified baseline](#verified-baseline-producer-and-consumer-workflows) or the tested
[no-decrease.yml](../examples/no-decrease.yml).

### Compare against stored master reports

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    exclude-paths: 'baseline/**'
    baseline-paths: 'baseline/master/jacoco/**/*.xml'
```

### Warn when coverage dropped

```yaml
- name: Publish JaCoCo Report
  id: jacoco
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    exclude-paths: 'baseline/**'
    baseline-paths: 'baseline/master/jacoco/**/*.xml'

- name: Warn on a coverage drop
  # The comparison reads the output as a number; an empty output (no baseline) counts as 0.
  if: steps.jacoco.outputs.coverage-overall-delta < 0
  run: echo "::warning::Overall coverage dropped against the baseline."
```

### Fail when coverage dropped

Fails the step when overall coverage drops against the baseline. The base-branch reports must already be in
`baseline/master/jacoco/` before this step, for example downloaded by an earlier step.

The value lists every check that should fail; see [fail-on-threshold](thresholds.md#fail-on-threshold).

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    exclude-paths: 'baseline/**'
    baseline-paths: 'baseline/master/jacoco/**/*.xml'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file,changed-lines,no-decrease'
```

### Verified baseline: producer and consumer workflows

The tested workflow is [no-decrease.yml](../examples/no-decrease.yml). It has two jobs:

- **Producer** (`push` to `master`): runs the tests and uploads the `jacoco.xml` reports and a
  `baseline-metadata.json` file with the commit SHA, as the `jacoco-baseline` artifact.
- **Consumer** (`pull_request`): runs the tests, downloads the `jacoco-baseline` artifact of the PR's base commit
  into `baseline/master/`, and passes `baseline-sha` and `baseline-metadata-path`. The baseline is verified before
  `no-decrease` uses it.

The download step passes `--commit "$BASE_SHA"` (`BASE_SHA: ${{ github.event.pull_request.base.sha }}`) to
`gh run list`, so it picks the run of the PR's base commit. Without `--commit`, the latest successful `master` run
is used. That run is not always the base commit, so the baseline is unverified and `no-decrease` is skipped with a
warning.

If the base commit has no successful run of this workflow, the download step fails and the job does not pass. If
that run is still in progress, re-run the job once it has finished. If the commit never had one (for example, it
predates this workflow), re-running does not help: update the PR branch from `master`, so that its base commit is a
newer `master` commit with a successful run.

### Per-group baselines (via `report-groups`)

See [report-groups.md](report-groups.md) — each group supports its own `baseline-paths` field.

## See also

- [no-decrease.yml](../examples/no-decrease.yml) — tested producer and consumer workflow for a no-decrease gate
- [report-groups.md](report-groups.md) — per-group `baseline-paths` configuration
- [comment-level.md](comment-level.md) — interaction with `baseline-paths` (Δ column visibility)
