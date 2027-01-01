# Automation

Type `pm` and choose **Find another task**, then **Review or schedule source checks**. Check current jobs before adding one. Get approval for unattended access, local copies and retention. A scheduled job may lack access to an unlocked credential store. Test in its account and session with an approved variable if needed. Opening the menu schedules nothing. pm-tools does not listen on a port.

## Knowledge refresh

Run `pm task schedule` or choose **Review automation** in guided Doctor. Check saved jobs, choose the interval and time, then review the replacement. Declining leaves the existing schedule in place. With command learning on, you see the list command and, after approval, the command that saves the refresh. With learning off, you still see the status, choices and registration result. Use `pm schedule -h --advanced` for other examples.

For a four-hour interval the equivalent registration is `pm schedule add knowledge --at 06:30 --every-hours 4`. This replaces the knowledge job. Existing jobs retain their behaviour until replaced. Options are 1, 2, 3, 4, 6 and 12 hours. The adaptive job checks Jira in batches between full checks. It skips recent verified folders and Confluence without outstanding live conflicts until the first eligible run at least 12 hours after collection began. It continues pending checks and respects service waits, access restrictions and repeated failures. A run after sleep or disconnection can catch up. Windows requests start when available and ignores overlap. Unix requires installing the generated snippet and waits for the next trigger. No wake-up or battery guarantees.

Check the last recorded start, outcome and outstanding verification in Today, Doctor and knowledge status. An unconfirmed start after the interval plus one hour needs investigation. If a scheduled scan owns the writer, [read the specific resource live](REFRESH.md) instead of restarting. No process runs continuously.

New jobs pin the active configuration. A missing file stops the job. Existing jobs retain their original arguments until you explicitly replace them. The generated knowledge command marks a scheduled invocation locally. With the default interval, after 13 hours without a recorded start, Today reports an overdue, **unconfirmed** start. A saved Unix snippet requires separate installation. A failed Windows registration is reported separately. A manual refresh cannot prove the timer ran. Use [guided Doctor](MAINTENANCE.md) to review or renew the schedule. No schedule is enabled by default.

A refresh can resume eligible work. A rate limit may delay the next attempt. After three failures without progress, a denied source or a required restart, review and verify manually. A scheduled attempt cannot renew expired unfinished work. No automatic retry of writes to Jira, Confluence or Teams is authorized.

Authorize only after reviewing all configured sources and local retention. Run these commands yourself on the machine that holds your private snapshot.

```text
pm schedule add knowledge --at 06:30
pm schedule
pm knowledge status
```

To stop the job, run `pm schedule remove knowledge`. This removes the Windows task. Check Task Scheduler under `pm` and verify registration, last result and the next run. Windows requests catch-up after a missed start and skips overlap. The task needs the same user, executable, environment variables, approved paths and network access. Use an absolute local state path or the default. Re-register if the executable or config moves.

Elsewhere, merge the generated entries from `schedule.cron` into your own crontab and ensure `pm` is on its PATH. Remove the matching installed line when stopping. A saved snippet alone never activates or removes a job. Cron can miss runs while asleep.

Knowledge defaults to every 12 hours including weekends. It calls `pm knowledge refresh --scheduled --pages 200` with the saved config path. Each source gets up to 200 inventory pages. The local writer lock rejects overlaps with sync and purge. This capability stays outside MCP. It makes no Jira edits and publishes nothing.

Check `pm today` for coverage and `pm knowledge status` for the last refresh attempt and source details. A failed start may leave no new attempt. Check the scheduler too. Active or interrupted scans withhold pending results. For [new folders](FILES.md), search can recheck individual matches from a still-current verified index. A large initial scan may need a manual continuation before the deadline. After reaching a page limit or an interruption, the next eligible run can continue within the verification window. A stopped Confluence or folder check cannot suppress Jira. A pending Jira scan cannot suppress other due checks. Adaptive daytime skips preserve the original deadline. The job reports the reason for each skip. For a current check of a skipped source, open guided Doctor and choose **Verify a source**. Choose **Continue unfinished checks only** under Refresh to leave all completed sources alone. If a source stops after three failed attempts without progress, loses access, needs a restart, or expires before verification, [check its status](REFRESH.md#read-knowledge-status). Resolve the cause and review verification for that source in guided Doctor. Consider a larger budget only if the page limit prevented completion. Verification still expires 24 hours after the scan began. If the source cannot finish within a day, keep it withheld and check originals.

If an unfinished folder inventory changes, the next eligible scheduled run can start a fresh scan once within the same approved scope. It rechecks every file and starts its own 24-hour window. The page budget still applies. A second change or a hard collection limit pauses automatic retries for that root. Wait for stability or narrow the approved folder. For a disconnected folder or denied access, restore the connection or permissions. Review the affected folder individually in guided Doctor before approving a fresh check. Check skips even after completion.

## Overnight warm

For approved [local chat](../INSTALL.md#local-model) only. Warming may send private notes and operational content to the configured server. It does not refresh knowledge or authorize evidence embeddings. `pm warm` fills the model cache in this order: review, page summaries, the report, then the inbox. Schedule it before the report to improve the chance of a cache hit. Check access and output paths before scheduling. A scheduled report can advance report history.

```
pm schedule add warm --at 06:30
pm schedule add report --at 07:30
```

`pm warm --audience pm,leadership` also drafts the leadership product summaries. `work` belongs in that list when the install uses the nameless report. `audiences.warm` in config is the list used when `--audience` is omitted, and a scheduled `warm` always uses it, so set it to the profiles you report on, for example `[pm, leadership]`. A nameless shape is cached separately from `pm`, because that prompt leaves people's names out.

## Scripts

Some read commands accept `--json` where a script needs structure. `pm lint --json` and `pm metrics --json` write a JSON file and print its path. `pm report --json` writes a JSON file beside the Markdown report. Product management retains its detailed export. For all other profiles, update scripts that read raw products, team pages or issue objects. Those could reveal material absent from the audience file. Use `audience`, `window` (label, start, end and explicit) and the ordered `sections` instead. Each section has a heading, level and lines. Where present, `tables` give columns and rows of displayed cells. Keep both files under the same distribution controls. `pm show KEY --json` prints JSON. `pm today --json` prints only the numbered actions as JSON on standard output; progress goes to standard error, and the list is still saved to `today.json`. `pm schedule` can update local state. It refuses Jira writes and publishing.

Exit status: `pm lint --fail-on error` and `pm ready --fail-under 80` exit non-zero when the gate fails. `pm coverage` exits non-zero when work is unclaimed. Other commands exit non-zero when they cannot do what you asked.

## Power Automate

A cloud flow cannot start a program on your laptop. Two patterns work:

- Power Automate Desktop runs `pm` on the machine.
- `pm` writes JSON or Markdown into a OneDrive or SharePoint folder using `--out` and a cloud flow triggers on the new file.

## MCP

`pm mcp` speaks newline-delimited JSON on stdin. It is off until you pass `--yes-i-understand`. `tools/list` names the read-only commands in `commands/schedule.py` (`SAFE`), except `brief`. `tools/call` runs that command with the same settings file and returns what it prints: JSON for `today`, plain text for the rest. Each tool accepts only the scope options its command takes (`workstream`, `product`, `sprint`, `since`, `days`). A tool that writes a file or memory does so as it would on a timer; `report` moves the last-report memory unless `since` or `sprint` is given. Numbered actions, `pm refine`, and the other write commands are not tools. Copilot is not local: a tool result leaves the machine. Confirm authorization for each destination and audience before enabling automation. Keep private state out of shared output folders.
