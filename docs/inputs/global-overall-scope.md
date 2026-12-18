# `global-overall-scope`

## Theory

When `report-groups` is configured the action scans each group's own `paths` list to find reports
for group evaluation. With `groups-only` this means a JaCoCo XML file that exists in the
repository but is not matched by any group's `paths` pattern is invisible to the global overall
coverage number — potentially masking low-coverage modules.

`global-overall-scope` controls which reports are included in the **global overall** counter:

| Value | Behaviour |
|-------|-----------|
| `all` **(default)** | The top-level `paths` scan runs in addition to the group scans. Every report found by `paths` contributes to the global overall number, even if it is not part of any group. Ungrouped reports are not evaluated against group thresholds and do not appear in the Groups table — only the global number is affected. |
| `groups-only` | Only reports matched by a group's `paths` pattern count toward global overall. No top-level scan is performed, so ungrouped reports are left out. |

Of this input's values, only `groups-only` removes reports from the global overall number, and only the ungrouped
ones. Grouped reports always count, whatever `paths` matches, so `paths` cannot narrow the global number.
`exclude-paths` still removes files from every scan.

This input has no effect when `report-groups` is not configured: the top-level `paths` scan is
always used in that case.

## Ungrouped report warning

When `global-overall-scope: all` and a report is found by the top-level `paths` scan but matched
by no group, the action logs one `WARNING` line for it:

```text
2026-01-01 12:00:00 - WARNING - Report 'infra/target/jacoco.xml' is not assigned to any report group. Including in global overall coverage (global-overall-scope=all). Set global-overall-scope: groups-only to exclude ungrouped reports.
```

Use these warnings to discover modules that are present in your repository but missing from your
group configuration.

## Impact

- Only with `report-groups` set. It changes the global numbers only: overall and changed-files coverage, their
  thresholds and Δ, and the global `no-decrease` row. Group rows and per-group thresholds do not change.
- With `all`, ungrouped reports count in the global numbers. With `groups-only`, the top-level scan does not run, so
  they are not read at all.

## Valid values

`all` (default) | `groups-only`

## Examples

### Default — global overall includes every report

The default `paths: '**/jacoco.xml'` picks up all JaCoCo reports in the repository. Reports
matched by a group contribute to both the group row and the global overall. Reports outside all
groups contribute only to the global overall, with a warning.

```yaml
- uses: MoranaApps/jacoco-report@v3
  with:
    # paths defaults to '**/jacoco.xml' — no need to set it explicitly
    global-thresholds: '75*0'
    report-groups: |
      - name: backend
        paths:
          - backend/**/jacoco.xml
        thresholds: '80*70*60'
      - name: frontend
        paths:
          - frontend/**/jacoco.xml
        thresholds: '75*65*50'
    # infra/**/jacoco.xml — not in any group, but still counted in global overall
```

---

### Restrict global overall to grouped reports only

Use `groups-only` so that global overall is the aggregate of exactly the reports belonging to
defined groups.

```yaml
- uses: MoranaApps/jacoco-report@v3
  with:
    global-thresholds: '75*0'
    global-overall-scope: 'groups-only'
    report-groups: |
      - name: backend
        paths:
          - backend/**/jacoco.xml
      - name: frontend
        paths:
          - frontend/**/jacoco.xml
```

## See also

- [paths.md](paths.md) — top-level paths scan
- [report-groups.md](report-groups.md) — group configuration and thresholds
- [thresholds.md](thresholds.md) — `global-thresholds` and the global evaluation pass
