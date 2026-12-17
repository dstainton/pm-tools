# Install or update pm-tools

**Already using pm-tools?** Go to [Update an existing installation](#update-an-existing-installation).

## What you need

- Python 3.9 or newer, Git on your command path, and permission to install from GitHub and the Python package index. Use a maintained Python version with virtual environments and pip available. Ask your IT team for approved packages on a managed device.
- An authorized Jira Cloud project link, your Atlassian email, and an [API token](https://id.atlassian.com/manage-profile/security/api-tokens). Keep the token private.
- Approved, encrypted local storage. Check access, retention, and backup policies before copying organizational information. Local files can contain sensitive content in plain text.

Use a terminal outside any pm-tools checkout. Choose one installation method. No model, GPU, Confluence account, or scheduler is required.

## Windows

Follow the [Windows first install](README.md#windows) in PowerShell. Check `python --version` and `git --version` first. If Python opens the Store, ask for your organization's Python distribution with its command path enabled. Use a maintained Python 3 release. Run each step from a private folder outside the checkout.

The [installer](install.ps1) uses an existing pipx or installs it for your account. It adds the application directory to your command path if necessary and verifies help. It stops on conflicts or failed installation. It leaves existing programs, settings, models, and schedules alone. Use `.\install.ps1 -FromPath` from a reviewed checkout to test that checkout. Leave that folder before setup.

If scripts are restricted and individual Python installations are approved, use this manual alternative. Stop on errors.

```powershell
python -m pip install --user pipx
python -m pipx install git+https://github.com/dstainton/pm-tools.git
python -m pipx ensurepath
```

If needed, reopen PowerShell once. Use `python -m pipx list` if `pipx` itself is unavailable.

## macOS or Linux

Follow [macOS](README.md#macos) or [Linux](README.md#linux) for the first install. If pipx is available, skip the package manager step. Check `python3 --version` and `git --version`. Use approved Command Line Tools on macOS and your distribution's Python, virtual environment, and pipx packages on Linux. If your system manages Python, keep that protection in place.

## Install and check

Run `pm help` outside any checkout. Look for `pm today`, `pm setup --guided`, and `pm doctor --guided`. A normal first install needs no separate `pm init`. The optional `pm init` copies a sample template. Leave it unchanged for guided setup.

**Missing or unexpected command?** Run `pipx list`. Compare its application directory with `Get-Command pm -All` in PowerShell or `command -v pm` in a Mac or Linux terminal. Run `pipx ensurepath` and reopen the terminal if needed. If another command owns the name, verify the full path to the pipx application before using it. Check with the owner of the old installation before changing it. For download failures, confirm approved access to GitHub and package sources. Keep certificate checks enabled.

**Without pipx**, use a new dedicated environment. On macOS or Linux run `python3 -m venv ~/.pm-tools-venv` and `source ~/.pm-tools-venv/bin/activate`. On Windows use `python -m venv "$HOME\.pm-tools-venv"` and `& "$HOME\.pm-tools-venv\Scripts\Activate.ps1"` if permitted. Then run `python -m pip install git+https://github.com/dstainton/pm-tools.git` and `pm help`. Repeat activation in each new terminal.

## Fill in the config

Follow [Set it up](README.md#set-it-up). `pm setup --guided` can create your personal settings directly, check access, run an assessment, and open Today. After a denial check the site, project key, email, token permissions, and network. Return with the same command. See [first session and recovery](docs/START.md) or [advanced settings and token references](docs/REFERENCE.md#existing-setup-options).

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

**For 0.18.0, use the [Windows upgrade and recovery steps](docs/UPGRADE-0.18.md)** to select the exact version. The general update command below follows the latest Git revision.

Before installing, check the active settings path in Doctor. For a custom file, use the same `--config FILE` before each command name. Fix any stale `PM_CONFIG` override first. Close running commands, avoid scheduled runs, and [back up all working data](#protect-your-working-data). Check the installation source in the preview.

```text
pm update --dry-run
pm update
pm setup --review
pm doctor
```

**From 0.17.0**, check `pm knowledge status`. This release introduces no new database migration. Reverify sources where coverage, permissions, or scope require it.

**From 0.16.0**, the first knowledge command builds an index of related records and upgrades live verification markers. Allow space for the previous database, the SQLite journal, and the new index. If interrupted, check available space and retry. Never alternate program versions on one active database. Restore matching code and state together to roll back.

**Reverify Jira and Confluence scans from 0.16.0.** An old completion date alone cannot establish current coverage. Check file roots for changed settings. Doctor can retry temporary failures together. A confirmed denial requires a fresh individual check. A marker without a matching local record may require source verification after access returns. Earlier whole-list reminder dates cannot safely transfer to individual problems. Review reminders and legacy job status in [guided maintenance](docs/MAINTENANCE.md). Check a known issue, page, and file against their originals with the [refresh guide](docs/REFRESH.md) before renewing any approved automation.

The normal Git installation updates the program, then fills missing settings. Review keeps existing values on Enter. Keep a working model, endpoint, credentials, and tuning. A changed template default is only a suggestion. Saved `local_models` lists can retain old recommendations. Check them against [current model guidance](#choose-a-chat-model) before loading a model. Check `pm inbox`, `pm today --refresh` once a workstream exists, and `pm knowledge status`. Check comparison dates. A changed model cache key may require fresh calls. Changed source settings may require a new sync.

## Protect your working data

Back up the [actual settings, state, and output paths](docs/REFERENCE.md#where-your-files-are), including separate shared directories, credential references, notes, meeting and report checkpoints, filtered catch-up histories, the daily list and its `.numbers` counter, private selections, and the knowledge database. Keep the counter and list together. Keep state outside approved document roots. Review sharing and backups before restoring. Avoid concurrent writers.

If software updated but settings did not, verify the path and write permissions, then run `pm update --config-only`. For lost data, stop writers and restore the matching backup before retrying. Recheck credentials, scope, permissions, the daily list, and schedule paths. Follow [inbox recovery](docs/EVERYDAY.md#inbox-recovery) before retrying a Jira write.

## Development

From a checkout in an isolated environment, run `python -m pip install -e .`. Update the checkout with Git. Editable installations use `pm update --config-only` for settings.
