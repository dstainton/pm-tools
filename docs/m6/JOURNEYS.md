# C. Coming back, getting help and finishing work

[Review index](README.md) · [Evidence](VERIFICATION.md) · [Proposed safeguards](OPERATIONS.md)

## A. Cognitive accessibility throughout the lifecycle

A predictable daily entry helps with initiation. Recent items and due dates support prioritization. The main losses occur at handoffs, when a person must hold a result in working memory, decide what is missing and remember to check again. Interruptions make those handoffs particularly costly. The assessment considers ADHD-related demands without assuming that all users work alike.

| Workflow | What helps today and what the person must supply | Proposed reduction in effort and closure |
|---|---|---|
| Install and start | Installer, help and role guides exist. The user must recognize prerequisites, terminal, PATH, trusted script and which executable ran. | One approved route per platform, prerequisites checked before changes, clear alternative for managed devices, private location and confirmation from a new shell. |
| Connect a project | Guided validation and redacted preview work. Legacy setup, init and guided routes differ. A user may need help with credentials or a missing environment variable. | Lead with the guided project path and explain permission failures. After save show verified project, omitted options and one next task. Leave unsupported permissions to the authorized administrator. |
| Product and workstream | Numbered guided choices and component checks exist. Product versus stream, inheritance, broad access and overlap take interpretation. | Preview included and unclaimed work, show a sample and explain alternatives. Let users assess the project without inventing a workstream. Confirm effective selection. |
| Locate, change or stop a source | Doctor shows path after loading. Setup, update and runtime select differently. Adding files requires discovery and several scope, pattern and limit choices. Removing a root requires a private edit. | Show active source list, origin of overrides, protected defaults and consequences. Group advanced limits behind details. Confirm retention, automatic inclusion, saved edit and pending sync separately. |
| Upgrade | Defaults review, Enter to keep, and deliberate stop exist. A person must distinguish code, migration, stale comments, old model hints and post-upgrade checks. | One summary of changes affecting use and a resumable review. Show preserved settings, follow-up checks and rollback guidance. Never replace chosen inference settings based on comments. |
| Start and return | Today prioritizes actions, scope, current matters, reminders and recent changes. Long goals, uncapped issue strings or a failed gather can obscure health. The user must know about changes and its window. | Place short safety and recovery cues near scope. Show window explicitly. Offer a scoped catch-up from a known baseline without silently advancing it. |
| Collect and wait | Heartbeats, counters and continuation exist. Users must decode 13 counters, know when to stop and decide whether a new terminal is safe. | Lead with availability, saved progress, elapsed time and one action. Keep raw reconciliation behind details. Say what Ctrl+C or another writer does. |
| Ask, search and resume | Answers show gaps and exact citations. A miss, a bounded result and a withheld source need different interpretations. Saved questions require remembering a name and original citation number. | Show coverage before conclusions. Provide a private chooser of saved inputs. Distinguish rerun from original-reference inspection and explain unavailable revisions. |
| Troubleshoot | Doctor attaches concrete commands. Six distinct suggestions still require triage. Fixing YAML and checking the outcome are separate mental tasks. | One impact-ranked step with review, defer and resume. Carry unresolved verification until a matching successful check. |
| Notes, decisions and commitments | Fast capture, optional dates, search, follow-ups and lint dispositions support working memory. The user must set a reminder, protect shared storage and reconcile uncertain filing. | Keep capture frictionless. Offer a reminder at review time. Surface pending filing and recovery privately. Never infer a commitment, resend or silently drop it. |
| Meeting preparation | Named comparisons, factual mode, selected notes and private reopen help. Users need to remember options, selection names and which output can be shared. | Recognize prior meeting and scope, label private screens separately, offer reopen and say whether comparison changed. |
| Report and distribute | Audience filters, references, explicit windows and checkpoint safeguards exist. A user must check omissions, destination, permissions, publishing outcome and converter fidelity. | State file, period, audience, coverage, checkpoint result and separate approval status. Keep private diagnostics outside the shareable artefact. |
| Schedule and maintain | Opt-in task and saved last attempt exist. Users must visit Task Scheduler or install cron and remember to verify subsequent execution. | Show saved, activated, due, attempted and verified as separate facts. On next foreground use surface missed work and remediation. |

Keep headings meaningful when read aloud. Put the consequence before detail and retain short labelled choices with a safe exit. Support keyboard-only flows, reflow at high zoom, words alongside colour, explicit time zone and absolute dates alongside relative times. Avoid blinking, timers requiring a response and repeated announcements. Use opt-in detail for raw counts, private paths and technical command options. A business analyst needs a clear distinction between “decision unknown” and “no decision”. A scrum master must see which blocker endpoint is unverified. A PM needs coverage and authority before distribution. These requirements apply independently of model availability.

## Fourteen scenario tests

Each row is a proposed acceptance trial. “Recognizes” and “independently” require observation. Dates, messages, record counts and side effects can be automated.

| Scenario | Current behaviour | Cognitive burden and operational risk | Proposed behaviour and measurable acceptance |
|---|---|---|---|
| 1. Return in 14 days | Stale snapshot flagged, everyday movement normally one day. Catch-up uses separate scoped memory. | Recall the right period or miss older work. | Seed day 2 change, open day 14. Today shows actual window, overdue reminders, missing sources and one prompted catch-up. Full and filtered checkpoints stay unchanged until successful authorized comparison. |
| 2. Renamed page | Stable ID may survive. Title can miss or find another page. | Guess at a rename and risk rebinding. | Same verified ID, space and parent produce one rename notice and continuous history. A reused title with a different ID produces zero automatic substitutions. |
| 3. Page removed or inaccessible | Default wiki plan can fail before inventory. 404 is ambiguous. | Diagnose absence and risk treating it as deletion. | Inject denied, missing, moved and archived variants. Correctly classify what is known, withhold affected records, show affected scope and offer one safe check. |
| 4. Failure after 40 minutes | Generic error with accumulated counters. | Fear lost work or restart too soon. | Inject a late timeout. Show last committed page, remaining window, availability and recommended continuation. Resume with the same token and no repeat of committed inventory pages. |
| 5. Terminal closed | Open generation remains interrupted, lock releases on death. | Wonder if another instance is running. | Kill after one commit and during next page. Reopen with no false busy or completion. Resume once, match uninterrupted references, never expose the partial page. |
| 6. Scheduled refresh stops | Prior success can remain visible until stale. | Remember the external scheduler or rely on aging data. | With a known missed 12-hour slot show unconfirmed or missed start at next invocation before expiry. No warning on a never-scheduled control. Manual refresh cannot clear a task fault. |
| 7. OneDrive scan finishes | Complete plus skip details. | Infer completeness from six hits. | Replay W3. First summary names six indexed and 869 uncertain entries, unknown descendants and separate other omissions. No percentage or estimate of documents lost. |
| 8. Meeting interrupts repair | Diagnosis and targeted fixes lack shared step memory. | Reconstruct choices or repeat an edit. | Interrupt before approval and after save. First returns to validation without stored secrets or implied consent. Second resumes verification without writing again. |
| 9. Deferred repair forgotten | Manual note possible. No linked operational reminder. | Remember to create and retire a separate reminder. | Defer to a date, restart, cross date. One due prompt, earlier escalation for increased risk, none after verified resolution. Limitations remain visible. |
| 10. Unrelated configuration change | Whole workstream fingerprint changes. | Predict affected scans or lose hours. | Under approved D2 design change only a wiki ID. Jira cursor and verified file remain valid. Change actual membership or account and affected results immediately withhold. Before approval preview the current broad impact. |
| 11. Conflicting processes | Knowledge writer refused. Some file writers lose updates. | Decide whether to close another terminal. | Race two maintenance writers, two captures and a reader. Exactly one maintenance writer, no falsely acknowledged lost note, no partial results, unrelated reads proceed. |
| 12. Question with missing evidence | Coverage and gaps present, sometimes below the answer or only in limitations. | Mistake missing evidence for a negative decision. | Hit, miss, exact reference and reopened brief all qualify material gaps before interpretation. Zero citations from withheld units. No private warning in audience files. |
| 13. Independent installation | Guided Jira path works in fixtures. Daily use needs a workstream. | Prerequisite and setup choices can stall initiation. | Colleague installs from published instructions, cancels and retries denied setup, verifies, assesses, adds a stream and opens Today with zero facilitator interventions, model requirements or YAML edits. |
| 14. Upgrade | Update and review preserve choices. Comments can remain outdated. | Confuse a new default with an obligation. | After approved upgrade user identifies active file and relevant changes, keeps settings, resumes a note and checks evidence. Compare config values, consent, prior memory, references and schedule path. No silent model changes. |

## Measuring cognitive effort

The following are reproducible **path counts**, not estimates of comprehension. Count a command once per invocation, including repeats. Count unprompted recall only when a user must select a command or option without a current prompt or visible instruction. A path with a printed next step can have several commands and zero recall. Measure from the same starting state on both versions.

| Task and starting state | Current baseline or observable demand | Proposed target |
|---|---|---|
| New Jira connection after installation | Guided setup → doctor → assess, 3 invocations. Last two printed by setup. Zero YAML edits and zero numeric IDs on this path. | Preserve. Record credential, PATH and authorization help separately. |
| Add a folder from an ordinary day | Today → add-folder → scoped sync → status, 4 invocations on this chosen path. Add-folder is absent from the daily screen. Nine inputs before confirmation including two limits. | Prompt the route. Keep authorization explicit. Zero unprompted recall beyond Today, no manual edit. |
| Stop one folder | Documented procedure requires locating one file and at least one YAML edit, plus schedule and retention decisions. | Zero manual edits, no implicit broad purge. One decision at a time. |
| Resolve W1 | Status → scoped sync → status, 3 invocations for this check path. Generic failure offers retry or restart. User must distinguish two consequences. | One prompted continuation, automatic outcome check, no memory-only step. |
| Interpret W4 | Six distinct suggested commands in one owner session. No integrated defer or restoration confirmation. | One primary next action per step and a bounded summary. No unlinked deferred step. |
| Resume a saved question or meeting | One command if the saved name is known. A reference can be inspected by number instead of a long digest. | Preserve direct invocation and let the user recognize a saved name privately. |
| Return after a break | Today → changes → status, 3 invocations on this example path. No direct proof of missed scheduler starts. | One entry identifies gaps, scope and next step. No implied approval of later actions. |

For each trial record distinct unprompted commands and flags, help/document visits, file searches, YAML edits, technical identifiers copied or located, maximum simultaneous decisions, outstanding steps with no durable cue, actions to resume, assistance events and type. Time from re-entry to first correct productive action, separating source wait from user time. Record whether the user can describe what is available, what was saved, the next automatic event and whether recovery is verified. Score each against seeded ground truth, including false declarations of recovery. Report raw successes over attempts, individual barriers, median and range of time by task and role, with sample size. Do not invent baseline time or success rates. W5 documents assistance across ten needs without standardized timings or counts of interventions.

Zero extra recall, zero YAML and zero memory-only maintenance steps are feasible design targets for supported routine paths. Policy decisions, initial credential provisioning, inaccessible machines, unsupported custom configuration and manual cron installation may require help. Count these attempts and report exceptions separately. Require visible degradation and verified closure in every seeded material case. Automated assertions establish message presence and persistence. Only observed trials can establish recognition and trust. See [human protocol](VERIFICATION.md).

## Nine terminal comparisons

The current excerpts are shortened illustrations based on renderers and observations. The after examples are **proposed only**. Names, dates, outcomes and fault types are illustrative. The timeout below is a synthetic fault. `pm doctor --guided` does not exist at this revision. Maintenance choices never use daily Jira action numbers.

### 1. Daily startup

```text
Current
$ pm today
Scope | All configured workstreams
NEEDS YOU (1)
  42  APP-17  Confirm delivery
... current matters and freshness ...
Knowledge incomplete | confluence unavailable. Run pm knowledge status for recovery.

Proposed
$ pm today
All workstreams | Movement since yesterday
One decision needs review. Confluence updates are missing.
Check the source with pm doctor --guided
Delivery | 42  APP-17  Confirm delivery
Preview with pm do 42
```

### 2. Knowledge health warning

```text
Current
$ pm knowledge status
Last refresh complete | 2026-01-05T06:30:00+00:00
jira: complete  2026-01-05T06:30:00+00:00

Proposed
$ pm knowledge status
Jira is searchable. The 18:30 UTC refresh has no confirmed start.
Last scan began 2026-01-05 06:25 UTC. It finished at 06:30.
Verification expires 2026-01-06 06:25 UTC.
Check the scheduled task with pm doctor --guided
```

### 3. Guided troubleshooting

```text
Current
$ pm doctor
To address these:
  pm doctor --discover-fields
  pm coverage
  pm setup --section confluence --workstream W
  ...

Proposed
$ pm doctor --guided
First of 2 problems affecting your work
Confluence updates stopped. The W page could not be verified.
Jira is still available. No settings changed.
Check the page link now? [y/N]  Other choices: later, details, quit
```

### 4. Confluence reference repair

```text
Current
$ pm setup --guided
This scope already has a documentation source. Nothing saved.

Proposed
Paste the current page link or press Enter to leave it unchanged.
> https://example.atlassian.net/wiki/spaces/DOC/pages/11/Plan
Verified page 11, “Plan”, in DOC under Team.
Replace the old title binding for W in your personal settings?
This will require fresh verification of Jira, files and Confluence.
Save this change? [y/N] y
Settings saved. Confluence evidence is still withheld.
Start an authorized Confluence scan now? [y/N] y
Scan verified. W is searchable again.
Jira and files still need verification. Review the next step? [y/N]
```

This example deliberately shows current broad invalidation until D2 is approved.

### 5. Failed Jira synchronization

```text
Current
jira: unavailable
  58736 scanned, 28928 retrieved, 28928 committed, 28928 indexed, ...
  Check source access and scope. Retry sync or use --restart.

Proposed
Jira stopped after 43 minutes while reading comments.
The request timed out. The retry budget is spent.
28,928 records saved. Jira is withheld pending verification.
No automatic retry is scheduled. Other verified sources remain available.
Continue with pm knowledge sync --source jira --pages 200
```

For the original incident the honest cause line is “The cause was not recorded.”

### 6. Continuation

```text
Current
Page budget reached. Run sync again to continue.

Proposed
$ pm knowledge sync --source jira --pages 200
Continuing after the last saved page. 6,287 records retained.
18 hours remain in this verification window.
Ctrl+C stops after the last committed work. The current page may repeat.
...
Jira verified. 30,100 records are searchable.
No further action required for this scan.
```

### 7. Limited file coverage

```text
Current
files:Plans: complete
  869 skipped (link, mount, reparse point or uncertain local availability).
  Check originals.

Proposed
Plans scan finished. Coverage is limited.
6 documents indexed. 869 entries could not be verified.
Skipped folder count unknown. Contents below them are unknown.
11 format exclusions and 1 size exclusion.
A missing match cannot rule out a document.
Review folder coverage with pm doctor --guided
```

### 8. Deferred maintenance

```text
Current
$ pm note --follow-up "Check the register mapping"
Captured #7. Nothing else needed now.

Proposed
> later
Review on which local date? 2026-01-12
Saved for 2026-01-12. No configuration change.
Decision status remains unknown. Today will remind you on return.
...
$ pm today
Due today | Check the decision register mapping.
Resume with pm doctor --guided
```

### 9. Returning after two weeks

```text
Current
$ pm today
MOVED SINCE YESTERDAY (0)
  No status changes.
... knowledge status is reported separately ...

Proposed
$ pm today
All workstreams | Last full catch-up 2026-01-05, 14 days ago
Today's movement covers one day. Earlier changes need review.
One overdue follow-up. Jira knowledge expired.
A saved page correction is waiting for verification.
Resume verification with pm doctor --guided
For the full change window use pm changes
No comparison date has moved.
```

Use the actual comparison timestamp, not an assumption that the user was away. If no baseline exists, say which default period is available. On a project-only profile show the verified project and prompt assessment or guided setup without inventing an empty workstream list.
