# `pass-symbol` and `fail-symbol`

`metric` is documented in [metric.md](metric.md).

## Theory

`pass-symbol` and `fail-symbol` only control the **visual appearance** of the PR comment. They replace the
default ✅ / ❌ emoji with any string, useful for teams that prefer text labels, alternative emoji, or plain-text
output. They have no effect on threshold evaluation or the action exit code.

## Valid values

### `pass-symbol` / `fail-symbol`

Any non-empty string. Examples: `✅`, `✔️`, `**Passed**`, `OK`, `❌`, `❗`, `**Failed**`.

## Impact

- `pass-symbol` / `fail-symbol` appear in the **Status** column of every table row.

## Example

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    pass-symbol: '✔️'
    fail-symbol: '❗'
```

## See also

- [comment-level.md](comment-level.md) — controlling which rows and tables appear in the comment
