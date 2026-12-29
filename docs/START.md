# Your first working session

[Check the review build](../INSTALL.md#try-the-task-menu) · [Connect Jira](../README.md#set-it-up) · [Guide index](README.md)

Type `pm` in a private terminal. To try a task before connecting, choose **Capture a thought**. Use **Return to saved work** to find the note in the same account and folder.

If a task is missing, choose **Find another task**. Type a slash and a word such as `/setup` and press [Enter]. Choose the number beside the task. Within a long list, press [M] and [Enter] for the next page. Each number applies only to the page you can see.

## Connect Jira

1. Choose **Connect a project or change scope and sources**. Paste the project link and check the destination before agreeing to connect.
2. Enter your email. Press [Enter] for private token entry or type the name of the variable supplied by your organization. The program checks access.
3. If asked whether to learn commands, press [Enter] to see them or choose **No, keep them hidden**. An earlier choice carries over. To change it later choose **Manage settings and connections**, then **Show the commands pm-tools runs for me**.
4. Review the connection. Approve saving only if the project and sign-in method are correct. A settings update before connection keeps your personal choices. Check locations even before connection under **Manage settings and connections**. Type `/storage` and choose 12 for **See where settings and work are stored**.
5. Stop there or approve a local assessment. Choose **Add a product** if useful, then **Add a workstream**. Check membership and approve the daily list to open Today. At the setup menu [Enter] finishes setup.

The shortcuts `pm setup` and `pm setup --guided` also start this journey.

To personalize this profile, choose **Change my working role** in `pm` or **Choose your usual working role** on the next setup visit. Leaving it unset gives you General. [Role choices and return dates](JOURNEYS.md#choose-your-working-role) explain how to cover a colleague.

## Continue from the last saved step

Open `pm` in a private terminal outside the checkout. Choose **Find another task**, type `/summary`, then choose **Review my saved overview** to check the saved scope and warnings. To change one setting use `pm setup`. [Enter] at a confirmation declines the change. Ctrl+C stops the current step. Check what was saved before repeating a write.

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

Try the corrected link, email, short name, or menu number when prompted. If a label has no open matches, check the spelling or choose a component when offered. Setup keeps the workstream name and product while you try again. At a menu, check the prompt. [Enter] takes the displayed default or leaves a step without a default. Leaving a step discards its unsaved answers.

If no local AI server answers, start an approved server and choose **[R]** to scan again. To keep working without AI, return to setup. An approved download can remain installed if you cancel saving the selection.

## Restore sign-in

In `pm` choose **Manage settings and connections**, then **Manage sign-ins and move passwords out of settings**. The shortcut is `pm signin`. In guided Doctor you can also press [S].

For a new secret, select private entry. Check the service, account and address before agreeing to a read. After a successful check approve saving the reference. Windows uses Credential Manager, macOS uses Keychain and Linux needs an unlocked Secret Service. If access fails, unlock the store or ask IT for an approved environment variable.

For Jira, Confluence and local AI, select the service. To move a secret already in the file, choose **Move the existing secret out of the settings file**. Check Jira and Confluence separately even if they share a token. A server with a public model list cannot verify a key. For an inline key on that server, choose **Move the same key to an approved variable without contacting the server**. This compares the values locally.

For SharePoint client secrets and Teams publishing links, including older webhook settings, ask your administrator to put the current value in an approved environment variable first. Choose the matching entry and type only the variable name. Review the match before agreeing to replace the value in the file. This check stays on your computer. It cannot confirm access or delivery. Renew an existing variable through your approved secret manager.

After confirmed removal the file marks the sign-in as removed. Replace it before using that service. Without local AI you can still set up Jira, add a workstream, change the report audience, review settings, schedule a refresh or open Today. Guided drafts tell you when they use facts only. For a direct report, use `pm report --facts`. You still need access to the sources selected for that report. Removal on this device leaves the provider token active. If removal is uncertain, check the store before retrying. Protect old backups and ask the owner about rotation.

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

Choose **Review today’s priorities and follow-ups** in `pm`. Select scope, check **Status today**, and read due follow-ups. [Recognize review-only suggestions](EVERYDAY.md#personal-review-or-jira-change) before selecting a Jira change. Choose **Review a saved daily action** later to inspect an exact change. Matching suggestions keep their numbers. Check the separate Today and triage lists. The direct read is `pm today --plain`.

## Remember something

Choose **Capture a commitment or follow-up** for an immediate reminder or **Capture a thought** in a private terminal. Check the storage message before typing. **Return to saved work** lets you read it, make it a follow-up, and clear the reminder later. [Inbox recovery](EVERYDAY.md#inbox-recovery) covers interrupted filing.

## Check a decision

Choose **Investigate a decision**. Enter the subject and optionally a private name. Check the authority and date of each citation. With no searchable copy, first review [what you may collect](INVESTIGATE.md).

## Prepare and report

Choose **Prepare a meeting brief** for your own questions. Choose **Prepare an update** for an audience draft. Review saved files and recipients separately. [Everyday work](EVERYDAY.md) · [Role guides](roles/README.md) · [Optional inference](../INSTALL.md#local-model)
