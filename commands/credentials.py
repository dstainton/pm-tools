"""Repair one sign-in without running a command against a partial configuration."""

import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import warnings
from urllib.parse import urlsplit

import yaml

from commands import maintenance, setup
from core import config, diagnostics, progress, resources, sources, vault


NAMES = config.SERVICE_NAMES
REFERENCE = re.compile(r"\$\{ENV:([A-Za-z0-9_]+)\}")
STOP = "Cannot safely identify the saved service or credential. Ask the settings owner. Nothing saved."


def private():
    # On Windows a redirected NUL handle can also report isatty().
    return setup._tty() and all(stream is not None and stream.isatty()
                                and (sys.platform != "win32" or setup._tty(stream))
                                for stream in (sys.stdout, sys.stderr))


def hidden(prompt):
    # getpass otherwise falls back to echoed input on some terminals.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt).strip()
        except (getpass.GetPassWarning, OSError):
            sys.exit("Private input unavailable. Use an approved environment variable. Nothing saved.")


def advice(error):
    """Use only known categories. A 401 on its own cannot establish expiry."""
    cause = diagnostics.classify(error)
    if cause == "login":
        header = getattr(getattr(error, "response", None), "headers", {}).get("WWW-Authenticate", "")
        if re.search(r"\bexpired\b", header, re.I):
            return "The service reports an expired token. Renew it through your approved provider."
        return "Sign-in failed. Check the account. The credential may be invalid, expired, or revoked."
    return {
        "timeout": "The request timed out. Check your connection or VPN and retry.",
        "connection": "Cannot connect. Check your network or VPN and retry.",
        "server": "The service is temporarily unavailable. Wait and retry with the same credential.",
        "rate": "The service is limiting requests. Wait before retrying.",
        "denied": "Access denied. Ask the administrator to check permissions before retrying.",
        "missing": "The resource is missing or inaccessible. Check the approved link and permissions.",
    }.get(cause, diagnostics.explain(error))


def _at(data, path):
    for part in path:
        data = data[part]
    return data


def _scalar(text, path):
    # A single scalar span preserves comments, unrelated fields and line endings,
    # including inline mappings. Never follow merges or aliases during an edit.
    if any(isinstance(t, (yaml.tokens.AnchorToken, yaml.tokens.AliasToken)) for t in yaml.scan(text)):
        sys.exit(STOP)
    node = yaml.compose(text)
    for part in path:
        if isinstance(node, yaml.MappingNode):
            keys = [k.value for k, _ in node.value]
            if len(keys) != len(set(keys)):
                sys.exit(STOP)
            matches = [v for k, v in node.value if k.value == part]
            if len(matches) != 1:
                sys.exit(STOP)
            node = matches[0]
        elif isinstance(node, yaml.SequenceNode) and isinstance(part, int):
            node = node.value[part]
        else:
            sys.exit(STOP)
    if not isinstance(node, yaml.ScalarNode) or node.style in ("|", ">"):
        sys.exit(STOP)
    return node.start_mark.index, node.end_mark.index


def _probe_block(proposal, path, location):
    """Validate the whole proposal but expose only the selected service to a probe.

    A second missing sign-in (often the same variable in Confluence) must
    neither block Jira repair nor receive the proposed Jira credential.
    Substitute inert markers for those other slots only in this local copy.
    Operational reads still require the credentials for their selected services.
    """
    while True:
        try:
            checked = config.parse_config(proposal.encode(), path, services=("jira", location[0]))
            return _at(checked, location[:-1])
        except config.MissingCredential as missing:
            if missing.location == location:
                raise
            start, end = _scalar(proposal, missing.location)
            proposal = proposal[:start] + '"unavailable"' + proposal[end:]


def _verified_target(block, service):
    model = service in ("model", "local_models")
    url = block.get("endpoint" if model else "base_url") or ""
    parsed = urlsplit(url)
    if (not parsed.hostname or parsed.username is not None or parsed.query or parsed.fragment
            or not url.isascii() or re.search(r"[\s\\\x00-\x1f\x7f]", url)):
        sys.exit(STOP)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if model:
        if not local or parsed.scheme not in ("http", "https") or parsed.path.rstrip("/") not in (
                "", "/v1", "/api/v1", "/v1/chat/completions", "/api/v1/chat/completions", "/v1/completions"):
            sys.exit("Use the approved server's secret manager for this endpoint. Nothing saved.")
    else:
        from commands.guided import cloud_url
        cloud_url(url)
        if (parsed.scheme not in ("http", "https") or parsed.path.rstrip("/") not in
                (("", "/wiki") if service == "confluence" else ("",)) or not block.get("email")):
            sys.exit(STOP)
    return url.rstrip("/")


def check_identity(user, block):
    if not user or not user.get("accountId") or user.get("type") == "anonymous" or user.get("active") is False:
        raise diagnostics.Fault("login")
    email = user.get("emailAddress") or user.get("email")
    if email and email.casefold() != block["email"].casefold():
        sys.exit("The service returned a different account. Stop and check the sign-in. Nothing saved.")


def _verify(service, block):
    if service in ("model", "local_models"):
        # A public model list cannot establish that a replacement key works.
        try:
            sources.fetch_model_ids(block["endpoint"], direct=True)
        except Exception as error:
            if diagnostics.classify(error) not in ("login", "denied"):
                raise
        else:
            sys.exit("This model list is public. It cannot verify a key. Restore the existing "
                     "variable or move the same inline key to an approved variable in Manage sign-ins. Nothing saved.")
        ids = sources.fetch_model_ids(block["endpoint"], block["api_key"], direct=True)
        if not ids or service == "model" and block.get("name") and block["name"] not in ids:
            raise diagnostics.Fault("missing")
        return
    user = (sources.fetch_myself if service == "jira" else sources.fetch_confluence_myself)(block)
    check_identity(user, block)
    project = block.get("project")
    if service == "jira" and project:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", project):
            sys.exit(STOP)
        if sources.fetch_project(block, project).get("key") != project:
            sys.exit("Jira returned a different project. Nothing saved. Confirm the project with its owner.")


def _move_to_variable(path, original, location, current, start, end):
    """Compare locally. Never call a webhook or request additional permissions."""
    label = config.ENV_ONLY.get(location) or NAMES[location[0]]
    print(f"{label}. Use an approved environment variable. "
          "Ask your administrator to set it to the existing value. No service will be contacted.")
    if REFERENCE.fullmatch(current):
        print("Restore or renew the existing variable with your approved secret manager.")
        return False
    name = setup._ask("Enter the variable name only. Press [Enter] to cancel. ")
    if not name:
        return False
    if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or not current.strip()
            or "${" in current or os.getenv(name) != current):
        sys.exit("The variable must contain the same value. Check with your administrator. Nothing saved.")
    if not maintenance.consent(f"The values match. Replace only the {label} with a reference?"):
        return False
    ref = "${ENV:" + name + "}"
    proposal = original.decode()[:start] + json.dumps(ref) + original.decode()[end:]
    expected = yaml.safe_load(original)
    _at(expected, location[:-1])[location[-1]] = ref
    if yaml.safe_load(proposal) != expected:
        sys.exit(STOP)
    config.parse_config(proposal.encode(), path, local=True)
    revision = hashlib.sha256(original).hexdigest()
    with resources.guard(path):
        resources.editable(path)
        with resources.replacement(path, newline="") as output:
            output.write(proposal)
            resources.check(path, revision)
            if os.getenv(name) != current:
                sys.exit("Variable changed. Nothing saved.")
    print("Reference saved. Service access was not tested.")
    return hashlib.sha256(proposal.encode()).hexdigest()


def _repair(path, original, location, initial=None):
    service = location[0]
    label = NAMES.get(service)
    text = original.decode("utf-8")
    data = yaml.safe_load(text)
    current = _at(data, location)
    start, end = _scalar(text, location)
    if not isinstance(current, str) or ("${ENV:" in current and not REFERENCE.fullmatch(current)):
        sys.exit(STOP)
    if location in config.ENV_ONLY:
        return _move_to_variable(path, original, location, current, start, end)
    removed = current == config.REMOVED
    ref = REFERENCE.fullmatch(current)
    variable = ref[1] if ref else None
    stored = vault.REFERENCE.fullmatch(current)
    store = ("operating system credential store" if stored else
             f"environment variable {variable}" if ref else "private settings file")
    revision = hashlib.sha256(original).hexdigest()
    if removed:
        store = "removed sign-in"
        print(f"{label} sign-in was removed. Choose a replacement.")
    else:
        print(f"{label} sign-in uses the {store}.")
    if variable:
        print("Restore or renew it under the same name using your approved secret manager. "
              "If it requires a new terminal, reopen this command there. Never type a secret into a command.")
    if service in ("jira", "confluence"):
        print(f"Get an approved replacement from {setup.TOKEN_PAGE} if needed.")
    print("You can enter a new secret privately or use a variable supplied by your organization. "
          "Other services keep their own settings.")
    while True:
        resources.check(path, revision)
        choices = [("Retry with the current credential", "retry"),
                   ("Use a replacement from an approved environment variable", "replace"),
                   ("Enter a new secret privately and keep it in the system credential store", "new")]
        if not current or removed:
            choices.pop(0)
        if not ref and not stored and current and not removed:
            choices.append(("Move the existing secret out of the settings file", "move"))
            if service in ("model", "local_models"):
                choices.append(("Move the same key to an approved variable without contacting the server", "variable"))
        if stored:
            choices.append(("Remove this stored sign-in from this device", "remove"))
        action = initial or maintenance.choose(f"{label} sign-in", choices)
        initial = None
        if action == "variable":
            return _move_to_variable(path, original, location, current, start, end)
        if action == "remove":
            if not maintenance.consent("Delete this entry? You will need to replace it before using this service."):
                return False
            proposal = text[:start] + json.dumps(config.REMOVED) + text[end:]
            expected = yaml.safe_load(original)
            _at(expected, location[:-1])[location[-1]] = config.REMOVED
            if yaml.safe_load(proposal) != expected:
                sys.exit(STOP)
            config.parse_config(proposal.encode(), path, local=True)
            with resources.guard(path):
                resources.editable(path)
                try:
                    with resources.replacement(path, newline="") as output:
                        output.write(proposal)
                        resources.check(path, revision)
                        vault.remove(path, location, _at(data, location[:-1]), current)
                        resources.check(path, revision)
                except OSError:
                    sys.exit("Check the credential store before retrying. The profile could not be updated.")
            print("Sign-in removed. Use Manage sign-ins to provide a replacement. Other profiles are unchanged.")
            return "removed"
        secret = None
        if action in ("new", "move"):
            secret = current if action == "move" else hidden("Paste the new secret. Press [Enter] to cancel. ")
            if not secret:
                return False
        name = variable if not secret else None
        if action == "replace":
            name = setup._ask("Variable name only, never the secret ([Enter] goes back): ")
            if not name:
                continue
            if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", name):
                print("Use a variable name with letters, digits, or underscores. Nothing saved.")
                continue
        if name and not os.getenv(name, "").strip():
            print(f"{label} variable is missing or empty. Restore it and retry. Nothing saved.")
            continue
        value = vault.reference() if secret else "${ENV:" + name + "}" if name else current
        changed = value != current
        proposal = text[:start] + json.dumps(value) + text[end:] if changed else text
        expected = yaml.safe_load(text)
        _at(expected, location[:-1])[location[-1]] = value
        if yaml.safe_load(proposal) != expected:
            sys.exit(STOP)
        def selected():
            if not secret:
                return _probe_block(proposal, path, location)
            # Only the in-memory probe receives the value. Never interpolate a secret into YAML.
            candidate = proposal[:start] + '"pending"' + proposal[start + len(json.dumps(value)):]
            checked = _probe_block(candidate, path, location)
            checked[location[-1]] = secret
            return checked

        block = selected()
        destination = _verified_target(block, service)
        if block.get("email"):
            print("Check the account before signing in. " + maintenance.cli._safe(block["email"]))
        if not maintenance.consent(f"Check {label} at {destination} with this credential? Read access only."):
            return False
        resources.check(path, revision)
        if selected() != block:
            sys.exit("Sign-in or destination changed. Retry before saving.")
        progress.start(f"Checking {label} access")
        try:
            _verify(service, block)
        except Exception as error:
            progress.finish()
            print(advice(error), "Nothing saved.")
            continue
        finally:
            progress.finish()
        resources.check(path, revision)
        if changed:
            replacement = "the system credential store" if secret else name
            print(f"Preview for {label} at {destination}. Replace the {store} with a reference to {replacement}. "
                  "No service, account, scope, or other sign-in will be changed.")
            if not maintenance.consent("Save only this reference?"):
                return False
            if selected() != block:
                sys.exit("Sign-in or destination changed. Retry before saving.")
            with resources.guard(path):
                resources.editable(path)
                resources.check(path, revision)
                if secret:
                    vault.put(path, location, _at(expected, location[:-1]), value, secret)
                try:
                    with resources.replacement(path, newline="") as output:
                        output.write(proposal)
                        resources.check(path, revision)
                except BaseException:
                    if secret and resources.revision(path) == revision:
                        vault.discard(path, location, block, value)
                    raise
                if stored:
                    vault.discard(path, location, _at(data, location[:-1]), current)
        print(f"{label} access checked.", "Reference saved." if changed else "Settings unchanged.")
        return hashlib.sha256(proposal.encode()).hexdigest()


def run(path, revision, location=None):
    """The only operation permitted here is checking or rebinding a credential."""
    if not private():
        sys.exit("Open Manage sign-ins in a private terminal.")
    progress.finish()
    path = Path(path)
    try:
        resources.editable(path)
        resources.check(path, revision)
        original = path.read_bytes()
        if hashlib.sha256(original).hexdigest() != revision:
            sys.exit("Settings changed. Reopen guided Doctor.")
        if location is None:
            data = yaml.safe_load(original)
            choices = [(NAMES[s], (s, key)) for s, key in (
                ("jira", "api_token"), ("confluence", "api_token"), ("model", "api_key"))
                if (data.get(s) or {}).get(key) or (s == "model" and key in (data.get(s) or {})
                                                    and data[s].get("endpoint"))]
            for index, endpoint in enumerate((data.get("local_models") or {}).get("endpoints") or []):
                if endpoint.get("api_key"):
                    choices.append((f"Local AI server {index + 1}", ("local_models", "endpoints", index, "api_key")))
            for location, label in config.ENV_ONLY.items():
                try:
                    value = _at(data, location)
                except (KeyError, TypeError):
                    continue
                if isinstance(value, str) and value and not value.startswith("<YOUR_"):
                    choices.append((label, location))
            if not choices:
                setup._explain("No saved sign-ins. In pm, choose Connect Jira or change scope and sources.")
                return False
            location = choices[0][1] if len(choices) == 1 else maintenance.choose(
                "Which sign-in needs attention?", choices)
        initial = None
        if isinstance(location, dict):
            initial, location = location["action"], location["location"]
            if initial not in ("retry", "replace") or not REFERENCE.fullmatch(_at(yaml.safe_load(original), location)):
                sys.exit(STOP)
        revision = _repair(path, original, location, initial)
        if revision == "removed":
            return False
        if revision:
            return revision
    except (maintenance.Back, EOFError, KeyboardInterrupt):
        pass
    except (OSError, ValueError, TypeError, KeyError, IndexError, yaml.YAMLError):
        sys.exit(STOP)
    print("Sign-in cancelled. Nothing saved.")
    return False


def load(path, expected=None, resume_read=False, services=None):
    repaired = False
    while True:
        try:
            cfg = config.load_config(path, services=services)
        except config.MissingCredential as issue:
            if not private():
                raise
            if expected and issue.revision != expected:
                sys.exit("Settings changed. Reopen guided Doctor.")
            print(issue.code)
            repaired = True
            local = config.parse_config(Path(path).read_bytes(), path, local=True)
            resources.check(path, issue.revision)
            expected = maintenance.invoke(local, "signin", selection=issue.location)
            # Each service sharing the missing variable still needs its own identity check.
            if (services == config.DIAGNOSTICS and issue.variable and
                    (local.get("confluence") or {}).get("api_token") == _at(local, issue.location)):
                services = config.SignIns(("jira", "confluence"), services.inspect)
            if not expected:
                sys.exit("Access remains unverified. Choose Manage sign-ins when you are ready to retry.")
        else:
            if expected and cfg["_revision"] != expected:
                sys.exit("Settings changed. Reopen guided Doctor.")
            if repaired and resume_read:
                print("Access restored. Continuing the selected read.")
            elif repaired:
                print("Access restored. Return to the original task after checking any previous writes.")
                return None
            return cfg
