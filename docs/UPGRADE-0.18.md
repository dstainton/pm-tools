# Historical upgrade to pm-tools 0.18.0 on Windows

These instructions apply only to that release. Use [the candidate guide](../INSTALL.md) for the one-time installer route from 0.18.0.

Upgrade directly from **0.16.0 or 0.17.0**. Use your usual account in a private PowerShell window outside any checkout. Follow workplace software, credential, and backup rules. Stop if a command fails.

## 1. Check the installation

```powershell
Get-Command pm -All
pipx list
pm update --dry-run
```

Continue if the active command belongs to the listed **pm-tools** installation, the preview says **Installed with pipx**, and the source is `dstainton/pm-tools`. Otherwise see [other installations](#other-installations). Keep the same approved `PM_CONFIG` or `--config` selection throughout.

## 2. Back up your work

Close other sessions and wait for a quiet period between scheduled runs. Check your [actual storage locations](REFERENCE.md#where-your-files-are). This example copies the default profile only. Use it only if the destination is private, approved, encrypted, unsynchronized, and outside collected folders.

```powershell
$backup = Join-Path $HOME ("pm-backup-" + (Get-Date -Format yyyyMMdd-HHmmss))
Copy-Item -LiteralPath "$HOME\.pm-tools" -Destination $backup -Recurse -Force -ErrorAction Stop
Get-ChildItem -LiteralPath $backup -Force
```

Check the backup. Include separate settings, state, notes, daily list and counter, saved investigations, knowledge database, comparisons, caches, and reports under their own approved backup policies. Keep shared data in approved shared storage. Keep credentials in their approved location.

## 3. Install the exact release and review settings

```powershell
pipx install --force "git+https://github.com/dstainton/pm-tools.git@v0.18.0"
if ($LASTEXITCODE -ne 0) { throw "Installation failed. Check pipx before continuing." }
pipx list
Get-Command pm
pm update --config-only --dry-run
```

Confirm **pm-tools 0.18.0** and the expected path. Check the preview. Apply missing settings, then press Enter to keep each existing choice during review. Type **q** to pause.

```powershell
pm update --config-only
pm setup --review
```

Keep your Lemonade endpoint, `Qwen3.5-4B-FLM`, sampling preferences, and disabled embeddings. Leave existing workstreams, folders, and schedules in place. No new model, provider, or schedule is required.

## 4. Check access and coverage

Connect to your approved network and start the existing Lemonade server. Confirm the model and sampling settings there. Doctor can send a small test prompt. Check Jira membership, Confluence pages and registers, and each approved folder in the coverage results.

```powershell
pm doctor --refresh
pm knowledge status
```

- **From 0.17.0** there is no new database migration. Reverify only where coverage, access, or scope requires it.
- **From 0.16.0** allow extra space and time for the first database open. Reverify old Jira and Confluence scans before relying on them. Check legacy job status and individual reminders in guided Doctor.

Run only the checks needed for approved sources, one at a time. Replace `Plans` with your configured folder name. Skip the folder command if it does not apply.

```powershell
pm knowledge sync --source jira
pm knowledge sync --source confluence
pm knowledge sync --folder "Plans"
```

If a scan pauses, check status and follow the [recovery steps](#recovery-and-rollback). Treat incomplete or withheld evidence as a gap.

## 5. Resume work

```powershell
pm knowledge status
pm today
```

Choose **y** for tasks and check a saved investigation and your follow-ups. Use `pm setup --guided` to add capabilities and `pm doctor --guided` to fix problems. Existing users can skip first-time setup.

## Recovery and rollback

- **Sign-in or access.** In `pm doctor --guided`, choose **s** for [sign-in recovery](START.md#restore-sign-in). Restore a missing variable through your approved secret manager. Check VPN or service problems before replacing a token. Ask the administrator about denied permissions.
- **Interrupted sync.** Respect service waits. For an eligible checkpoint, repeat the applicable sync command with `--continue`, for example `pm knowledge sync --source jira --continue`. For a changed scope, confirm authorization before starting a new inventory. [Guided Doctor](MAINTENANCE.md) can recheck outstanding live reads. Use **Explain skipped documents** for synchronized folders. Keep uncertain files excluded.
- **Failed update.** Check available space and permissions. If 0.18.0 is installed, repeat the configuration preview. A stopped database upgrade can retry on the next open. For rollback, stop writers and restore the previous approved installation and its matching complete backup together. Never run older software on upgraded state. [Storage and recovery](../INSTALL.md#protect-your-working-data)

## Other installations

For a dedicated activated virtual environment, verify the active path and `python -m pip show pm-tools`. After backup, run `python -m pip install --upgrade "git+https://github.com/dstainton/pm-tools.git@v0.18.0"`. Verify the version again and resume at the configuration preview. For editable checkouts or centrally managed installations, follow the [installation guide](../INSTALL.md#update-an-existing-installation) or your administrator’s process. Keep installation methods separate.
