# Install or update pm-tools

**For the published 0.18.0 release**, follow [Windows](#windows) or [macOS or Linux](#macos-or-linux). Start with `pm help`. For the new menu, use the [unpublished candidate on `main`](#development-version-on-main). For an existing installation, [check the upgrade route](#update-an-existing-installation) first. Report recipients can use the reviewed file alone.

## What you need

Get `pm_install.py` and, on Windows, `install.ps1` together from your administrator or the exact reviewed revision of [pm-tools](https://github.com/dstainton/pm-tools). On GitHub open the approved commit, open each file and use **Download raw file**. Save them in one trusted directory. Scripts from 0.18.0 or earlier candidate reviews do not contain these changes. Only run approved code.

Use Python 3.9 or newer with pip and virtual environments, access to GitHub and the approved package index, and a private account. A terminal is the window where you type commands. Press [Enter] after each line. On Windows, open the installer folder in File Explorer and choose **Open in Terminal** with PowerShell. On macOS or Linux, open Terminal in that folder. Use the commands for your platform. If prerequisites, user installation or scripts are blocked, ask IT for those tools, pipx and permission to add its commands to your PATH. Keep TLS and execution policies in place. No Git, Jira login or model is needed. Before connecting work, check encryption, access, backup and retention.

For managed offline source delivery, obtain a reviewed wheel and independent trusted SHA-256. Keep the previous package for rollback. Dependencies still need an approved index or local cache.

### Check the installation environment

Use a trusted Python interpreter and pip-backed pipx. The installer checks pipx capabilities before preview and installation. With a backend selector it requests pip for this operation only, even when uv is on PATH. It also recognizes pip-only pipx 1.0 through 1.8. An explicit non-pip `PIPX_DEFAULT_BACKEND`, an existing non-pip environment or an unrecognized version without a selector stops the operation. This applies to installation, repeat checks, upgrade and rollback. The installer leaves global preferences alone.

If refused, keep the existing installation intact. Ask the environment owner for a separate approved pip-backed environment and check both launcher locations before switching. A backend that omits the wheel digest cannot establish provenance. For a previous partial installation, inspect `python -m pipx list`, the installed version and the recorded source before taking recovery action. If pipx reports an untrusted interpreter, use an approved interpreter in a protected directory. Do not relax directory permissions or bypass pipx checks. A preview cannot guarantee package index availability or that later replacement will succeed.

## Try the task menu

The guided work changes are under review on `feat/guided-work-and-continuity`. The published release is 0.18.0. Both the [development version on main](#development-version-on-main) and this review can display 0.19.0rc1. Check the actual commit before comparing them.

Use an isolated test account, synthetic services, disposable storage and separate environments for each build. In a review checkout, check `git rev-parse HEAD`. Use the [isolated Windows review](#isolated-windows-review) for a verified candidate wheel. On Unix, in a fresh disposable home with its own credential backend, use `python3 -m venv trial` and `trial/bin/python -m pip install .`. From outside the checkout, use the full path to each trial launcher with `--version` and `help tasks`. Leave the daily installation, settings and scheduled jobs alone.

To return to the baseline, stop the trial and keep its entire private home intact. Select the separate baseline environment built from [db4a6bac](https://github.com/dstainton/pm-tools/commit/db4a6bac430fffb1839cc51d607e11992b50af1d) and its own settings. Test compatibility only on an isolated copy. Earlier writers can replace newer list fields. Preserve both action lists, their `.numbers` databases, personal choices, attempts, comparison files, drafts and audit log together. Never restore an older counter over new work. List files with `pm saved drafts` in the trial profile before using a number. Recheck the filename and revision after switching builds. Reconcile possible sends at the destination before taking any action. See [saved work](docs/JOURNEYS.md#return-to-saved-work).

## Published release

These commands select the latest stable release, currently 0.18.0. Use the [reviewed installer files](#what-you-need) in their folder. Replacing the candidate with this release is a downgrade. [Back up first](#protect-your-working-data). The replacement commands leave settings alone. The older program may be unable to read newer data or sign-in references.

**Windows PowerShell**

- Preview a first install with `.\install.ps1 -Release -Preview`.
- Install for the first time with `.\install.ps1 -Release`.
- Preview a replacement with `.\install.ps1 -Release -Replace -CodeOnly -Preview`.
- Replace the installed software with `.\install.ps1 -Release -Replace -CodeOnly`.

**macOS or Linux**

- Preview a first install with `python3 pm_install.py --release --dry-run`.
- Install for the first time with `python3 pm_install.py --release`.
- Preview a replacement with `python3 pm_install.py --release --replace --code-only --dry-run`.
- Replace the installed software with `python3 pm_install.py --release --replace --code-only`.

## Development version on main

Open a terminal in the folder with the [reviewed installer files](#what-you-need). [Back up your files](#protect-your-working-data) before replacement. Choose one line for your platform. A preview requires pipx and checks the target without installing it.

The unpublished 0.19.0rc1 candidate on `main` includes the task menu. Different builds can share that version number. Check the displayed commit against the one you trust each time. Cancel if they differ.

**Windows PowerShell**

- Preview a first install with `.\install.ps1 -Main -Preview`.
- Install for the first time with `.\install.ps1 -Main`.
- Preview a replacement with `.\install.ps1 -Main -Replace -Preview`.
- Replace the installed software with `.\install.ps1 -Main -Replace`.

**macOS or Linux**

- Preview a first install with `python3 pm_install.py --main --dry-run`.
- Install for the first time with `python3 pm_install.py --main`.
- Preview a replacement with `python3 pm_install.py --main --replace --dry-run`.
- Replace the installed software with `python3 pm_install.py --main --replace`.

[Check both commands](#install-and-check) after installation. In your home folder, type `pm` and press [Enter]. Look for **What would you like to accomplish?**. Choose **Capture a thought** to try it offline.

## Windows

Open PowerShell in the installer folder. Run `.\install.ps1`. Review the release and confirm. Open a new terminal afterwards. For a temporary launcher path run `.\install.ps1 -Release -SessionOnly` in the current PowerShell window. Both commands become available in that session without editing your persistent PATH. The package remains installed.

**Managed package option.** Open PowerShell in the reviewed bundle folder. Enter the hash supplied separately when prompted. The installer checks Python and the checksum, installs pipx for your account when missing, checks for conflicting commands and adds the pipx application folder to the user PATH if needed.

```powershell
$hash = Read-Host 'Trusted wheel SHA-256'
.\install.ps1 -Wheel .\pm_tools-0.19.0rc1-py3-none-any.whl -Sha256 $hash
```

If scripts are blocked, give IT the bundle and checksum. Request an approved script, Python with pip and pipx, package index access and user PATH support. Leave execution policy unchanged. [Check the result](#install-and-check).

### Isolated Windows review

For a trial, extract the reviewed bundle. From PowerShell in that folder run the following command. Paste the trusted digest at the prompt. This requires approved script execution and Python on PATH.

```powershell
powershell.exe -NoProfile -NoExit -File .\try-pm.ps1 -Sha256 (Read-Host 'Trusted wheel SHA-256')
```

The child process uses temporary settings, pipx, cache and launcher folders and a session-only PATH. It opens `pm` for you. Check for the temporary folder message and successful installation before trying more commands. Stay in that folder, use synthetic information only and close the child shell when finished. The printed trial directory remains for inspection. Remove only that directory after review and with permission.

## macOS or Linux

Run `python3 pm_install.py` in the installer folder. Approve prerequisites if needed, review the target and confirm. If your system manages Python centrally, ask IT to provide pipx.

**Managed package option.** In the bundle folder, use an approved Python 3 with virtual environments. These commands keep pipx itself isolated. Use an unused folder on the first install.

```sh
python3 -m venv "$HOME/.pm-pipx"
export PATH="$HOME/.pm-pipx/bin:$PATH"
python -m pip install pipx
printf 'Trusted wheel SHA-256? '
read -r hash
python pm_install.py ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash"
python -m pipx ensurepath
```

### Replace a managed package

[Back up first](#protect-your-working-data). Open the terminal in the reviewed bundle folder. A wheel is the installable package. Use the exact filename of the approved wheel, including for rollback. Check that the earlier version can use your files before going back. These examples use the candidate package. Enter the independent SHA-256 checksum at each prompt. The checksum identifies the approved file. Preview first. The second command approves replacement.

**Windows PowerShell**

```powershell
.\install.ps1 -Wheel .\pm_tools-0.19.0rc1-py3-none-any.whl -Sha256 (Read-Host 'Trusted wheel SHA-256') -Replace -Preview
.\install.ps1 -Wheel .\pm_tools-0.19.0rc1-py3-none-any.whl -Sha256 (Read-Host 'Trusted wheel SHA-256') -Replace
```

**macOS or Linux with the managed pipx environment**

```sh
printf 'Trusted wheel SHA-256? '
read -r hash
"$HOME/.pm-pipx/bin/python" pm_install.py ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash" --replace --dry-run
printf 'Trusted wheel SHA-256? '
read -r hash
"$HOME/.pm-pipx/bin/python" pm_install.py ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash" --replace
```

## Install and check

In a new terminal outside the installer folder, run `pm help` and `pm-tools help`. For the candidate check `pm --version` and `pm-tools --version` for 0.19.0rc1. The older release lacks that flag. Running the same installer again checks both launchers. For the candidate on `main`, open `pm`.

If a different program answers, inspect `Get-Command pm,pm-tools -All` and `python -m pipx list` on Windows. On Unix use `type -a pm pm-tools` and `"$HOME/.pm-pipx/bin/python" -m pipx list`. Verify both full paths in the pipx application directory. Run the verified full path directly, or put that directory first for this terminal only. For example, in PowerShell use `$env:Path = "$(python -m pipx environment --value PIPX_BIN_DIR);$env:Path"`. On Unix use `export PATH="$("$HOME/.pm-pipx/bin/python" -m pipx environment --value PIPX_BIN_DIR):$PATH"`. Recheck both names. Never delete the other program. Ask its owner about aliases or persistent conflicts.

## Fill in the config

Follow [Set it up](README.md#set-it-up) and [first session and recovery](docs/START.md). `pm init` is optional and copies example settings. `pm setup` recognizes an untouched template. Before replacing a customized profile, [back it up](#protect-your-working-data).

To start or resume, open a private terminal such as PowerShell in your home folder. Type `pm setup --guided` and press **Enter**. Have a Jira issue open in your browser. You need your sign-in email and an approved API token for the first connection. Never include a token in a command. If you already saved your connection, check the project and saved groups shown before choosing what to add next.

## Optional knowledge collection

[Investigate a decision](docs/INVESTIGATE.md) with approved projects, Confluence links, or folders. Review [scheduled refresh](docs/AUTOMATION.md#knowledge-refresh) only after a manual check works and unattended collection is approved.

## Local model

**Optional.** New settings leave chat off and search lexical. If an approved local model already works, keep it. For a new setup, start the server you want to use, then run `pm setup --section model`.

1. Check the hardware and server list. Unknown means pm-tools could not verify it. If a sign-in is inaccessible, unlock the credential store or restore the approved variable. Discovery checks the selected local addresses for model lists without running a model. Choose a chat server by number or press Enter to keep your settings. Choose **I** for installation help. Only supported installer commands run after you type `yes`. Other platforms show the provider instructions. Start the server and repeat setup if necessary.
2. Choose an installed model or a listed download. Check disk space, memory, and licensing before approving a download. A completed download remains even if you cancel saving. Choose only local models with remote routing and tools disabled. A loopback address alone cannot guarantee local processing.
3. If required, enter the name of an environment variable holding the server key. Review the endpoint, model, key change, and sampling choice. Type `yes` to save. Run `pm doctor` with a configured workstream to test chat. A first load can exceed its 30-second request timeout. Load the model in the server, then retry.
4. Run setup again and choose **E** only for [embedding search](#embedding-search). **OFF** clears the chat selection and key and disables automatic evidence embeddings after confirmation. It leaves downloaded files and saved vectors on disk.

### Choose a server

| Computer | Start here | Alternative or limit |
|---|---|---|
| Windows 11 with Ryzen AI or Radeon | [Lemonade MSI](https://github.com/lemonade-sdk/lemonade/releases/latest). Check supported graphics drivers and the NPU in Lemonade. | [Ollama for Windows](https://ollama.com/download/windows) or CPU. Radeon alone does not establish NPU support. |
| Windows with NVIDIA | Ollama with a supported driver | Lemonade with a supported backend |
| Apple Silicon macOS | [Lemonade macOS package](https://github.com/lemonade-sdk/lemonade/releases/latest) | [Ollama for Mac](https://ollama.com/download/mac). Graphics and apps share memory. |
| Intel macOS 14 or later | [Ollama on x86](https://github.com/ollama/ollama/blob/v0.40.22/docs/macos.mdx), CPU only | Use a small model or stay factual. |
| Linux with AMD | [Lemonade Linux packages](https://github.com/lemonade-sdk/lemonade/blob/v2026.50.10/docs/guide/install/linux.md). On supported Ubuntu with Snap, use `sudo snap install lemonade-server`. | Check driver and recipe support. Ollama is also available. |
| Linux with NVIDIA | [Ollama for Linux](https://github.com/ollama/ollama/blob/v0.40.22/docs/linux.mdx) with supported drivers | Lemonade where supported |
| CPU only or limited memory | Keep chat off or try a small quantized model on a supported server. | Prefer factual work when memory is tight. |

On a supported Windows or Linux x64 computer without device information, setup suggests Lemonade first. Check the platform table if hardware was missed. For Ollama, open the app or use `ollama serve` if it is stopped. The Linux installer uses the provider's download script. Review it and confirm permission before running it.

### Choose a chat model

Treat these as starting points. Keep disk space for temporary files and room in memory for the OS, other programs, the runtime, and the prompt and reply. Dedicated GPU memory, shared memory, and system RAM cannot simply be added together.

- **Larger machines.** Prefer [Qwen4-35B-A3B](https://github.com/QwenLM/Qwen4) when compatible. Lemonade's [catalogue](https://github.com/lemonade-sdk/lemonade/blob/v2026.50.10/src/cpp/resources/server_models.json) lists `Qwen4-35B-A3B-GGUF` (UD-Q4_K_XL, about 37.1 GB). For both Lemonade and Ollama, setup looks for at least 60 GiB installed and, when known, 44 GiB available. Check free memory yourself if it is unknown. The roughly 3B active parameters per token exclude most of the 35B model and do not describe the additional n-gram table. Begin with a modest context such as 8,192 tokens where supported. Leave room for up to 2,048 output tokens and reduce input or review batch size if clipped.
- **Ollama on larger machines.** Setup offers `qwen4:35b-a3b` (about 37 GB) and recognizes installed `qwen4:latest` and `qwen4:35b-a3b-q4_K_M`. Check the [current Ollama tags and download sizes](https://ollama.com/library/qwen4/tags) before approving. The BF16 builds are about 114 GB and need substantially more memory. Setup leaves them out of recommendations. A local alias can point to different weights. Check the actual build in the server.
- **Supported AMD XDNA2 NPU.** Check the exact ID returned by Lemonade. [FastFlowLM's Qwen model cards](https://github.com/ROCm/FastFlowLM/blob/v1.0.16/docs/docs/models/qwen.md) describe `qwen4:35b-a3b` (about 45 GB including a 21.8 GB n-gram table, 22.2 GB pinned, 64 GB system recommended). [LowMem in FLM 1.0.16](https://github.com/ROCm/FastFlowLM/releases/tag/v1.0.16) is `qwen4-lowmem:35b-a3b`. It uses IQ3_XXS experts on the CPU, pins 4 GB for the NPU, and downloads about 38.4 GB. Setup requires 16 GiB available and a matching local catalogue entry for the LowMem download. The 128k FLM context limit is not a memory budget. These are native FLM tags. Use the server's listed name in pm-tools.
- **Ordinary laptops.** Keep a working `Qwen3.5-4B-FLM` on compatible Ryzen AI hardware. Lemonade also lists `Qwen3.5-4B-GGUF` (about 3.58 GB) and `Qwen3.5-2B-GGUF` (about 2 GB). On Ollama try `ollama pull qwen3.5:2b` if approved, or choose an installed local model. [Ollama added Qwen4](https://github.com/ollama/ollama/releases/tag/v0.40.21). Verify the installed tag and runtime support locally.

### Embedding search

Chat drafts text. An embedding model ranks passages by similarity. Approval for one does not cover the other. Setup can select `embed-gemma-300m-FLM` on compatible AMD systems, `Qwen3-Embedding-0.6B-GGUF` on Lemonade, or `embeddinggemma` on Ollama. Verify availability in the installed server. Setup asks separately before enabling `knowledge.allow_embeddings`. Confirm authorization to send questions and scoped passages and store vectors locally. Otherwise keep lexical search.

Use a private, unauthenticated numeric loopback endpoint ending in `/v1/embeddings`. The server must return indexed float arrays. FLM uses single strings because earlier batch trials timed out. Other models receive lists of up to 16 inputs. Use a distinct model ID for changed weights. Check the reported retrieval mode. Incomplete ranking falls back to lexical search. See [evidence and limits](docs/REFERENCE.md#search-approved-evidence).

### Advanced server settings

[Lemonade](https://github.com/lemonade-sdk/lemonade/blob/v2026.50.10/docs/api/openai.md) uses `http://127.0.0.1:13305/v1`. The older `/api/v1` chat base remains discoverable. [Ollama](https://github.com/ollama/ollama/blob/v0.40.22/docs/api/openai-compatibility.mdx) uses `http://127.0.0.1:11434/v1`. For [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) or another approved local server, add its base to `local_models.endpoints`. The usual llama.cpp base is `http://127.0.0.1:8080/v1`. Check `/models` under that base. Store the full `/chat/completions` URL in `model.endpoint`. Use `model.api_key` for chat authentication. The two Windows Qwen scripts are historical llama.cpp examples.

Interactive setup selects server sampling for new Qwen4 and Qwen3.5 choices. This omits numeric sampling overrides, including JSON temperature. Existing tuning remains stored. Set `model.server_sampling` to false to apply configured values. Verify non-thinking behaviour, context size, and structured replies in your runtime.

Loopback chat and local model checks in `pm doctor` ignore environment proxies and automatic `.netrc` credentials. Configure the server key explicitly if needed. Existing server URLs stay in place.

For Qwen4 and Qwen3.5, the default ports select these request fields.

| Server | Field | Thinking off | Thinking on |
|---|---|---|---|
| Lemonade | `enable_thinking` | `false` | `true` |
| Ollama [Qwen4](https://github.com/ollama/ollama/blob/v0.40.22/model/renderers/qwen4.go) | `reasoning_effort` | `"off"` | `"high"` |
| Ollama [Boolean Qwen3.5](https://github.com/ollama/ollama/blob/v0.40.22/docs/api/openai-compatibility.mdx) | `reasoning_effort` | `"none"` | `"high"` |
| Native FastFlowLM Qwen4 | `reasoning_effort` | `"none"` | `"high"` |
| llama.cpp | `chat_template_kwargs.enable_thinking` | `false` | `true` |

`pm doctor` reports the requested `model.enable_thinking` setting. A reply cannot confirm the effective setting. Check server logs or settings, especially on custom ports. No platform or model recommendation establishes workplace performance or qualification.

## Update an existing installation

Stop other sessions and jobs. Check `pm schedule`, [protect your working data](#protect-your-working-data) and use the installation owner's account. A downgrade may leave newer settings or saved work unreadable.

**From 0.18.0 or a wheel-only candidate**, use the new installer once. The old updater cannot choose targets. Follow the replacement and preview steps for the [published release](#published-release) or the [candidate on `main`](#development-version-on-main).

For a custom profile, first put the reviewed installer files in one folder and open a terminal there. These examples use an existing file named team.yaml in your home folder and the development version on main. Use your own settings file. Check the displayed commit before approving.

- In PowerShell preview with `.\install.ps1 -Main -Replace -Config "$HOME\team.yaml" -Preview`. To proceed run `.\install.ps1 -Main -Replace -Config "$HOME\team.yaml"`.
- On macOS or Linux preview with `python3 pm_install.py --main --replace --config "$HOME/team.yaml" --dry-run`. To proceed run `python3 pm_install.py --main --replace --config "$HOME/team.yaml"`.

**With this implementation installed**, run `pm update`. Select the latest release, main or a named branch. Enter `?` for up to 100 names. Check the exact commit before approving. Development branches run code from that commit, including build instructions. Trust the author and package index before continuing. Choosing 0.18.0 from 0.19.0rc1 is a downgrade. Check whether the older program understands your settings, sign-in references and saved work first. The installer verifies the GitHub archive identity, builds a package, checks its identity and installed digest, then runs both launchers. This uses GitHub over TLS, without an independent publisher signature. On Windows keep the terminal open until verification finishes.

Before you approve a GitHub update, check the branch or release and the full commit shown on screen. Press **Enter** to cancel or **Y** to install. A preview checks the target without building it. Use one command at a time.

| Target | Preview | Install after checking |
|---|---|---|
| Published release, keep settings unchanged | `pm update --release --code-only --dry-run` | `pm update --release --code-only` |
| Main with settings migration | `pm update --main --dry-run` | `pm update --main` |
| Main without settings migration | `pm update --main --code-only --dry-run` | `pm update --main --code-only` |
| Main with the existing team.yaml in this folder | `pm --config team.yaml update --main --dry-run` | `pm --config team.yaml update --main` |
| Settings only for team.yaml | `pm --config team.yaml update --config-only --dry-run` | `pm --config team.yaml update --config-only` |

A replacement uses the new software for settings migration. Use your own profile filename. An explicit path takes priority over `PM_CONFIG`, then home. Empty or unavailable selections stop the migration route before replacement. When the chosen commit is already installed, software and settings stay unchanged even with automatic approval.

After installation, check the verification result and the settings file path. The summary explains what changed, what stayed in place and what to do next. A group of related settings counts as one addition. An update can fill in missing defaults even if the version number stays the same. Your inbox notes stay in place.

If you want to see package checksums and each setting or group added, include `--details` when you start the update, for example `pm update --main --details`. This option describes that run only. Use [settings review](docs/REFERENCE.md#reviewing-an-update) to go through outstanding choices later.

You can keep using Jira reports without a local search index. Updating pm-tools does not start a collection. If you are still setting up your project, resume with `pm setup --guided`. Follow any **Local checks** instructions for existing problems.

**Managed installations** need the owner's approval.

If your installation procedure asks for a branch name, these commands select the same candidate as [the main instructions](#development-version-on-main). Check the commit before confirming.

| Action | PowerShell | macOS or Linux |
|---|---|---|
| Preview a first install | `.\install.ps1 -Branch main -Preview` | `python3 pm_install.py --branch main --dry-run` |
| Install | `.\install.ps1 -Branch main` | `python3 pm_install.py --branch main` |
| Preview a replacement | `.\install.ps1 -Branch main -Replace -Preview` | `python3 pm_install.py --branch main --replace --dry-run` |
| Replace | `.\install.ps1 -Branch main -Replace` | `python3 pm_install.py --branch main --replace` |

- For approved automation, preinstall prerequisites. For example, `.\install.ps1 -Main -Replace -Yes` in PowerShell or `python3 pm_install.py --main --replace --yes` on macOS or Linux trusts the resolved commit, even if older, and approves migration. In an interactive installation you can cancel before approval to keep your current software.
- For an independently verified wheel in the current folder, enter the trusted checksum when asked. The installation command itself grants approval. In PowerShell preview with `pm update --wheel .\pm_tools-0.19.0rc1-py3-none-any.whl --sha256 (Read-Host 'Trusted wheel SHA-256') --dry-run`. Install with `pm update --wheel .\pm_tools-0.19.0rc1-py3-none-any.whl --sha256 (Read-Host 'Trusted wheel SHA-256')`.
- On macOS or Linux, use the following two command groups separately. Stop after the first group to review the preview.

```sh
printf 'Trusted wheel SHA-256? '
read -r hash
pm update --wheel ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash" --dry-run
```

```sh
printf 'Trusted wheel SHA-256? '
read -r hash
pm update --wheel ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash"
```

- For rollback follow [replace a managed package](#replace-a-managed-package) with your previous wheel and its trusted digest. GitHub builds remain in the owning pipx home under `pm-builds`. Keep backups until data compatibility is confirmed. A failed settings migration does not undo software replacement.

If interrupted, check pipx ownership and both commands before continuing. For missing launchers or mixed ownership, stop and have the environment owner inspect pipx metadata. For a confirmed damaged installation, uninstall just that package and install the prior wheel. For older dedicated environments or unowned Git installs, keep the original environment intact, deactivate it and arrange a separate verified install. Editable checkouts use [developer instructions](#development).

**Reverify Jira and Confluence scans from 0.16.0.** An old completion date alone cannot establish current coverage. Check file roots for changed settings. Doctor can retry temporary failures together. A confirmed denial requires a fresh individual check. A marker without a matching local record may require source verification after access returns. Earlier whole-list reminder dates cannot safely transfer to individual problems. Review reminders and legacy job status in [guided maintenance](docs/MAINTENANCE.md). Check a known issue, page, and file against their originals with the [refresh guide](docs/REFRESH.md) before renewing any approved automation.

Press [Enter] during review to keep an existing value. Keep a working model, endpoint, credentials, and tuning. A changed template default is only a suggestion. Saved `local_models` lists can retain old recommendations. Check them against [current model guidance](#choose-a-chat-model) before loading a model. Check `pm inbox`, `pm today --refresh` once a workstream exists, and `pm knowledge status`. Check comparison dates. In [Today and Changes](docs/EVERYDAY.md#read-today-and-changes), try `--plain` if links do not open. You should see the addresses. A review-only suggestion needs no test write. A changed model cache key may require fresh calls. Changed source settings may require a new sync.

### Verify retained work

Select your original settings and return to the original working folder. Preview settings privately with `pm --config FILE update --config-only --dry-run`. The preview lists affected setting names without a raw YAML diff. Use `pm --config FILE setup --review` for a separate interactive review. Keep schedules paused until you verify the intended account and scope.

After upgrade or rollback, check an existing note and its follow-up. For example, type `pm inbox list 1` to check note 1. Use your own number. Use `pm knowledge resume NAME` to recheck a private question and its scope. Keep the daily list and its `.numbers` file together. This candidate refuses a preview from an older list without identity and evidence checks. Reconcile any earlier attempt with Jira and the audit before generating a new list. To preview action 1, type `pm do 1 --dry-run` in the same profile and folder. After rollback, avoid acting on retained numbers with older software. Verify comparisons under the same selection and report audience. Check `pm knowledge status` and `pm schedule` before resuming jobs. A displayed schedule alone cannot prove registration.

## Protect your working data

Back up the [actual settings, state, and output paths](docs/REFERENCE.md#where-your-files-are), including separate shared directories, credential references, notes, meeting and report checkpoints, filtered catch-up histories, the daily list and its `.numbers` counter, private selections, and the knowledge database. Keep the counter and list together. Keep state outside approved document roots. Review sharing and backups before restoring. Avoid concurrent writers.

If software updated but settings did not, verify the path and write permissions. Replace FILE with the original profile path, including when it came from `PM_CONFIG`. Run `pm --config FILE update --config-only --dry-run`, then `pm --config FILE update --config-only`. Omitting the path could change another profile. For lost data, stop writers and restore the matching backup before retrying. Recheck credentials, scope, permissions, the daily list, and schedule paths. Follow [inbox recovery](docs/EVERYDAY.md#inbox-recovery) before retrying a Jira write.

## Uninstall

Run `pm schedule` for each profile and check Task Scheduler, crontab and any external shortcuts. Record jobs that would lose their executable. With approval remove each affected job, for example `pm schedule remove today`, and remove any separately installed cron entry. Verify the external scheduler before proceeding.

After confirming ownership, use `python -m pipx uninstall pm-tools` on Windows or `pipx uninstall pm-tools` on Unix (use the owning pipx environment). This removes the package and its pipx launchers. It keeps working data, credential references, shared folders, custom shortcuts and independent jobs. Reinstall the approved version to reuse those files. Cached builds remain in the pipx home. Obtain separate authorization for shortcut removal, credential revocation or data cleanup. Leave shared PATH entries and other pipx tools intact.

## Development

From a checkout in an isolated environment, run `python -m pip install -e .`. Update the checkout with Git. See [candidate build and checks](docs/CONTRIBUTING.md#candidate-build). Editable installations use `pm --config FILE update --config-only` for settings.
