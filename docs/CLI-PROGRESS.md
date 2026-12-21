# CLI progress and feedback standard

Follow [terminal wording and key conventions](PLAIN-LANGUAGE.md#make-the-next-step-clear). End progress before showing a command being run, an approval or the result. No instructional command displays belong in redirected output, recipient reports or structured data.

For [refresh operations](REFRESH.md), distinguish live extracts, saved checkpoints, verification deadlines, held records and service waits. Report the actual collection mode and whether the source was refreshed, resumed, attempted or skipped. Explain a deliberate skip and give a guided return to verification. Announce fallback to slower individual child reads. Never label a targeted result as project verification.

**Status:** Required for all pm-tools commands. Applies to new features and to existing commands when they are reviewed or modified.

## User expectation

A user must never be left wondering whether an interactive `pm` command is working, waiting, or stuck. Every command that may take noticeable time must announce its purpose before the slow work begins, show useful feedback throughout, and report a clear outcome when complete or when it fails.

This is a product requirement, not an invitation to print excessive diagnostic output.

## Standard approach

Use the existing `core/progress.py` functionality, including `progress.start`, `progress.note`, `progress.finish`, `progress.numbered`, and the CLI's `progress.running()` lifecycle. Do not create a competing spinner, timer, or progress framework.

- **Start:** Identify the specific operation before network, model, large data processing, or long local file I/O begins. For multiple projects or workstreams, identify the current scope.
- **During:** Update when a meaningful stage changes. Include measured counts when available, such as Jira issues retrieved or workstreams examined. Avoid fabricated percentages or estimated time remaining.
- **Still working:** Retain the existing elapsed-time and periodic heartbeat behaviour for long steps; do not leave a silent gap through nested or paginated operations.
- **Complete:** End active progress cleanly before showing normal results. State success or partial completion and any report path.
- **Failure:** Identify the failed stage and provide an actionable explanation. Clean up progress display and never present incomplete output as complete.
- **Fast commands:** Commands that finish immediately may return a concise result without unnecessary animated progress, provided there is no noticeable silent wait.

## Output environments

Interactive terminals should use the existing one-line progress display and elapsed timer. Redirected or non-interactive output should remain readable as plain lines with bounded reminders rather than terminal escape effects. Scheduled jobs, tests, Windows PowerShell, and Linux must behave consistently.

Do not pollute machine-readable output (such as JSON), interactive prompts, or command pipelines with progress text. Route progress appropriately or suppress it when structured output must stay machine-readable. Never print secrets, personal data, or sensitive source content as progress indicators.

## Verification required

For each new command and when changing an existing slow command, add tests demonstrating:

1. Progress starts **before** a mocked slow network or model operation.
2. A multi-stage operation identifies major stages or scope changes, including count updates when available.
3. Completion and failure both cleanly close progress.
4. Redirected output and machine-readable modes remain valid.
5. Tests do not rely on real sleep delays, real Jira credentials, or network access.

Reviewers must verify progress behaviour, not merely successful final output. Existing inconsistent commands should be audited and corrected in bounded follow-up work rather than through a speculative whole-repository refactor.

## Resolved gaps

`pm assess` stage progress (status discovery, issue retrieval, ownership, completed and excluded counts, analysis, and report writing) was added in #41.

`pm today --json` sends progress to standard error and prints only JSON on standard output.

## Terminal acceptance

Size every live update and its clearing padding against the current stream width. Reserve the final column. Test wide characters, combining marks, shrinking windows, redirected streams and a long-running step. Plain mode, NO_COLOR, TERM=dumb and JSON suppress live rewrites. Keep a stable final result with elapsed time, saved progress, limitations and the next action. A changing inventory cannot support a reliable finish estimate. Check both Windows PowerShell and PowerShell 7 with an actual screen reader before making support claims.
