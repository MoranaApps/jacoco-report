# `metric`

## Theory

`metric` selects the JaCoCo counter used for the whole run. JaCoCo XML files contain several counter types; this
input picks one. Every coverage number and threshold comparison uses that counter, except changed-lines coverage
(the lines the pull request adds or modifies), which exists only for some counters (see [Valid values](#valid-values)).

## Valid values

| Value | Counter | Changed lines / Uncovered lines |
|-------|---------|:---:|
| `instruction` | Bytecode instruction count (default) | ✅ |
| `line` | Source code line count | ✅ |
| `branch` | Branch count (if/else, switch) | ✅ |
| `complexity` | Cyclomatic complexity | — |
| `method` | Method count | — |
| `class` | Class count | — |

Changed-lines coverage exists only for `instruction`, `line` and `branch`. With the other values, the comment has no
Changed lines or Uncovered lines column and no Changed Lines row, and `coverage-changed-lines` is empty. The display
rules are in [comment-level.md](comment-level.md#changed-lines-in-the-comment), the gate in
[thresholds.md](thresholds.md#changed-lines-threshold).

## Impact

- `metric` changes the percentage values shown in all comment tables and used in threshold comparisons. The column
  header shows the selected value, for example `Metric (line)`.
- The baseline deltas (`coverage-overall-delta`, `coverage-changed-files-delta`) use the same counter.

## Example

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    metric: 'line'
```

## See also

- [symbols-and-metric.md](symbols-and-metric.md) — `pass-symbol` and `fail-symbol`
- [comment-level.md](comment-level.md) — controlling which rows and tables appear in the comment
