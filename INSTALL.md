# Installing pm-tools

Use Python 3.9+ and Git. Install from GitHub without a separate checkout. For a pre-merge trial, follow the [adoption checklist](docs/ADOPTION.md).

## Windows

From PowerShell:

```powershell
irm https://raw.githubusercontent.com/dstainton/pm-tools/main/install.ps1 | iex
```

That installs pipx if it is missing, installs pm-tools from GitHub, and runs
`pm init` when `~/.pm-tools/config.yaml` does not exist. It does not download a model.
If pipx already has pm-tools, the script reinstalls it with
`pipx install --force`. It runs the `pm.exe` pipx just installed,
uninstalls `pm-helper`, and removes an older `pm.exe` left in Python's
Scripts folder. `pm help all` should list `doctor` and `today`. If `pm`
still lists `standup`, open a new PowerShell. `pm-tools -h` is the same
program. From a clone, `.\install.ps1 -FromPath` installs that checkout
instead of GitHub.

## macOS or Linux

```bash
pipx install git+https://github.com/dstainton/pm-tools.git
pm init
```

If pipx is unavailable, use a dedicated virtual environment. Run the activation line again in each new terminal.

```bash
python3 -m venv ~/.pm-tools-venv
source ~/.pm-tools-venv/bin/activate
python -m pip install git+https://github.com/dstainton/pm-tools.git
pm init
```

## Fill in the config

For project-only assessment use [guided setup](README.md#set-it-up) with a new file or an unchanged starter template. Run `pm setup --guided`, `pm doctor`, then `pm assess`. The manual path below is optional.

`pm init` copies a template to `~/.pm-tools/config.yaml` and stops. Open that file
and replace the placeholders:

- `jira.base_url`, `jira.email`, `jira.api_token`, `jira.project`
- the sample `products:` and `workstreams:` entries

A token can be `${ENV:SOME_VAR}` instead of a literal. SharePoint and Teams
stay off until you turn them on. Confluence has no on switch: the sample
workstreams set `confluence_space`, so remove those keys if you do not use
Confluence. `pm setup --section confluence` records
the shared space (its name or key) and your team page, then shows the product
and workstream folders it found under the team page. A space set on a
workstream, with no page, still reads that whole space. `pm update` does not
insert those keys, because the template only shows them in a comment.

```text
pm doctor
pm today
```

`pm doctor` checks the login, the project, the field IDs, and the workstream
components. It does not rewrite the file, except that
`pm doctor --discover-fields --yes` fills blank field IDs. `pm today` is the
first real use.

If `~/.pm-tools/config.yaml` already exists, `pm init` leaves it alone. Later
releases are installed with `pm update`, which upgrades the program and then
migrates the config with that new program. It adds every setting the new
template has and your file lacks, without replacing the file, and lists
defaults that changed. One run is enough. `pm setup --review` then steps
through those changes one at a time.

## Protect your working data

Keep `~/.pm-tools` or your configured local state, cache and private output on an approved encrypted device. Check folder permissions, synchronization, backups, terminal capture and retention. Local files include source content, identifiers, access details and personal information. Keep them out of shared report destinations and approved input folders. `state.shared_path` can share the inbox and meeting comparisons. Leave it blank for personal use. Keep one inbox writer.

After updating, verify scope, `pm inbox`, `pm today --refresh` and `pm knowledge status`. Run a fresh report with `--refresh` before relying on old operational caches. Older cache keys may miss, even in cached mode. Check connectivity first. A change to access or membership settings, including added defaults, can withhold earlier evidence. Check the settings and run `pm knowledge sync` for fresh verification. Keep the database and comparison files in place.

If a code upgrade succeeded but settings could not be updated, check the config path, write access and a private backup before `pm update --config-only`. Keep the daily number counter with its list when restoring. Review new numbers after recovery. Recheck scheduler registration after changing environment or installation paths.

Files and [scheduled refresh](docs/AUTOMATION.md#knowledge-refresh) are opt-in. The installation includes lightweight XML and PDF readers. Folder collection and `--facts` preparation need no model.

## Local model

Generated drafting and assessment use a model, including narrative in `pm report`,
`pm brief --debrief`, `pm refine`, `pm review`, `pm ready --deep`, `pm inbox`
filing suggestions, `pm release-notes`, and `pm warm`. Confluence page
summaries in `pm report` and `pm brief` use it too. The default
is Ollama at `http://127.0.0.1:11434/v1/chat/completions` with `qwen3:4b`
(about 2.5 GB, so a low-end laptop can run it). Install Ollama, then
`ollama pull qwen3:4b`. `pm setup --section model` checks the usual local
servers (Ollama, Lemonade, LM Studio, llama.cpp, and the others in
`local_models.endpoints`), lists the models each one is serving, and can
install Ollama or Lemonade Server after you type `yes`. Set `model.api_key`
when that server expects a bearer token.

On Windows, `setup-windows-qwen-small.ps1` and `setup-windows-qwen-large.ps1`
set up a llama.cpp server under `~/.pm-tools` instead. They need Python but
do not install pm-tools. They publish the alias `qwen-local` on port 8080,
so set `model.endpoint` to `http://127.0.0.1:8080/v1/chat/completions` and
`model.name` to `qwen-local`. Each script also takes `-SkipModelDownload`,
`-ContextSize`, `-Threads`, `-GpuLayers`, and `-Port`.

```powershell
.\setup-windows-qwen-small.ps1
.\setup-windows-qwen-small.ps1 -StartServer
```

The larger model the prompts are written for:

```powershell
.\setup-windows-qwen-large.ps1
.\setup-windows-qwen-large.ps1 -StartServer
```

## Development

From a clone, when you are changing pm-tools itself:

```bash
pip install -e .
```

An editable install does not get `pm update`'s code upgrade. Pull the
repository yourself. `pm update` will still migrate `~/.pm-tools/config.yaml`.
