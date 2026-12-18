# Your first working session

[Install and connect Jira](../README.md#set-it-up) · [Guide index](README.md)

## Continue from the last saved step

Open `pm` in a private terminal outside the checkout. Check the saved scope and warnings. To change one setting use `pm setup`. Enter at a confirmation declines the change. Ctrl+C stops the current step. Check what was saved before repeating a write.

| Where I stopped | What to do now |
|---|---|
| Before saving Jira | Reopen setup and check the link. Unsaved credentials must be entered again. |
| After saving the project | Run `pm assess`. Check the inventory, gaps and report location. |
| After adding Juniper | Run `pm setup` and add a workstream such as Routing. Select the saved product. |
| After saving a workstream | Run `pm workstreams check`. Review any surprising counts before relying on them. |
| After the first daily view | Run `pm` tomorrow. Use `pm today` when ready for a new list. |

Project-only users can stop after assessment. Notes, source checks and authorized knowledge search remain available.
If the project has no suitable components, use an existing Jira label for the first workstream or stay with the project view.
If you already use a custom grouping field, guided setup can take an exact field value. [Check membership settings](REFERENCE.md#products-and-workstreams).

## Check story points

If your team uses estimates, choose **More options** in `pm setup --guided`, then **Connect Jira story points**.
Confirm the numeric field name and ID with your Jira administrator. The choice applies to all configured projects.
Approve the preview only if they use the same field. If unsure, leave it blank.
When estimates are required, unverified stories cannot pass that check. You can still review other gaps.
In delivery tables, **Unverified** means a field could not be checked. In metrics JSON, `estimate_unverified: true` marks partial values.
After a change, run `pm lint --refresh` with a workstream to check the latest values.

## Correct an answer

Try the corrected link, email, short name, or menu number when prompted. If a label has no open matches, check the spelling or choose a component when offered. Setup keeps the workstream name and product while you try again. Enter at a numbered menu goes back. Leaving a step discards its unsaved answers.

If no local AI server answers, start an approved server and choose **R** to scan again. To keep working without AI, return to setup. An approved download can remain installed if you cancel saving the selection.

## Restore sign-in

Open `pm doctor --guided` in a private terminal. Choose **s** for **Check or restore sign-in**.
Setup also offers sign-in. The overview withholds findings when a required credential is missing. Guided Doctor can restore the reference separately.

1. Check the service and where its credential is kept. An environment variable is a name your computer uses to supply a secret to a program. Never paste the secret into a command or a variable **name** prompt.
2. For a missing variable, use your approved secret manager to restore the name shown. Choose **Retry with the current credential**. If the manager starts a new terminal, reopen `pm doctor --guided` there.
3. If sign-in fails, check your account and renew an expired token with the provider. Have your administrator or approved tool make the replacement available in a variable. If the name stayed the same, retry. Otherwise choose **Use a replacement** and enter only its name. This works for an old token saved in the file too.
4. Check the destination before confirming. If the check succeeds, review which service will use the new reference. Approve only the intended change. Other services keep their settings. If a second service needs help, check it separately.

For a local AI key, recovery checks the selected server’s model list on this computer. It runs no model. If the list is public, it cannot prove that a key works. Restore the original variable with your approved tool and reopen Doctor.

Enter at the menu cancels. A failed check keeps your earlier settings. If the file changed during recovery, reopen Doctor and review the current settings. A successful login alone cannot confirm every permission.

## Something went wrong

For a timeout, check network access or your workplace VPN. For a service outage, wait and retry. Keep your credentials in place.
For denied access, ask the service administrator to check your permissions.
After saving a project, use `pm doctor --guided` and choose **Check live access**. Press **m** to look through the menu.
If an explicit file is missing, restore its path. [Check the settings location](REFERENCE.md#where-your-files-are) before making another copy.

## Start each day

```text
pm today
```

Check scope, freshness, and incomplete sources. Use `pm today --plain` for simpler text. Wait for a successful result. Only numbered actions can be selected. If the action you want is **17**, type `pm do 17`. Check the ticket and preview before confirming. Cancel if anything looks wrong. A new list gets new numbers. Never use a number from an older list.

## Remember something

```text
pm note
pm inbox --find routing
```

At the prompt enter a synthetic thought such as **Check Juniper routing**. Use the **note number** returned by the inbox. If it is 7, set a review date and deadline using your own dates.

```text
pm inbox edit 7 --review 2027-03-08 --due 2027-03-12
pm inbox list 7
```

The reminder returns on the review date or sooner for a close deadline. When finished, use `pm inbox edit 7 --clear-follow-up` to keep the note without the reminder.

## Check a decision

Only after approval for local copies, run `pm knowledge sync`, then `pm knowledge status`. Repeat sync for an unfinished page budget. Replace Juniper with a familiar project or issue.

```text
pm knowledge ask "What was approved for Juniper?" --lexical
```

Check the citations and gaps against the originals. An incomplete source or a proposal can leave the answer unresolved. See [approved folders](FILES.md) and [maintenance](AUTOMATION.md#knowledge-refresh).

## Prepare and report

```text
pm brief --for "Planning" --facts
pm report --facts
```

These commands work without chat. Review the saved files, coverage, and intended recipients. Keep private notes and terminal output separate. For your next session, open `pm` or `pm help`. See [everyday commands](EVERYDAY.md), [role guides](roles/README.md), and [optional inference](../INSTALL.md#local-model).
