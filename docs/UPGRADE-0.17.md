# Upgrade to pm-tools 0.17.0 on Windows

For the current release, use the [0.18.0 upgrade guide](UPGRADE-0.18.md). This historical guide covers the 0.17.0 release. Its tag predates the [M7 setup menu](M7-REVIEW.md).

Use a private PowerShell window outside any checkout. This path assumes an existing **pipx** installation from `dstainton/pm-tools` and the standard local profile. Follow your organization's software, storage, and backup rules. Use your usual account. No administrator session, new AI model, or scheduled task is required.

## 1. Check your installation

```powershell
Get-Command pm -All
pipx list
pm update --dry-run
```

Find **pm-tools 0.16.0** and the active `pm` in the pipx application directory. Look for **Installed with pipx** and the expected GitHub repository. The preview follows the latest branch. The install below selects the specific release. If the path or source differs, use [other installations](#other-installations) first.

## 2. Protect your work

Close pm-tools sessions and let active jobs finish. Use a quiet window with no scheduled runs. Confirm your current settings and [actual storage locations](REFERENCE.md#where-your-files-are). The following copies only the default profile. Use it only if the destination is approved, private, encrypted, outside collected folders, and unsynchronized.

```powershell
$backup = Join-Path $HOME ("pm-backup-" + (Get-Date -Format yyyyMMdd-HHmmss))
Copy-Item -LiteralPath "$HOME\.pm-tools" -Destination $backup -Recurse -Force -ErrorAction Stop
Get-ChildItem -Force $backup
```

Check the copy before proceeding. Include any separate settings, private or shared state, inbox, daily list and number counter, evidence database, comparisons, cache, and output in your approved backup. Keep credential references intact. Do not move shared data to personal storage. If you normally use `PM_CONFIG` or `--config`, keep that same approved file selected throughout.

## 3. Install and review

```powershell
pipx install --force "git+https://github.com/dstainton/pm-tools.git@v0.17.0"
if ($LASTEXITCODE -ne 0) { throw "Install stopped. Check pipx before continuing." }
pipx list
Get-Command pm
pm update --config-only --dry-run
```

Confirm **pm-tools 0.17.0** and the expected command path. Check the preview before applying missing settings. Keep your existing Lemonade endpoint, `Qwen3.5-4B-FLM`, tuning, and embedding choice. Press Enter to retain a value during review. Use `q` to pause.

```powershell
pm update --config-only
pm setup --review
```

## 4. Verify connections and resume

Start your existing approved Lemonade server and connect to the required network. Doctor checks configured services and can send a small test prompt. Confirm the current model in Lemonade, the Jira project and workstream membership, and the Confluence pages and registers. Check the reported model response where available. A reply cannot verify server settings or data handling.

```powershell
pm doctor --refresh
pm knowledge status
```

**Earlier Jira and Confluence scans need fresh verification.** Once bindings and local storage are approved, run each applicable check below. Let a pass finish before continuing. If a pass stops at its page limit, run the same command again to resume. Check status before relying on results. A file root with changed settings may also require verification.

```powershell
pm knowledge sync --source jira
pm knowledge sync --source confluence
pm knowledge status
pm today
```

Choose **y** to open tasks. Check your saved questions, follow-ups, and reminders. Use **Fix a problem or verify coverage** for incomplete checks. No schedule renewal is needed for this upgrade.

## If something stops

- **Missing access or changed bindings.** Run `pm doctor --guided`. Restore sign-in or the approved page links. Respect service waits. Choose a collective recheck for interrupted live reads. Older whole-list deferrals may need separate reminder dates.
- **Synchronized files.** Choose **Explain skipped documents** in guided Doctor. Alternatively run `pm knowledge diagnose --folder "Plans"` with your configured folder name. Follow [folder safeguards](FILES.md). Leave uncertain provider entries excluded. For an approved root, `pm knowledge sync --folder "Plans"` verifies that root.
- **Update or migration interruption.** Keep the backup. Confirm space and permissions and close competing sessions. If 0.17.0 installed, repeat the configuration preview before applying it. The database can retry an interrupted first open. Never run older code against upgraded state. For rollback, restore matching code and the complete protected backup together. [Recovery details](../INSTALL.md#protect-your-working-data).

## Other installations

For a dedicated activated virtual environment, check `python -m pip show pm-tools` and the active command path. After backup, use `python -m pip install --upgrade "git+https://github.com/dstainton/pm-tools.git@v0.17.0"` and verify the version again. Resume at the configuration preview. For editable checkouts or managed installations, follow the [installation guide](../INSTALL.md#update-an-existing-installation) or your administrator's process. Keep existing installation methods separate.
