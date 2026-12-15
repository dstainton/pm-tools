# Everyday commands

**Current limits in 0.16.0**

- A failed `pm report` or `pm changes` run can still advance memory. Retry with an explicit `--since` date covering the missed period. Check the original register for older unresolved items outside that period.
- Viewing `pm inbox` requests model suggestions for active notes. Keep notes private. An unreadable inbox may appear empty. If notes disappear unexpectedly, stop writing and preserve the original file before recovery.

Once `pm setup` has run, these are the commands that fill a week.

- `pm today` each morning. `pm do N` for the number on the screen. `pm changes` is what changed since you last caught up. `--since` and `--sprint` do not move that memory.
- `pm lint` prints the findings, then writes the file. Severity is a word (`Error`, `Warn`, `Review`).
- `pm ready` is the team's working agreement, as a pass or a fail.
- `pm refine` is the queue for titles, criteria, and estimates.
- `pm note` and `pm inbox` are capture and filing.
- `pm assess` reads every open issue in the Jira project, including issues no workstream claims, and writes a Markdown assessment.
- `pm report` and `pm brief` narrate a period. With no flags they mean "since last time". `--since YYYY-MM-DD` and `--sprint 138` ask for a window. A named window does not move the "last time" memory. `role` chooses the report: product management, analyst, developer, service designer, leadership, or partner. `--audience work` is the older generic internal report. `--audience` overrides the role for one run. Each profile keeps its own file and its own memory. A missing `role` means product management. `--sources full` adds the source tables. The default keeps the inline citations.
- `pm ready --plan` is the planning view. `pm metrics --sprint` is the Sprint review. `pm today --all` includes blocker links. Full delivery tables stay on `pm metrics`.
- `pm me` is your own open work as it stands today. `--sprint`, `--since`, or `--days` is that window. It does not move the weekly-report memory.
- `pm show APS-30` is one issue, on screen.

A Sprint is both the issues in it and the fortnight it covers. `--sprint 138` uses both.
