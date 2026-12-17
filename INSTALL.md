# Install or update pm-tools

**Already using pm-tools?** Go to [Update an existing installation](#update-an-existing-installation). For a pre-merge trial, follow the [adoption checklist](docs/ADOPTION.md).

## What you need

- Python 3.9 or newer, Git on your command path, and permission to install from GitHub and the Python package index. Use a maintained Python version with virtual environments and pip available. Ask your IT team for approved packages on a managed device.
- An authorized Jira Cloud project link, your Atlassian email, and an [API token](https://id.atlassian.com/manage-profile/security/api-tokens). Keep the token private.
- Approved, encrypted local storage. Check access, retention, and backup policies before copying organizational information. Local files can contain sensitive content in plain text.

Use a terminal outside any pm-tools checkout. Choose one installation method. No model, GPU, Confluence account, or scheduler is required.

## Windows

Open PowerShell. Check that `python --version` and `git --version` print versions. If Python opens the Store, install Python with its command path enabled or use your organization's Python distribution. Reopen PowerShell.

```powershell
python -m pip install --user pipx
python -m pipx ensurepath
```

Open a new PowerShell window, then run the [common installation commands](#install-and-check).

The existing [Windows helper](install.ps1) is an alternative for approved environments. Review it before use. It can install pipx, replace an existing installation, remove an older pm-helper command, and initialize missing settings. It installs no model.

## macOS or Linux

Check `python3 --version` and `git --version`. On macOS, install the Command Line Tools if Git prompts you. With Homebrew, run `brew install pipx`. On Linux, install your distribution's pipx package, for example `sudo apt install pipx` on supported Ubuntu versions. If available, run `pipx ensurepath`, then reopen the terminal.

## Install and check

Run these commands once on any of the platforms above.

```text
pipx install git+https://github.com/dstainton/pm-tools.git
pm help all
pm init
```

Look for `doctor` and `today` in the command list. Initialization creates `~/.pm-tools/config.yaml` under your home folder and keeps an existing file. Leave the template untouched for guided setup.

**Command missing?** Run `pipx list`, then `pipx ensurepath` and open a new terminal. Use `Get-Command pm` in PowerShell or `command -v pm` on macOS or Linux to check which program runs. Try `pm-tools help all` if an older program owns `pm`. If Git or a package download fails, check your approved network and repository access. Keep certificate verification enabled.

**Without pipx**, on macOS or Linux run `python3 -m venv ~/.pm-tools-venv` and `source ~/.pm-tools-venv/bin/activate`. On Windows use `python -m venv "$HOME\.pm-tools-venv"` and `& "$HOME\.pm-tools-venv\Scripts\Activate.ps1"` if scripts are permitted. Then run `python -m pip install git+https://github.com/dstainton/pm-tools.git`, `pm help all`, and `pm init`. Repeat activation in each new terminal.

## Fill in the config

```text
pm setup --guided
pm doctor
pm assess
```

Paste the Jira project link. Verify the site before entering credentials. Use an environment variable for the token where possible. Review the hidden-token preview before saving. Setup checks project access. If denied, confirm the site, account, token, and project permissions. Doctor checks the connection. Assessment shows a project summary and the location of its detailed report. Review any coverage limits.

Return to `pm setup --guided` to add one item at a time.

1. Add a product, then a workstream. Select its product and Jira component. Check membership with `pm workstreams check`, then run `pm today`. If components are missing, continue with `pm assess`.
2. Optionally add a Confluence page or register using a link on the same site. For decisions, risks, or architecture decisions, choose the parent of the entry pages. Confirm the scope and account. Run `pm doctor` again.
3. Follow the [first session](docs/START.md). For existing custom settings, see [additional setup options](README.md#existing-setup-options).

## Optional knowledge collection

Confirm permission to retain and index each source. For local, network, or synchronized folders, first read the [folder safeguards](docs/FILES.md), then run `pm knowledge add-folder`. This is separate from direct SharePoint access for operational reporting.

```text
pm knowledge sync
pm knowledge status
pm knowledge ask "What changed for APP-17?" --lexical
```

Replace APP-17 with an issue you can check. Use `pm knowledge sync --continue` for unfinished page budgets. Check for complete coverage, warnings, and skipped files. Investigate missing permissions or connectivity before retrying. Verification expires 24 hours after a scan starts. Review [scheduled refresh](docs/AUTOMATION.md#knowledge-refresh) only after the manual run works and unattended collection is authorized. No schedule is created by installation.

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

Use a private, unauthenticated numeric loopback endpoint ending in `/v1/embeddings`. The server must return indexed float arrays. FLM uses single strings because earlier batch trials timed out. Other models receive lists of up to 16 inputs. Use a distinct model ID for changed weights. Check the reported retrieval mode. Incomplete ranking falls back to lexical search. See [evidence and limits](README.md#search-approved-evidence).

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

After independent acceptance, pause timers and writers first. Back up the private database, profile, inbox, decisions and comparison state together. Keep the approved settings path. The corrective update adds live verification markers and recovery fields on first database use. Where possible, older hashed checks regain private locators from the approved index. A marker without an indexed locator may require source verification after access returns. Protect the database and its backups. Never alternate application versions on one active database. It preserves existing scan deadlines, model and embedding choices and job definitions. Earlier whole-list reminder dates cannot safely be assigned to individual problems. Review reminders in Doctor. Confirm a known issue, page and file against their originals with [the refresh guide](docs/REFRESH.md) before renewing automation. Restore matching code and state together to roll back.

Use the accepted release when available. Before installing, use Doctor to check which file is active. For a custom file use the same `--config FILE` on each command, before the command name. Fix any stale `PM_CONFIG` override first. Follow the [maintenance walkthrough](docs/MAINTENANCE.md) to resume review, renew any approved schedule and check coverage. The first M6 verification must recheck Jira and Confluence and may need to recheck file roots. A previous completion time alone does not make older evidence eligible.

Close running commands, pause scheduled work, and make a protected backup of the locations below. In your usual terminal or activated environment, run the preview, check the installation source and settings path, then update.

```text
pm update --dry-run
pm update
pm setup --review
pm doctor
```

Before this M6 upgrade, close other pm-tools processes and back up the private state folder together with its settings. Allow free disk space for the previous database, the SQLite journal and the new index. The first knowledge command builds an index of related records from existing local metadata in one transaction. It can take longer on large installations. If interrupted, reopen the command after checking free space. Previously disputed records require a fresh individual read and verification. To roll back, restore a matching protected backup and verify access before using evidence. Never open the upgraded database with an earlier program.

The normal Git installation updates the program, then fills missing settings. Review keeps existing values on Enter. Keep a working model, endpoint, credentials, and tuning. A changed template default is only a suggestion. Saved `local_models` lists can retain old recommendations. Check them against [current model guidance](#choose-a-chat-model) before loading a model. Check `pm inbox`, `pm today --refresh` once a workstream exists, and `pm knowledge status`. Check comparison dates. A changed model cache key may require fresh calls. Changed source settings may require a new sync.

## Protect your working data

Back up the [actual settings, state, and output paths](README.md#where-your-files-are), including separate shared directories, credential references, notes, meeting and report checkpoints, filtered catch-up histories, the daily list and its `.numbers` counter, private selections, and the knowledge database. Keep the counter and list together. Keep state outside approved document roots. Review sharing and backups before restoring. Avoid concurrent writers.

If software updated but settings did not, verify the path and write permissions, then run `pm update --config-only`. For lost data, stop writers and restore the matching backup before retrying. Recheck credentials, scope, permissions, the daily list, and schedule paths. Follow [inbox recovery](docs/EVERYDAY.md#inbox-recovery) before retrying a Jira write.

## Development

From a checkout in an isolated environment, run `python -m pip install -e .`. Update the checkout with Git. Editable installations use `pm update --config-only` for settings.
