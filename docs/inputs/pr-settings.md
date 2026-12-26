# `pr-number`, `title`, and `update-comment`

## Theory

These inputs control **how the action identifies the pull request and manages its comment**.

Leave `pr-number` empty: the action then reads the number from the `pull_request` event payload. Setting it also
changes where the head commit comes from (see Impact).

`title` is the heading of the PR comment block. It also acts as the **comment identity key**: when
`update-comment: true`, the action searches for an existing comment whose first line matches the
title and updates it in place rather than posting a new one. Two parallel workflow runs with
different `title` values will create two independent comments.

`update-comment` controls whether the action edits an existing comment or always appends a new one.
With `report-target: summary` it is ignored, because no PR comment is created, updated or removed.
See [report-target.md](report-target.md).

## Valid values

| Input | Type | Default |
|-------|------|---------|
| `pr-number` | integer string or `''` | `''` (auto-detect) |
| `title` | non-empty string | `JaCoCo Coverage Report` |
| `update-comment` | `true` / `false` | `true` |

## Impact

- `pr-number` — the run fails when no valid number is found: the input is not an integer, or the event payload has no
  number. The log then ends with `Not a pull request event. Ending run of Jacoco Report.`, and the line before it
  names the cause (for example `'pr-number' input 'abc' is not a valid integer.`).
  The changed-file list and the comment both come from the PR this number names. With the input set, the PR head
  (used for the changed lines and the links, see [README](../../README.md#which-commit-the-changed-lines-come-from))
  comes from one `GET /repos/{repo}/pulls/{n}` call per run at most; with it empty, from the event payload.
- `title` — changing the title mid-project creates a new comment; the old one is orphaned unless
  manually deleted.
- `update-comment: true` — if the action can't read the PR's comments, it logs an error, emits a warning
  annotation, and changes no comment, so the PR can show an older report while the job passes.
- `update-comment: false` — each run appends a new comment, without reading the existing ones. Useful for
  audit trails or when multiple parallel jobs each post their own report.

## Examples

### Custom title

```yaml
- name: Publish JaCoCo Report
  uses: MoranaApps/jacoco-report@v3
  with:
    paths: '**/jacoco/**/*.xml'
    title: 'Custom Coverage Report Title'
```

### Always post a new comment (no update)

```yaml
    update-comment: 'false'
```

## See also

- [comment-level.md](comment-level.md) — `none` level deletes an existing comment when `update-comment: true`
