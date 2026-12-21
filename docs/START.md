# Your first working session

[Install and connect Jira](../README.md#set-it-up) · [Guide index](README.md)

Type `pm` in a private terminal. To try a task before connecting, choose **Capture a thought**. Use **Return to saved work** to find the note in the same account and folder.

Choose **Connect a project** for Jira work. Paste the approved project URL, verify the destination, enter your email, press [Enter] for private token entry or type the name of a variable supplied by your organization, and review the settings before saving. Press [Enter] to see commands as they run or choose **No, keep them hidden**. You can change this under **Change or update settings**. Stop after connection or approve a local assessment. Choose **Add a product** if useful, then **Add a workstream**. Check membership and approve the daily list to reach Today without another command. [Enter] at the menu finishes setup. `pm setup` and `pm setup --guided` also start this journey.

To personalize this profile, choose **Try, change, or schedule a working role** in `pm` or **Choose your usual working role** on the next setup visit. Leaving it unset gives you General. [Role choices and return dates](JOURNEYS.md#choose-your-working-role) explain how to cover a colleague.

## Continue from the last saved step

Open `pm` in a private terminal outside the checkout. Choose **Review my saved overview** to check the saved scope and warnings. To change one setting use `pm setup`. [Enter] at a confirmation declines the change. Ctrl+C stops the current step. Check what was saved before repeating a write.

| Where I stopped | What to do now |
|---|---|
| Before saving Jira | Reopen setup and check the link. Unsaved credentials must be entered again. |
| After saving the project | Run `pm assess`. Check the inventory, gaps and report location. |
| After adding Juniper | Run `pm setup` and add a workstream such as Routing. Select the saved product. |
| After saving a workstream | Run `pm workstreams check`. Review any surprising counts before relying on them. |
| After the first daily view | Run `pm` tomorrow. Use `pm today` when ready for a new list. |

If the assessment or Today fails to connect, retry the report or press [Enter] to return to setup with the saved connection and grouping. You can finish there or choose another step. A repeated assessment keeps earlier reports in separate files.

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

Try the corrected link, email, short name, or menu number when prompted. If a label has no open matches, check the spelling or choose a component when offered. Setup keeps the workstream name and product while you try again. [Enter] at a numbered menu goes back. Leaving a step discards its unsaved answers.

If no local AI server answers, start an approved server and choose **[R]** to scan again. To keep working without AI, return to setup. An approved download can remain installed if you cancel saving the selection.

## Restore sign-in

In `pm` choose **Change or update settings**, then **Manage sign-ins**. The shortcut is `pm signin`. In guided Doctor you can also press [S].

For a new secret, select private entry. Check the service, account and address before agreeing to a read. After a successful check approve saving the reference. Windows uses Credential Manager, macOS uses Keychain and Linux needs an unlocked Secret Service. If access fails, unlock the store or ask IT for an approved environment variable.

For an old password or token in settings, choose **Move the existing secret out of the settings file**. Do this separately for each service. Check both Jira and Confluence even if they share a token. Protect old backups and ask the owner about rotation. Removing a stored entry leaves its reference in settings until you provide a replacement. It does not revoke the token at the provider.

With input, output and errors all connected to a private terminal, interactive reads such as `pm today` can restore a missing credential and continue in the selected scope. Writes need separate review. Setup also offers sign-in. The overview withholds findings when a required credential is missing. Guided Doctor can restore the reference separately.

1. Check the service and where its credential is kept. An environment variable is a name your computer uses to supply a secret to a program. Never paste the secret into a command or a variable **name** prompt.
2. For a missing variable, use your approved secret manager to restore the name shown. Choose **Retry with the current credential**. If the manager starts a new terminal, reopen `pm doctor --guided` there.
3. If sign-in fails, check your account and renew an expired token with the provider. Have your administrator or approved tool make the replacement available in a variable. If the name stayed the same, retry. Otherwise choose **Use a replacement** and enter only its name. This works for an old token saved in the file too.
4. Check the destination before confirming. If the check succeeds, review which service will use the new reference. Approve only the intended change. Other services keep their settings. If a second service needs help, check it separately.

For a local AI key, recovery checks the selected server’s model list on this computer. It runs no model. If the list is public, it cannot prove that a key works. Restore the original variable with your approved tool and reopen Doctor.

[Enter] at the menu cancels. A failed check keeps your earlier settings. If the file changed during recovery, reopen Doctor and review the current settings. A successful login alone cannot confirm every permission.

## Something went wrong

For a timeout, check network access or your workplace VPN. For a service outage, wait and retry. Keep your credentials in place.
For denied access, ask the service administrator to check your permissions.
After saving a project, use `pm doctor --guided` and choose **Check live access**. Press **[M]** to look through the menu.
If an explicit file is missing, restore its path. [Check the settings location](REFERENCE.md#where-your-files-are) before making another copy.

## Start each day

Choose **Review my day** in `pm`. Select scope, read the priorities, and check omissions. Choose **Review a saved daily action** later to inspect an exact change. Each new daily list reserves new numbers. The direct read is `pm today --plain`.

## Remember something

Choose **Capture a commitment or follow-up** for an immediate reminder or **Capture a thought** in a private terminal. Check the storage message before typing. **Return to saved work** lets you read it, make it a follow-up, and clear the reminder later. [Inbox recovery](EVERYDAY.md#inbox-recovery) covers interrupted filing.

## Check a decision

Choose **Investigate a decision**. Enter the subject and optionally a private name. Check the authority and date of each citation. With no searchable copy, first review [what you may collect](INVESTIGATE.md).

## Prepare and report

Choose **Prepare a private meeting brief** for your own questions. Choose **Prepare an update** for an audience draft. Review saved files and recipients separately. [Everyday work](EVERYDAY.md) · [Role guides](roles/README.md) · [Optional inference](../INSTALL.md#local-model)
