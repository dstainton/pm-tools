# Your first working session

Try [one current issue](REFRESH.md#in-a-meeting) from Today first. The live result is for immediate use. Collect approved evidence before relying on saved searches.

Once connected, open [the private chooser](MAINTENANCE.md) with `pm today --guided`. It can reach notes and guided Doctor before your first workstream.

[Install pm-tools](../INSTALL.md) and run `pm setup --guided` with your Jira Cloud project link. Check the site before entering credentials. Use a private terminal.

## Check access

```text
pm doctor
pm assess
```

Check the project name, warnings, and assessment file location. If you have only a project, you can stop here. Run `pm setup --guided` again to add a product and workstream for the daily screen.

## Start each day

```text
pm today
```

Check scope, freshness, and incomplete sources. Use `pm today --plain` for simpler text. Wait for a successful result. Only numbered actions can be selected. If the action you want is **17**, type `pm do 17`. Check the ticket and preview before confirming. Cancel if anything looks wrong. A new list gets new numbers. Never use a number from an older list.

## Remember something

```text
pm note "Check supplier consent"
pm inbox --find supplier
```

Use the **note number** returned by the inbox. If it is 7, set a review date and deadline using your own dates.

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

These commands work without chat. Review the saved files, coverage, and intended recipients. Keep private notes and terminal output separate. For your next session, remember `pm today` and `pm help`. See [everyday commands](EVERYDAY.md), [role guides](roles/README.md), and [optional inference](../INSTALL.md#local-model).
