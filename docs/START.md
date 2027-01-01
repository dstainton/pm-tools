# Your first working session

[Check the review build](../INSTALL.md#try-the-task-menu) · [Connect Jira](../README.md#set-it-up) · [Guide index](README.md)

Type `pm` in a private terminal. To try a task before connecting, choose **Capture a thought**. Use **Return to saved work** to find the note in the same account and folder.

If a task is missing, choose **Find another task**. Type a slash and a word such as `/setup` and press [Enter]. Choose the number beside the task. Within a long list, press [M] and [Enter] for the next page. Use the number shown beside the task. In setup, filtering keeps the original numbers. Press [B] to clear a filter or go back.

## Connect Jira

Choose **Connect Jira or change scope and sources**. You can also start or resume with `pm setup` or `pm setup --guided` in PowerShell or another private terminal. To answer [Y], type `Y` and press Enter. Pressing Enter alone takes the choice shown beside [Enter].

1. **Find the project.** Open a Jira issue and copy the address at the top of your browser. For example, `https://example.atlassian.net/browse/APP-42` selects project **APP**. A link containing `/wiki/` belongs to Confluence. You can add it later.
2. **Check the destination.** Compare the site and project code on screen with Jira. Choose [C] to correct a mistake. Continue only if you recognize the site. It will receive your email and API token to check access.
3. **Sign in.** Enter the email you use for Jira. An API token is a private code pm-tools uses to sign in as you. Press [Enter] for the link to create a token and the hidden prompt. Paste your approved token there and press Enter. An empty-looking line is normal. If your organization has already set up a variable, type only its name, such as `JIRA_TOKEN`, at the visible prompt. Keep your password private. Wait for confirmation that you can access the project.
4. **Check how you learn commands.** The preview shows whether pm-tools will display the commands it runs. You do not need to type them. Command examples start on. Choose [C] to hide them at the first review or change them later under **Manage settings and connections**, then **Show the commands pm-tools runs for me**. Setup keeps an earlier choice.
5. **Review the connection.** Check the project and sign-in method. [Y] saves the settings on this device. A pasted token goes into the operating system’s credential store. For a variable, only the name is saved. Look for **Project saved**. You can stop here and return later. Your inbox stays in place.

To check storage locations even before connecting, open **Manage settings and connections**, type `/storage` and choose **See where settings and work are stored**.

## Decide what to review

**For a daily list**, choose **Add a workstream for Today**. A workstream is a group of issues you want to follow. [Enter] at the setup menu finishes and keeps your earlier saves.

1. If you have products, choose the one that groups this work in reports or **No product**. You can use Today without creating any products.
2. Open an issue you expect to see. Find **Components** in the Jira details and select the same value in setup. If your team uses **Labels**, check the label on an issue first. Switching to labels sets the rule for all workstreams.
3. Check the project, matching rule and number of open issues. A matching parent can bring in child issues. Use [C] to correct the rule. Check the suggested name and short code, for example `Refunds` and `REF`. Use [E] to edit them. [Y] saves the rule and [Enter] discards it.
4. Choose whether to open **Today**. This reads Jira and replaces the saved daily list on this device. Jira issues and inbox notes stay unchanged.

**For a project overview**, choose [A] to assess the whole project. Review the private report location before you agree. Each open issue appears once in the review order. One overdue issue with no assignee can count towards two flags. A field marked **not checked** identifies missing evidence.

**For other setup tasks**, choose [M] when the short menu appears. You can add a product such as Billing, connect documents or choose **More options**. The product name suggests a short code for reports. Use [C] to change the code before saving.

If you already use local search, changing groups may hide older results until the affected sources are verified again. Saving a group starts no scan. Existing schedules will use the new settings.

## Connect documents when ready

For a **Confluence page or folder**, open it on the same site as Jira. Copy the full address from your browser. For example, a page address might end in `/wiki/spaces/APP/pages/123` and a folder address in `/wiki/spaces/APP/folder/456`. If you have a short `/wiki/x/` sharing link, open it first and copy the address after the page loads.

When you first connect, pm-tools asks permission to use your Jira sign-in. It checks the account first, then the page or folder. If the account check fails, the link is still untested. If the link check fails, choose **2** before pasting a different address at the next prompt. Press **Enter** to leave the step and keep earlier saves. You can set up workstreams without Confluence.

If an older version confirmed your account and then showed **HTTP 410**, the page may still be available. After updating, reopen `pm setup --guided` and try the same full address. You can keep your saved settings and sign-in. If the check still fails, share the failed step and code with support. Keep your API token private.

After a successful check, confirm the title and space before choosing which group should use the link. You decide separately whether to save the link and whether to copy content for local search. That check covers all configured Confluence locations. It can include pages below the link and their comments.

For **SharePoint or OneDrive**, use **More options** and choose document folders. Open an approved, synced folder in File Explorer or Finder. Copy the folder path, such as `C:\Work\Billing`. The path check reads no documents. Some synced folders and their parents cannot be verified as local even if they open normally. Use another approved path or skip this step. Review the scope, file types and limits before saving. [C] changes the settings. A separate approval starts the scan. See [folder safety and limits](FILES.md).

To personalize this profile, choose **Change my working role** in `pm` or **Choose your usual working role** on the next setup visit. Leaving it unset gives you General. [Role choices and return dates](JOURNEYS.md#choose-your-working-role) explain how to cover a colleague.

## Continue from the last saved step

Open `pm` in a private terminal outside the checkout. Choose **Find another task**, type `/summary`, then choose **Review my saved overview** to check the saved scope and warnings. To change one setting use `pm setup`. [Enter] at a confirmation declines the change. Ctrl+C stops the current step. Check what was saved before repeating a write.

| Where I stopped | What to do now |
|---|---|
| Before saving Jira | Reopen setup and check the link. Unsaved credentials must be entered again. |
| After saving the project | Run `pm assess`. Check the inventory, gaps and report location. |
| After adding a product or stopping before saving a workstream | Run `pm setup --guided`. Check the saved products and choose **Add a workstream for Today**. Choose your existing product when prompted. |
| After saving a workstream | Run `pm workstreams check`. Review any surprising counts before relying on them. |
| After the first daily view | Run `pm` tomorrow. Use `pm today` when ready for a new list. |

If the assessment or Today fails to connect, retry the report or press [Enter] to return to setup with the saved connection and grouping. You can finish there or choose another step. A repeated assessment keeps earlier reports in separate files.

Project-only users can stop after assessment. Notes, source checks and authorized knowledge search remain available.
If the project has no suitable components, use an existing Jira label for the first workstream or stay with the project view.
If you already use a custom grouping field, guided setup can take an exact field value. [Check membership settings](REFERENCE.md#products-and-workstreams).

## Check story points

If your team uses estimates, choose **More options** in `pm setup --guided`, then **Connect Jira story points**.
Find the estimate on a Jira issue and compare its field name with the proposed field. If two fields have the same name, check the identifiers with your administrator. The choice applies to all configured projects.
Approve the preview only if they use the same field. If unsure, leave it blank.
When estimates are required, unverified stories cannot pass that check. You can still review other gaps.
In delivery tables, **Unverified** means a field could not be checked. In metrics JSON, `estimate_unverified: true` marks partial values.
After a change, run `pm lint --refresh` with a workstream to check the latest values.

## Correct an answer

Try the corrected link, email, short name, or menu number when prompted. If a label has no open matches, check the spelling or choose a component when offered. Setup keeps the workstream name and product while you try again. At a menu, check the prompt. [Enter] takes the displayed default or leaves a step without a default. Leaving a step discards its unsaved answers.

If no local AI server answers, start an approved server and choose **[R]** to scan again. Press [D] for hardware details or [Enter] to keep working without changing AI settings. An approved download can remain installed if you cancel saving the selection.

## Restore sign-in

In `pm` choose **Manage settings and connections**, then **Check, replace, or remove a sign-in**. The shortcut is `pm signin`. In guided Doctor you can also press [S].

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
