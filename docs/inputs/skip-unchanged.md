# `skip-unchanged` and `evaluate-unchanged`

## Theory

In a typical PR only a subset of modules have changed files. Without filtering, all reports appear
in the PR comment — including modules nobody touched — which adds noise and can cause threshold
failures on modules irrelevant to the PR.

`skip-unchanged: true` hides reports with **no changed files** from the comment rows. Their coverage still counts
in the overall coverage total.

`evaluate-unchanged` (default `true`) decides whether those reports still take part in threshold and `no-decrease`
evaluation. [Impact](#impact) lists what each combination can fail.

If every report is filtered, no PR comment is written. With `report-target` `summary` or `both` (and `comment-level`
not `none`), the job summary gets a short all-unchanged message instead; see [report-target.md](report-target.md).

## Valid values

| Input | Values | Default |
|-------|--------|---------|
| `skip-unchanged` | `true` / `false` | `false` |
| `evaluate-unchanged` | `true` / `false` | `true` |

`evaluate-unchanged` has no effect when `skip-unchanged` is `false`.

## Impact

| `skip-unchanged` | `evaluate-unchanged` | Comment rows for unchanged reports | Can unchanged reports fail the action? |
|------------------|----------------------|------------------------------------|----------------------------------------|
| `false`          | any                  | Shown (normal flow)                | Yes (normal evaluation)                |
| `true`           | `false`              | Hidden                             | Only with `fail-unchanged`: each one's overall threshold and its `no-decrease` row |
| `true`           | `true`               | Hidden                             | Yes: the global overall threshold, each one's overall threshold and its `no-decrease` row |

## `no-decrease` for filtered reports

How the [`no-decrease` gate](thresholds.md#no-decrease-rules) treats the filtered reports:

| `evaluate-unchanged` | `fail-unchanged` | Filtered reports in the gate |
|----------------------|------------------|------------------------------|
| `true` | any | Checked as report rows; they also count in the global and group rows. |
| `false` | `false` | Not checked. They count only as baseline matches. |
| `false` | `true` | Checked as report rows. The global and group rows still cover only reports with changed files. If only filtered reports match the baseline, the global row is skipped with an INFO log line. |

If every report is filtered and none is evaluated (`evaluate-unchanged: false`, no `fail-unchanged`), the gate passes.

## Examples

### Hide unchanged reports, keep threshold evaluation

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    skip-unchanged: 'true'
    update-comment: 'true'
```

### Hide unchanged reports and exclude from pass/fail evaluation

```yaml
    skip-unchanged: 'true'
    evaluate-unchanged: 'false'
```

### Hide unchanged reports but still enforce their overall threshold

```yaml
    report-thresholds-default: '80*0*0'
    skip-unchanged: 'true'
    evaluate-unchanged: 'true'
```

### Fail the action when unchanged filtered reports drop below threshold

The value lists every check that should fail; see [fail-on-threshold](thresholds.md#fail-on-threshold).

```yaml
    skip-unchanged: 'true'
    fail-on-threshold: 'overall,changed-files-average,per-changed-file,changed-lines,fail-unchanged'
```

## See also

- [thresholds.md](thresholds.md) — `fail-unchanged` threshold dimension
- [comment-level.md](comment-level.md) — interaction between `skip-unchanged` and `comment-level`
