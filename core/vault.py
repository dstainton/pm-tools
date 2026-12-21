"""Only native credential stores. Never load third-party or plaintext backends."""
import hashlib
import json
import os
import re
import sys
import uuid

REFERENCE = re.compile(r"\$\{STORE:([a-f0-9]{32})\}")
HELP = ("Cannot use the operating system credential store. Unlock it or ask IT for access. "
        "You can also use an approved environment variable. No password was saved in settings.")


class Unavailable(Exception):
    pass


def backend():
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Store
    elif sys.platform == "darwin":
        from keyring.backends.macOS import Keyring as Store
    elif sys.platform.startswith("linux"):
        from keyring.backends.SecretService import Keyring as Store
    else:
        raise Unavailable
    return Store()


def reference():
    return "${STORE:" + uuid.uuid4().hex + "}"


def identity(path, location, block, ref):
    # A copied reference cannot select another profile, service, endpoint or account.
    target = block.get("endpoint" if location[-1] == "api_key" else "base_url")
    account = block.get("email", "")
    match = REFERENCE.fullmatch(ref)
    if not match or not target or any(not isinstance(v, str) or "${" in v for v in (target, account)):
        raise Unavailable
    # The profile may not exist yet. Resolve its folder so Windows short names
    # and their expanded forms identify the same profile before and after setup.
    folder, filename = os.path.split(os.path.abspath(path))
    profile = os.path.join(os.path.realpath(folder), filename)
    fields = [os.path.normcase(profile), location, target, account, match[1]]
    return "pm-tools/" + hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def fetch(path, location, block, ref):
    try:
        value = backend().get_password(identity(path, location, block, ref), "pm-tools")
        if value and value.strip():
            return value
    except Exception:
        pass
    raise Unavailable


def put(path, location, block, ref, secret):
    # A new, unguessable entry for every write. Never overwrite a working credential.
    try:
        service = identity(path, location, block, ref)
        store = backend()
        try:
            store.set_password(service, "pm-tools", secret)
            if store.get_password(service, "pm-tools") == secret:
                return
        except BaseException:
            # A provider may commit the write before failing or being interrupted.
            discard(path, location, block, ref)
            raise
        discard(path, location, block, ref)
    except Exception:
        pass
    raise SystemExit(HELP) from None


def remove(path, location, block, ref):
    """Confirm deletion before changing the profile. Never assume a failed read means absent."""
    try:
        store = backend()
        service = identity(path, location, block, ref)
        store.delete_password(service, "pm-tools")
        if store.get_password(service, "pm-tools") is None:
            return
    except Exception:
        pass
    raise SystemExit("Could not confirm removal. Settings unchanged. Check the credential store "
                     "and use Manage sign-ins to restore access if needed.") from None


def discard(path, location, block, ref):
    try:
        backend().delete_password(identity(path, location, block, ref), "pm-tools")
    except Exception:
        print("The old entry may still be in your system credential store. Ask IT to check it.")


def check_edit(before, after, *, new_entry=None):
    """A general settings editor must never introduce a credential value."""
    from core.config_template import is_secret

    def check(old, new, location):
        if isinstance(new, dict):
            for key, item in new.items():
                check(old.get(key) if isinstance(old, dict) else None, item, location + (key,))
        elif isinstance(new, list):
            for i, item in enumerate(new):
                check(old[i] if isinstance(old, list) and i < len(old) else None, item, location + (i,))
        elif new and new != old and is_secret(location):
            if location == new_entry and REFERENCE.fullmatch(str(new)):
                return
            if not re.fullmatch(r"\$\{ENV:[A-Za-z_][A-Za-z0-9_]*\}|<YOUR_[A-Z_]+>", str(new)):
                sys.exit("Use Manage sign-ins or an approved environment variable. No changes saved.")
    check(before, after, ())
