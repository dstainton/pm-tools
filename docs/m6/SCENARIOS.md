# Cognitive accessibility comparison

[Original journeys and measurements](JOURNEYS.md) · [Reproducible checks](../../tests/test_m6.py) · [Private walkthrough](../MAINTENANCE.md)

These are synthetic paths and interface counts. The baseline is the accepted assessment, including the older guided setup. A command is an invocation by the user. The new paths start at the familiar Today entry, using its printed guided option or opening that option directly. Opening ordinary Today first adds one invocation. The menu presents at most six alternatives on a page and asks for one decision at a time. Enter on a menu goes back. Effects are shown before approval. Direct commands remain shorter for experienced users.

## Fourteen scenarios

| Scenario | Earlier path and burden | Current path, result and check |
|---|---|---|
| 1. Return after two weeks | Today, changes and status were three invocations. The everyday window was too short for catch-up. | One guided Today session shows local gaps and offers **Catch up after time away**. Use comparison memory. A first run cannot reconstruct time away. Verify that old scans say stale. |
| 2. Renamed page | An ID could survive. A title could point to a replacement. | A current approved ID in place needs zero edits. A different observed identity stops collection. Confirm one authorized URL. Check the ID, space and parent. |
| 3. Page missing or denied | Generic failure, separate settings search and manual change. | Doctor shows the withheld source. Select the binding, paste the full link, review, approve, verify. Zero manual edits and zero copied numeric IDs. Denial is not proof of deletion. |
| 4. Failure after 40 minutes | The user had to choose a restart or continuation. | At a late timeout the single read can recover with zero interventions. Otherwise saved pages, stage, cause and deadline guide one continuation. [Measured trial](performance/README.md). |
| 5. Terminal closed | Uncertainty about saved progress and writer ownership. | Reopen Doctor. Select continuation and approve. The last complete page remains committed. A dead writer releases its lock. Expired work requires a new scan. |
| 6. Scheduled refresh stops | A previous successful refresh could mask a missed start. | Today reports an unconfirmed start after the grace period. Distinguish a recorded registration failure and an absent schedule. External scheduler inspection is needed to establish the actual cause. |
| 7. OneDrive traversal finishes | A completed scan could suggest complete coverage. | Check indexed versus skipped files and skipped directories with unknown descendants in the same result. No estimated missing population. Pinned reparse files remain restricted. |
| 8. Meeting interrupts repair | The person had to reconstruct the diagnostic and next step. | After saving, return to pending verification in Doctor. Zero repeated edits, one continuation choice plus approval. Before approval, re-enter the proposed link. |
| 9. Deferred repair forgotten | One memory-only obligation or a separately created reminder. | Defer the nudge for a day. Coverage stays visible. A different or critical issue remains actionable. A successful recovery is reported on that scan. |
| 10. Unrelated page edit | Jira continuation and verified folder results could both be lost. | One wiki edit, zero unrelated restarts for eligible M6 signatures. A component or assigned scope change still withholds affected results. |
| 11. Competing commands | A second acknowledged note could disappear. | Four competing processes retained four distinct notes and decisions. A conflicting setting requires reopening the current file. No lock deletion. |
| 12. Question with missing evidence | A miss could hide file omissions. | Check the gap even with zero hits. Saved questions and exact lookups use current authorization. A report warning stays in the operator terminal. |
| 13. Independent installation | Three guided connection, Doctor and assessment invocations after installation. | Keep the three direct calls, zero YAML edits and zero numeric IDs for the supported project path. The chooser also works before a workstream. Independent installation and assistance still need observation. |
| 14. Upgrade | Separate migration, optional review and verification commands. | Preview and upgrade, then guided Doctor can review and verify in one session. Keep values with Enter, stop with q, resume from the ledger. Verify first post-migration scans. |

## Four additional demands

| Task | Before | After |
|---|---|---|
| F23. Add and maintain a folder | On the assessed path four invocations and nine inputs before approval. Stopping collection required at least one manual edit. | One guided session. After selecting Add, supply the folder, accept or change its name and choose whether to customize. Three ordinary inputs, then approval and a separate verification choice. Stop without editing YAML. Retained copies are a separate decision. |
| F24. Resume work and commitments | One specialized command and one remembered name per investigation or meeting. A forgotten follow-up might require searching the inbox. | Select a recognizable subject and date. Zero remembered names or identifiers. **Capture a commitment** asks before setting the flag. Return through **Resume saved work or follow-ups**. Clearing the flag keeps the note. No inference from command history. |
| F25. Handle an unavailable source | Six different fixes appeared in one diagnostic transcript. | The first issue is prioritized and a recommended route is placed first. Review one change at a time. Other verified sources remain available. No promised automatic repair of credentials or revoked access. |
| F26. Find an unfamiliar task | Choosing among specialized commands or looking up syntax. | One entry, eleven task choices over two pages. For example, select **Brief my director** for factual leadership output or **Understand a decision** to ask a lexical question. Zero required syntax lookups inside those paths. |

The supported repair, folder and bookmark paths require no additional independently recalled commands, documentation searches or YAML edits once inside the chooser. A URL, file location or organizational choice still requires human knowledge. Setup prerequisites, unsupported links, malformed settings, authorization decisions and third-party scheduler repair can require assistance. An unverified source has a durable status. An unapproved draft has no durable recovery point. Do not count it as saved.

## Timing and observation

Run `PYTHONPATH=. python scripts/measure_journeys.py` from the checkout with the test environment active. These are medians of three local handler tests in milliseconds. They include fixture setup and exclude human reading, decision and typing time. The reopening check ends at dispatch. These are distinct from elapsed time to resume productive work.

| Synthetic path | ms |
|---|---:|
| Stewardship.test_timer_status | 5.1 |
| GuidedJourney.test_repair_and_collect | 72.9 |
| GuidedJourney.test_add_then_stop | 158.6 |
| GuidedMaintenance.test_approval_and_cancellation | 54.5 |
| Intentions.test_private_follow_up_from_today | 24.1 |
| Intentions.test_reopen_by_recognition | 4.4 |
| Collection.test_duplicate_after_resume | 101.5 |

No participant was recruited. Real time to productive work, independent recall, requests for help and recognition rates remain unmeasured. For each path use the [adoption protocol](../ADOPTION.md) with independent participants, synthetic data and approved test accounts. Start the clock at the task prompt and stop at the first correct useful result. Repeat after interruption. Count commands recalled without cues, documentation visits, settings searches and manual edits, identifiers, simultaneous decisions, steps left solely to memory, actions after resumption and facilitator interventions. Ask participants which sources are missing, what was saved, whether a retry will occur and how they know recovery succeeded. Record incorrect claims of completeness separately. Repeat on both PowerShell hosts, plain output and a screen reader. Do not resume routine workplace operation on these synthetic findings alone.
