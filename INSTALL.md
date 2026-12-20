# Install or update pm-tools

After installing the unpublished candidate, open `pm` in a fresh terminal outside the checkout. `pm task` lets you choose a first connection or resume work. `pm role` is optional after connection. The two launchers use the same installation. No setup or saved role is required for offline help.

A recipient only needs the reviewed file. For example, the Juniper team can read a routing decision update without installing anything. See [what you can do](README.md#what-you-can-do).

## What you need

This is an unpublished candidate, version `0.19.0rc1`. The 0.18.0 release has different instructions. Obtain the reviewed wheel, `pm_install.py`, and on Windows `install.ps1`, plus a trusted SHA-256 from your reviewer. Check the scripts against the reviewed source. Keep the previous wheel for recovery. No Git or checkout is needed for use.

Use approved Python 3.9 or newer with pip and virtual environments, permission to install dependencies from your configured package index, and an encrypted private folder. Keep TLS checks and organizational policies in place. Check backup, access and retention rules before storing Jira data. No credentials, schedule or model are needed to install.

### Check the installation environment

Use a trusted Python interpreter and pip-backed pipx. The installer checks pipx capabilities before preview and installation. With a backend selector it requests pip for this operation only, even when uv is on PATH. It also recognizes pip-only pipx 1.0 through 1.8. An explicit non-pip `PIPX_DEFAULT_BACKEND`, an existing non-pip environment or an unrecognized version without a selector stops the operation. This applies to installation, repeat checks, upgrade and rollback. The installer leaves global preferences alone.

If refused, keep the existing installation intact. Ask the environment owner for a separate approved pip-backed environment and check both launcher locations before switching. A backend that omits the wheel digest cannot establish provenance. For a previous partial installation, inspect `python -m pipx list`, the installed version and the recorded source before taking recovery action. If pipx reports an untrusted interpreter, use an approved interpreter in a protected directory. Do not relax directory permissions or bypass pipx checks. A preview cannot guarantee package index availability or that later replacement will succeed.

## Windows

Open PowerShell in the reviewed bundle folder. Enter the hash supplied separately when prompted. The installer checks Python and the checksum, installs pipx for your account when missing, checks for conflicting commands and adds the pipx application folder to the user PATH if needed.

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

In the bundle folder, use an approved Python 3 with virtual environments. These commands keep pipx itself isolated. Use an unused folder on the first install.

```sh
python3 -m venv "$HOME/.pm-pipx"
export PATH="$HOME/.pm-pipx/bin:$PATH"
python -m pip install pipx
printf 'Trusted wheel SHA-256? '
read -r hash
python pm_install.py ./pm_tools-0.19.0rc1-py3-none-any.whl --sha256 "$hash"
python -m pipx ensurepath
```

## Install and check

From a new terminal outside the bundle or checkout, check `pm --version`, `pm-tools --version` and `pm help`. Expect 0.19.0rc1. Running the same installer again checks both launchers. Open `pm`.

If a different program answers, inspect `Get-Command pm,pm-tools -All` and `python -m pipx list` on Windows. On Unix use `type -a pm pm-tools` and `"$HOME/.pm-pipx/bin/python" -m pipx list`. Verify both full paths in the pipx application directory. Run the verified full path directly, or put that directory first for this terminal only. For example, in PowerShell use `$env:Path = "$(python -m pipx environment --value PIPX_BIN_DIR);$env:Path"`. On Unix use `export PATH="$("$HOME/.pm-pipx/bin/python" -m pipx environment --value PIPX_BIN_DIR):$PATH"`. Recheck both names. Never delete the other program. Ask its owner about aliases or persistent conflicts.

## Fill in the config

Follow [Set it up](README.md#set-it-up) and [first session and recovery](docs/START.md). `pm init` is optional and copies example settings. `pm setup` recognizes an untouched template. Before replacing a customized profile, [back it up](#protect-your-working-data).

## Optional knowledge collection

[Investigate a decision](docs/INVESTIGATE.md) with approved projects, Confluence links, or folders. Review [scheduled refresh](docs/AUTOMATION.md#knowledge-refresh) only after a manual check works and unattended collection is approved.

## Local model

**Optional.** New settings leave chat off and search lexical. If an approved local model already works, keep it. For a new setup, start the server you want to use, then run `pm setup --section model`.

1. Check the hardware and server list. Unknown means pm-tools could not verify it. Choose a chat server by number or press Enter to keep your settings. Choose **I** for installation help. Only supported installer commands run after you type `yes`. Other platforms show the provider instructions. Start the server and repeat setup if necessary.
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

1. Stop jobs and other sessions. Check `pm schedule`, both launchers and pipx ownership. [Protect your working data](#protect-your-working-data). Use the same account and pipx environment throughout. Preserve the prior wheel and matching settings backup.
2. For **0.18.0** use the reviewed external installer. Its old updater targets Git. On Windows append `-Replace -Preview` to the installation command, check the versions, then run it with `-Replace` alone after closing pm. On Unix use the existing pipx Python and append `--replace --dry-run` to the wheel command, then `--replace` alone. Use the same procedure to restore the previous reviewed wheel.
3. For a subsequent wheel on Unix, make the owning pipx executable available on PATH in this terminal. Use `pm update --wheel "$wheel" --sha256 "$hash" --code-only --dry-run` with the supplied path and digest, then remove `--dry-run` to replace software. Without `--code-only` the new command also runs the settings step. Windows uses the external installer to avoid overwriting a running executable. A wheel update never selects a remote branch. `pm update --dry-run` alone reports the installed version and need for a supplied artifact.
4. Check both launchers. With an existing profile review `pm update --config-only --dry-run`, then run `pm update --config-only` if appropriate. Review optional defaults with `pm setup --review`. Select a custom profile with `pm --config FILE update --config-only`. Verify the inbox, comparisons and permissions before resuming jobs.

If interrupted, check pipx ownership and both commands before continuing. For missing launchers or mixed ownership, stop and have the environment owner inspect pipx metadata. For a confirmed damaged installation, uninstall just that package and install the prior wheel. For older dedicated environments or unowned Git installs, keep the original environment intact, deactivate it and arrange a separate verified install. Editable checkouts use [developer instructions](#development).

**Reverify Jira and Confluence scans from 0.16.0.** An old completion date alone cannot establish current coverage. Check file roots for changed settings. Doctor can retry temporary failures together. A confirmed denial requires a fresh individual check. A marker without a matching local record may require source verification after access returns. Earlier whole-list reminder dates cannot safely transfer to individual problems. Review reminders and legacy job status in [guided maintenance](docs/MAINTENANCE.md). Check a known issue, page, and file against their originals with the [refresh guide](docs/REFRESH.md) before renewing any approved automation.

Review keeps existing values on Enter. Keep a working model, endpoint, credentials, and tuning. A changed template default is only a suggestion. Saved `local_models` lists can retain old recommendations. Check them against [current model guidance](#choose-a-chat-model) before loading a model. Check `pm inbox`, `pm today --refresh` once a workstream exists, and `pm knowledge status`. Check comparison dates. A changed model cache key may require fresh calls. Changed source settings may require a new sync.

### Verify retained work

Select your original settings and return to the original working folder. Preview settings privately with `pm --config FILE update --config-only --dry-run`. The preview lists affected setting names without a raw YAML diff. Use `pm --config FILE setup --review` for a separate interactive review. Keep schedules paused until you verify the intended account and scope.

After upgrade or rollback, check an existing note and its follow-up with `pm inbox list N`. Use `pm knowledge resume NAME` to recheck a private question and its scope. Keep the daily list and its `.numbers` file together. This candidate refuses a preview from an older list without identity and evidence checks. Reconcile any earlier attempt with Jira and the audit before generating a new list. Review a new number with `pm do N --dry-run` in the same profile and folder. After rollback, avoid acting on retained numbers with older software. Verify comparisons under the same selection and report audience. Check `pm knowledge status` and `pm schedule` before resuming jobs. A displayed schedule alone cannot prove registration.

## Protect your working data

Back up the [actual settings, state, and output paths](docs/REFERENCE.md#where-your-files-are), including separate shared directories, credential references, notes, meeting and report checkpoints, filtered catch-up histories, the daily list and its `.numbers` counter, private selections, and the knowledge database. Keep the counter and list together. Keep state outside approved document roots. Review sharing and backups before restoring. Avoid concurrent writers.

If software updated but settings did not, verify the path and write permissions, then run `pm update --config-only`. For lost data, stop writers and restore the matching backup before retrying. Recheck credentials, scope, permissions, the daily list, and schedule paths. Follow [inbox recovery](docs/EVERYDAY.md#inbox-recovery) before retrying a Jira write.

## Uninstall

Run `pm schedule` for each profile and check Task Scheduler, crontab and any external shortcuts. Record jobs that would lose their executable. With approval remove each affected job, for example `pm schedule remove today`, and remove any separately installed cron entry. Verify the external scheduler before proceeding.

After confirming ownership, use `python -m pipx uninstall pm-tools` on Windows or `"$HOME/.pm-pipx/bin/python" -m pipx uninstall pm-tools` on Unix. This removes the package and its pipx launchers. It keeps working data, credential references, shared folders, custom shortcuts and independent jobs. Reinstall the reviewed wheel to reuse those files. Obtain separate authorization for shortcut removal, credential revocation or data cleanup. Leave shared PATH entries and other pipx tools intact.

## Development

From a checkout in an isolated environment, run `python -m pip install -e .`. Update the checkout with Git. See [candidate build and checks](docs/CONTRIBUTING.md#candidate-build). Editable installations use `pm update --config-only` for settings.
