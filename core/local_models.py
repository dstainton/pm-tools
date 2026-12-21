"""Local OpenAI-compatible servers: where they listen, and what fits.

The lists here are the defaults. `config.yaml` ships the same lists under
`local_models:`. `pm update --config-only` inserts that block only when it is missing, so
an edit you made is kept. Delete the block and run `pm update --config-only` to take the
catalog that shipped with the new program. When the block is absent at
runtime, these defaults are used.
"""

import os
import platform
import re
import shutil
import subprocess

import requests


# New installations stay factual until the user selects an approved model.
SHIPPED_ENDPOINT = ""
SHIPPED_NAME = ""
LEMONADE = "http://127.0.0.1:13305/v1"
OLLAMA = "http://127.0.0.1:11434/v1"

# `endpoint` is the OpenAI-compatible base (it ends in /v1). Chat is
# `{endpoint}/chat/completions`. An entry may set `api_key` (or
# `${ENV:NAME}`) when that server expects a bearer token.
DEFAULT_ENDPOINTS = [
    {"name": "Lemonade", "endpoint": LEMONADE},
    {"name": "Ollama", "endpoint": OLLAMA},
    {"name": "llama.cpp", "endpoint": "http://127.0.0.1:8080/v1"},
    {"name": "LM Studio", "endpoint": "http://127.0.0.1:1234/v1"},
    {"name": "vLLM", "endpoint": "http://127.0.0.1:8000/v1"},
    {"name": "Jan", "endpoint": "http://127.0.0.1:1337/v1"},
    {"name": "Lemonade (legacy)", "endpoint": "http://127.0.0.1:13305/api/v1"},
    {"name": "GPT4All", "endpoint": "http://127.0.0.1:4891/v1"},
]

# Restrict recommendations to known builds. A prefix also matches BF16.
QWEN4_OLLAMA = "qwen4:35b-a3b"
QWEN4_GGUF = "Qwen4-35B-A3B-GGUF"
QWEN4_BUILDS = (QWEN4_GGUF, QWEN4_OLLAMA, "qwen4:35b-a3b-q4_K_M", "qwen4:latest")
QWEN4_IDS = frozenset(mid.lower() for mid in QWEN4_BUILDS)
QWEN4_MIN_RAM = 60
QWEN4_MIN_FREE = 44

# First row whose `min_gib` is <= installed RAM wins. `models` are hints:
# a served id matches when the hint appears in it, ignoring case and
# the separators - : _ / .
DEFAULT_RECOMMENDATIONS = [
    dict(min_gib=QWEN4_MIN_RAM, models=[*QWEN4_BUILDS, "Qwen3.5-4B", "Qwen3.5-2B"],
         note="Check free memory and disk before Qwen4. Allow for context and other apps."),
    dict(min_gib=14, models=["Qwen3.5-4B", "Qwen3.5-2B"],
         note="Start with a quantized 4B or 2B model. Check available memory."),
    dict(min_gib=7, models=["Qwen3.5-2B"], note="Try a small 2B model or stay factual."),
    dict(min_gib=0, models=[], note="Stay factual on a low-memory computer."),
]

_ENV_RE = re.compile(r"^\$\{ENV:([A-Za-z0-9_]+)\}$")

OLLAMA_INSTALL = "curl -fsSL https://ollama.com/install.sh | sh"
LEMONADE_SNAP = "sudo snap install lemonade-server"
LEMONADE_PPA = (
    "sudo add-apt-repository ppa:lemonade-team/stable\n"
    "  sudo apt install lemonade-server"
)


def settings(cfg):
    """Endpoint list and RAM catalog from config, or the defaults here."""
    block = cfg.get("local_models") if isinstance(cfg, dict) else None
    if not isinstance(block, dict):
        block = {}
    endpoints = block.get("endpoints")
    recommendations = block.get("recommendations")
    if not isinstance(endpoints, list) or not endpoints:
        endpoints = DEFAULT_ENDPOINTS
    if not isinstance(recommendations, list) or not recommendations:
        recommendations = DEFAULT_RECOMMENDATIONS
    return {
        "endpoints": list(endpoints),
        "recommendations": list(recommendations),
    }


def expand_secret(value):
    """Resolve `${ENV:NAME}` for a probe. An unset variable becomes blank."""
    text = str(value or "").strip()
    if text.startswith("${STORE:"):
        # Only the profile loader can resolve a destination-bound reference.
        return ""
    match = _ENV_RE.match(text)
    if not match:
        return text
    return os.environ.get(match.group(1), "")


def chat_url(endpoint):
    """Chat-completions URL for a base or a URL that is already one."""
    url = str(endpoint or "").rstrip("/")
    if url.endswith("/chat/completions"):
        return url
    if url.endswith("/completions"):
        url = url[: -len("/completions")]
    return url + "/chat/completions"


def memory_gib():
    """Installed RAM in GiB, or None when this platform does not say."""
    if platform.system() == "Windows":
        return windows_memory()[0]
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / (1024 * 1024)
    except (OSError, IndexError, ValueError):
        pass
    if shutil.which("sysctl"):
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "hw.memsize"],
                text=True, timeout=2, stderr=subprocess.DEVNULL)
            return int(out.strip()) / (1024 ** 3)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return None


def windows_memory():
    try:
        import ctypes
        # MEMORYSTATUSEX starts with two DWORDs, then seven DWORDLONGs.
        buf = (ctypes.c_uint64 * 8)()
        buf[0] = ctypes.sizeof(buf)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)):
            return buf[1] / 2**30, buf[2] / 2**30
    except (AttributeError, OSError):
        pass
    return None, None


def hardware(found):
    system, arch = platform.system(), platform.machine().lower()
    ram, free = memory_gib(), None
    if system == "Windows":
        free = windows_memory()[1]
    elif system == "Linux":
        try:
            with open("/proc/meminfo", encoding="utf-8") as fh:
                free = next((int(line.split()[1]) / 2**20 for line in fh
                             if line.startswith("MemAvailable:")), None)
        except (OSError, ValueError, IndexError):
            pass
    info = next((p["info"] for p in found if p.get("info")), {})
    devices = info.get("devices") if isinstance(info, dict) else {}
    if not isinstance(devices, dict):
        devices = {}
    npu = devices.get("amd_npu")
    if not isinstance(npu, dict):
        npu = {}
    family = npu.get("family") if npu.get("available") is True else None
    gpus = []
    for kind in ("amd_gpu", "nvidia_gpu", "apple_gpu", "intel_gpu"):
        for gpu in devices[kind] if isinstance(devices.get(kind), list) else []:
            if isinstance(gpu, dict) and gpu.get("available") is True:
                gpus.append(f"{gpu.get('name') or kind} ({gpu.get('vram_gb', '?')} GB VRAM)")
    if not gpus and system == "Linux":
        from pathlib import Path
        for card in Path("/sys/class/drm").glob("card[0-9]*/device"):
            try:
                vendor = card.joinpath("vendor").read_text().strip()
                if vendor == "0x1002":
                    memory = card / "mem_info_vram_total"
                    size = f"{int(memory.read_text()) / 2**30:.1f} GiB" if memory.is_file() else "unknown"
                    gpus.append(f"AMD GPU (VRAM {size})")
            except (OSError, ValueError):
                continue
    if not gpus and shutil.which("nvidia-smi"):
        try:
            output = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                text=True, timeout=2, stderr=subprocess.DEVNULL)
            gpus = ["NVIDIA " + row for row in output.splitlines() if row.strip()]
        except (OSError, subprocess.SubprocessError):
            pass
    if not gpus and system == "Windows" and shutil.which("powershell.exe"):
        try:
            output = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-CimInstance Win32_VideoController).Name"],
                text=True, timeout=3, stderr=subprocess.DEVNULL)
            # AdapterRAM is a 32-bit value and can misreport large cards.
            gpus = [name + " (VRAM unknown)" for name in output.splitlines() if name.strip()]
        except (OSError, subprocess.SubprocessError):
            pass
    preferred = "Ollama"
    if system == "Darwin" and arch in ("arm64", "aarch64") and not gpus:
        gpus.append("Apple Silicon (shared memory)")
    if (system == "Darwin" and arch in ("arm64", "aarch64")) or (
            system in ("Windows", "Linux") and arch in ("amd64", "x86_64")
            and (family or not any("nvidia" in g.lower() for g in gpus))):
        preferred = "Lemonade"
    return dict(system=system, arch=arch, ram=ram, free=free, gpus=gpus,
                npu=family, preferred=preferred)


def _compact(text):
    text = str(text).lower()
    text = re.sub(r"[:_/.]+", "-", text)
    text = re.sub(r"[^a-z0-9-]+", "-", text)
    return re.sub(r"-+", "-", text).strip("-")


def _fitting_row(catalog, gib):
    if gib is None:
        return None
    rows = []
    for row in catalog or []:
        if not isinstance(row, dict):
            continue
        try:
            minimum = float(row.get("min_gib") or 0)
        except (TypeError, ValueError):
            continue
        rows.append((minimum, row))
    rows.sort(key=lambda pair: pair[0], reverse=True)
    for minimum, row in rows:
        if gib >= minimum:
            return row
    return None


def _qwen4_memory(ram, free):
    return (ram or 0) >= QWEN4_MIN_RAM and (free is None or free >= QWEN4_MIN_FREE)


def recommend(ids, catalog, gib):
    """Return `(model_id or None, note)`.

    The catalogue row with the highest `min_gib` that still fits is matched against the
    served ids. Unknown RAM does not invent a size.
    """
    clean = []
    for item in ids or []:
        if not item:
            continue
        name = str(item)
        if "qwen4" in name.lower() and (name.lower() not in QWEN4_IDS or not _qwen4_memory(gib, None)):
            continue
        clean.append(name)
    row = _fitting_row(catalog, gib)
    if gib is None:
        note = "Could not read system memory, so there is no size recommendation."
    elif row is not None:
        note = str(row.get("note") or "")
    else:
        note = "No size recommendation matches this machine."
    if gib is None or row is None:
        return None, note
    hints = [_compact(hint) for hint in (row.get("models") or []) if hint]
    for hint in hints:
        for model_id in clean:
            if hint and hint in _compact(model_id) and not embedding(model_id):
                return model_id, note
    extra = " None of the served models match that size."
    return None, (note + extra) if note else extra.strip()


def suggest(models, catalog, hw):
    """Prefer compatible installed models. Keep older user hints separate."""
    ram, free = hw["ram"], hw["free"]
    eligible = []
    for name in models:
        if "qwen4" in name.lower():
            if name.lower() == "qwen4-lowmem-35b-a3b-flm":
                if hw["npu"] == "XDNA2" and free is not None and free >= 16:
                    return name, "LowMem uses CPU memory as well as the NPU."
                continue
            if not _qwen4_memory(ram, free):
                continue
        eligible.append(name)
    preferred, note = recommend(eligible, catalog, ram)
    if catalog != DEFAULT_RECOMMENDATIONS:
        # Old template notes made unconditional claims about what fits.
        current, note = recommend(eligible, DEFAULT_RECOMMENDATIONS, ram)
        if preferred:
            return preferred, "From your saved catalogue. Check available memory before loading."
        return current, note
    return preferred, note


def local_base(url):
    return bool(re.fullmatch(r"https?://(?:127\.0\.0\.1|\[::1\]|localhost)(?::\d{1,5})?/(?:api/)?v1", url))


class SignInUnavailable(ValueError):
    pass


def _access(provider):
    """Resolve only for this request. Discovery never stores the expanded key."""
    from core import config, sources, vault
    key = provider.get("api_key") or ""
    origin = provider.get("_origin")
    if origin:
        profile, location, endpoint, email = origin
        if sources.models_url(endpoint) != provider["endpoint"] + "/models":
            raise SignInUnavailable
    if vault.REFERENCE.fullmatch(key):
        if not origin or not profile:
            raise SignInUnavailable
        try:
            return vault.fetch(profile, location, dict(endpoint=endpoint, email=email), key)
        except vault.Unavailable:
            raise SignInUnavailable from None
    token = expand_secret(key)
    if key and (not token.strip() or key == config.REMOVED or "${STORE:" in key):
        raise SignInUnavailable
    return token


def _request(provider, path, payload=None, timeout=2):
    base = provider["endpoint"]
    if not local_base(base):
        raise ValueError("Only local servers can be discovered")
    url = (base[:-3] if path.startswith("/api/") else base) + path
    with requests.Session() as client:
        client.trust_env = False
        token = _access(provider)
        headers = {"Authorization": "Bearer " + token} if token else {}
        reply = client.request("GET" if payload is None else "POST", url, headers=headers,
                               json=payload, timeout=timeout, allow_redirects=False)
        if reply.status_code in (401, 403):
            raise SignInUnavailable
        if reply.status_code != 200:
            raise ValueError("Local server could not complete the request")
        data = reply.json()
        if token and token in str(data):
            raise SignInUnavailable
        return data


def embedding(name):
    return any(word in name.lower() for word in ("embed", "bge-", "e5-"))


def _available(row):
    return (isinstance(row, dict) and isinstance(row.get("id"), str)
            and row["id"].isprintable() and row["id"] and "$" not in row["id"]
            and not any(word in row["id"].lower() for word in (":cloud", "-cloud"))
            and not str(row.get("recipe", "")).startswith(("cloud", "collection"))
            and not row.get("remote_host") and not row.get("cloud_provider") and row.get("source") != "cloud")


def probe(endpoints, timeout=2):
    """Read local metadata only. Never load a model during discovery."""
    def one(item):
        try:
            data = _request(item, "/models", timeout=timeout)
            rows = data.get("data") if isinstance(data, dict) else data
            if not isinstance(rows, list):
                return None
            result = dict(item, models=[], embeddings=[], available=[])
            key = item.get("api_key")
            if key and not (_ENV_RE.fullmatch(key) or key.startswith("${STORE:")):
                # Legacy inline keys must never become catalogue values.
                result["api_key"] = "${REMOVED}"
            if item["endpoint"].endswith(":11434/v1"):
                # An installed Ollama tag can still point at a remote model.
                tags = _request(item, "/api/tags", timeout=timeout)
                if not isinstance(tags, dict) or not isinstance(tags.get("models"), list):
                    return None
                local = {m.get("name"): m for m in tags["models"] if isinstance(m, dict)
                         and not m.get("remote_model") and not m.get("remote_host")}
                # A local alias can point to different weights than the published tag.
                result["oversized"] = []
                for name, tag in local.items():
                    details = tag.get("details") or {}
                    quant = str(details.get("quantization_level", "")) if isinstance(details, dict) else ""
                    size = tag.get("size")
                    if str(name).lower() in QWEN4_IDS and (
                            quant.upper() in ("BF16", "F16", "FP16", "F32", "FP32")
                            or (isinstance(size, (int, float)) and size > QWEN4_MIN_FREE * 2**30)):
                        result["oversized"].append(name)
                rows = [r for r in rows if isinstance(r, dict) and r.get("id") in local]
            for row in rows:
                if isinstance(row, str):
                    row = {"id": row}
                if not _available(row) or row.get("downloaded") is False:
                    continue
                name = row["id"]
                labels = row.get("labels") or []
                if embedding(name) or "embeddings" in labels or "embedding" in labels:
                    result["embeddings"].append(name)
                elif not labels or "chat" in labels:
                    result["models"].append(name)
            if item["endpoint"] == LEMONADE:
                try:
                    catalogue = _request(item, "/models?show_all=true")
                    result["sizes"] = {}
                    for row in catalogue.get("data", []):
                        if _available(row) and row.get("downloaded") is False:
                            result["available"].append(row["id"])
                            if type(row.get("size")) in (float, int) and row["size"] > 0:
                                result["sizes"][row["id"]] = row["size"]
                    result["info"] = _request(item, "/system-info")
                except (requests.RequestException, ValueError, OSError, AttributeError, TypeError):
                    pass
            return result
        except SignInUnavailable:
            print("Cannot use a local AI sign-in. Unlock the credential store or check Manage sign-ins. "
                  "No model was run.")
            return None
        except (requests.RequestException, ValueError, OSError, TypeError):
            return None

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [result for result in pool.map(one, endpoints or []) if result]


def downloads(provider, hw, embeddings=False):
    """Only known local recipes. Use the exact spelling returned by Lemonade."""
    if provider["endpoint"] == OLLAMA:
        if embeddings:
            return [("embeddinggemma", 0.7)]
        choices = []
        if _qwen4_memory(hw["ram"], hw["free"]):
            choices.append((QWEN4_OLLAMA, 37))
        if (hw["ram"] or 0) >= 7:
            choices.append(("qwen3.5:2b", 2))
        return choices
    if provider["endpoint"] != LEMONADE:
        return []
    available = {m.lower(): m for m in provider.get("available", [])}
    ram, free = hw["ram"] or 0, hw["free"]
    npu = hw["npu"] == "XDNA2"
    choices = []
    if embeddings:
        if npu:
            choices.append(("embed-gemma-300m-FLM", 0.3))
        choices.append(("Qwen3-Embedding-0.6B-GGUF", 0.64))
    else:
        if _qwen4_memory(ram, free):
            choices.append((QWEN4_GGUF, 37.1))
        if npu and free is not None and free >= 16:
            choices.append(("qwen4-lowmem-35b-a3b-FLM", 38.4))
        if ram >= 14:
            if npu:
                choices.append(("Qwen3.5-4B-FLM", 4))
            choices.append(("Qwen3.5-4B-GGUF", 3.58))
        if ram >= 7:
            choices.append(("Qwen3.5-2B-GGUF", 2.01))
    sizes = provider.get("sizes", {})
    return [(name, max(size, sizes.get(name, 0))) for mid, size in choices
            if (name := available.get(mid.lower()))]


def pull(provider, name, hw, embeddings):
    if name not in dict(downloads(provider, hw, embeddings)):
        raise ValueError("No approved download choice")
    body = {"model": name, "stream": False}
    path = "/api/pull" if provider["endpoint"] == OLLAMA else "/pull"
    reply = _request(provider, path, body, timeout=(3, 3600))
    if not isinstance(reply, dict) or reply.get("error"):
        raise ValueError("Model download failed")


def installer(kind):
    """Official install for Ollama or Lemonade, or instructions when none.

    `command` is None when this platform has no single unattended command.
    The caller runs `command` only after the user types yes.
    """
    system = platform.system()
    if kind == "ollama":
        docs = "https://ollama.com/download"
        after = ("Start it with `ollama serve` if it is not already running, "
                 "then run `pm setup --section model`.")
        if system == "Linux":
            return _plan("Ollama", docs,
                         ["sh", "-c", OLLAMA_INSTALL], OLLAMA_INSTALL, after)
        return _plan("Ollama", docs, None,
                     "Download the installer from https://ollama.com/download",
                     after)
    if kind == "lemonade":
        docs = "https://lemonade-server.ai/docs/guide/install/"
        after = ("Lemonade listens at http://127.0.0.1:13305/v1. "
                 "Then run `pm setup --section model`.")
        if system == "Linux" and shutil.which("snap"):
            return _plan("Lemonade Server", docs,
                         ["sudo", "snap", "install", "lemonade-server"],
                         LEMONADE_SNAP, after)
        if system != "Linux":
            return _plan("Lemonade Server", docs, None,
                         "Use the official Windows 11 MSI or Apple Silicon macOS package.", after)
        display = LEMONADE_SNAP + "\n  or, on Ubuntu:\n  " + LEMONADE_PPA
        return _plan("Lemonade Server", docs, None, display, after)
    raise ValueError(f"unknown installer {kind}")


def _plan(name, docs, command, display, after):
    return {
        "name": name,
        "docs": docs,
        "command": command,
        "display": display,
        "after": after,
    }


def run_install(plan):
    """Run an official installer. Returns the exit code, or None if none."""
    command = plan.get("command") if isinstance(plan, dict) else None
    if not command:
        return None
    completed = subprocess.run(command, check=False)
    return completed.returncode


def yaml_quote(value):
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def catalog_lines():
    """Indented body of the `local_models:` block inserted by migration."""
    lines = [
        "  # Servers `pm setup` probes. `endpoint` is the OpenAI-compatible",
        "  # base, ending in /v1. Chat is that base plus /chat/completions.",
        "  # Add api_key on an entry when that server expects a bearer token.",
        "  # This catalog is updated in the GitHub template. `pm update --config-only`",
        "  # inserts the block only when it is missing. Delete `local_models:`",
        "  # and run `pm update --config-only` to take the catalog shipped with the new program.",
        "  endpoints:",
    ]
    for item in DEFAULT_ENDPOINTS:
        lines.append(f"    - name: {yaml_quote(item['name'])}")
        lines.append(f"      endpoint: {yaml_quote(item['endpoint'])}")
    lines.append("  recommendations:")
    lines.append("    # First row whose min_gib is <= installed RAM wins.")
    lines.append("    # `models` are hints. A served id matches when the hint")
    lines.append("    # appears in it, ignoring case and - : _ / . Qwen4 requires a known build.")
    for row in DEFAULT_RECOMMENDATIONS:
        lines.append(f"    - min_gib: {int(row['min_gib'])}")
        quoted = ", ".join(yaml_quote(model) for model in row["models"])
        lines.append(f"      models: [{quoted}]")
        lines.append(f"      note: {yaml_quote(row['note'])}")
    return lines
