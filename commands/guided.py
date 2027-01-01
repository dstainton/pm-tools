"""Guided setup keeps the proposed configuration in memory through approval."""

import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

import yaml

from commands import setup
from commands.knowledge import _safe
from core import config, config_edit, diagnostics, migrations, progress, registers, resources, sources


def cloud_url(url):
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        sys.exit("Invalid link. Copy the full HTTPS URL from your browser.")
    if (parsed.scheme != "https" or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]*\.atlassian\.net", parsed.netloc, re.I | re.ASCII)):
        sys.exit("Use an HTTPS link to your Jira Cloud site (your-site.atlassian.net).")
    return "https://" + parsed.netloc.lower(), parsed.path


def project_url(url):
    site, path = cloud_url(url)
    if path == "/wiki" or path.startswith("/wiki/"):
        sys.exit("That is a Confluence link. You can connect Confluence later. "
                 "Open a Jira issue in your project and copy its browser address.")
    browse = re.fullmatch(r"/browse/([A-Za-z][A-Za-z0-9_]*)(?:-[0-9]+)?/?", path)
    if browse:
        return site, browse[1].upper()
    match = re.fullmatch(
        r"/(?:jira/(?:software|core|servicedesk)/(?:c/)?)?projects"
        r"/([A-Za-z][A-Za-z0-9_]*)(?:/.*)?", path)
    if not match:
        sys.exit("Open the project in Jira and copy its link. Use /projects/KEY or an issue link like /browse/KEY-123.")
    return site, match[1].upper()


def _answer(value, prompt):
    if not value and setup._tty():
        value = setup._ask(prompt)
    if not value:
        sys.exit("Missing answer. Nothing saved. Run pm setup --guided in a terminal.")
    return value.strip()


def _read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _collection_effects(original, text):
    """Describe changes to eligibility without opening or creating a knowledge store."""
    from core import knowledge, knowledge_sources
    if not original or migrations.is_starter(original):
        return []
    before, after = [config.apply_defaults(yaml.safe_load(v)) for v in (original, text)]
    old, new = [set(knowledge_sources.configured(cfg)) for cfg in (before, after)]
    changed = {s for s in old & new if knowledge.boundary(before, s) != knowledge.boundary(after, s)}

    def names(sources):
        from commands import maintenance
        return ", ".join(maintenance.source_name(s) for s in sorted(sources))

    effects = []
    if new - old:
        effects.append(f"Future updates to local search can copy data from {names(new - old)}.")
    if old - new:
        effects.append(f"Future updates to local search will skip {names(old - new)}. Local copies stay on disk.")
    if changed:
        effects.append(f"If you already use local search, earlier {names(changed)} results will be hidden "
                       "until pm-tools verifies them again.")
    if effects:
        effects.append("Saving does not start a scan. Any existing schedules will use the new settings.")
    return effects


def _save(path, original, text, args, preview, verified_env=None, entry=None, *,
          decision="Save these personal settings on this device?", edit=None, recheck=None):
    from core import vault
    proposed = yaml.safe_load(text)
    vault.check_edit(yaml.safe_load(original) if original else {}, proposed,
                     new_entry=entry[0] if entry else None)
    config.validate(config.apply_defaults(proposed))
    preview = [*preview, *_collection_effects(original, text)]
    if not setup._confirm_write(args, list(map(_safe, preview)), decision=decision, edit=edit):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
            temp = Path(fh.name)
            fh.write(text.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        with resources.guard(path):
            resources.editable(path)
            if _read(path) != original:
                sys.exit("Settings changed during setup. Nothing saved. Review the file and try again.")
            if recheck:
                recheck()
            if verified_env and os.getenv(verified_env[0]) != verified_env[1]:
                sys.exit("Credential changed. Retry sign-in before saving. Nothing saved.")
            if entry:
                location, secret = entry
                block = yaml.safe_load(text)[location[0]]
                ref = block[location[-1]]
                vault.put(path, location, block, ref, secret)
                try:
                    if _read(path) != original:
                        sys.exit("Settings changed before saving. Check your sign-in again.")
                    os.replace(temp, path)
                except BaseException:
                    if _read(path) == original:
                        vault.discard(path, location, block, ref)
                    raise
            else:
                os.replace(temp, path)
        temp = None
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    return True


def _retry(message, choices):
    from commands import credentials, maintenance
    progress.finish()
    if not credentials.private():
        sys.exit(message)
    return maintenance.choose(message, choices)


def _correct(prompt, check, initial=None, *, default=None):
    """Keep valid answers in the caller. Only request the failing field again."""
    from commands import credentials, maintenance
    while True:
        if initial is not None:
            answer = initial
        elif default is not None:
            answer = setup._ask(f"{prompt} [{_safe(default)}] ") or default
        else:
            answer = setup._ask(prompt + "\n[Enter] alone cancels this step.\n")
        if initial is None and (not answer or answer.casefold() == "q"):
            raise maintenance.Back
        try:
            return check(answer.strip())
        except SystemExit as error:
            if not credentials.private():
                raise
            setup._explain(str(error.code), "Nothing saved for this step. Try again.")
            initial = None


def _email(value):
    if not re.fullmatch(r"[^@\s$]+@[^@\s$]+", value):
        sys.exit("Enter your Atlassian email address.")
    return value


def _login(args, interactive, retry=False):
    from commands import credentials, maintenance
    if interactive and (retry or not args.token_env):
        setup._explain("", "Sign in with an API token",
                       "A token is a private code that lets pm-tools sign in as you. Keep your password private.",
                       "Press [Enter] for a hidden prompt and a link to get a token. Your device stores it only if you save.",
                       "If your organization set up an environment variable, you can type its name instead, for example JIRA_TOKEN.",
                       "Never paste a token at this visible prompt.")
    env = None if retry else args.token_env
    while True:
        if not env and setup._tty() and not args.yes:
            env = setup._ask("[Enter] Hidden prompt  [Q] Cancel  Or type a variable name\n")
            if env.casefold() == "q":
                raise maintenance.Back
        if env:
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env) and os.getenv(env, "").strip():
                return env, os.environ[env]
            if not interactive:
                sys.exit("Token variable missing or empty. Check --token-env. Nothing saved.")
            print("Token variable missing or empty. Restore it with your secret manager or try another name. Nothing saved.")
            env = None
        elif setup._tty() and not args.yes:
            setup._explain("If you need a token, open this page in your browser and create one for this account.",
                           f"  {setup.TOKEN_PAGE}",
                           "Use only a token approved by your organization. If unsure, cancel and ask your administrator.",
                           "Copy the token. Nothing will appear when you paste it here.")
            if not credentials.private():
                sys.exit("Use a private terminal or --token-env. Nothing saved.")
            token = credentials.hidden("Paste token, then press [Enter]. Blank cancels. ")
            if not token:
                raise maintenance.Back
            if "${ENV:" not in token:
                return None, token
            print("Give the variable name at the previous prompt. Nothing saved.")
        else:
            sys.exit("Supply --token-env with the name of your Jira token variable.")


def _start(args, path, original):
    from commands import credentials, maintenance
    if args.site or args.project or args.token:
        sys.exit("Use the project link alone for scope and --token-env for credentials.")
    interactive = credentials.private() and not args.yes and args.guided
    link, email = args.project_url, args.email
    if interactive:
        setup._explain("Connect a Jira Cloud project",
                       "Type your answer and press [Enter]. For [Y], type Y and press [Enter].",
                       "You will review the settings before saving. You can stop after any saved step.",
                       "In Jira, open an issue and copy the address at the top of your browser.",
                       "Example  https://example.atlassian.net/browse/APP-42",
                       "This selects project APP, including work outside a single issue or board.")
    while True:
        site, project = (_correct("Paste your Jira project or issue link", project_url, link) if interactive
                         else project_url(_answer(link, "Paste your Jira Cloud project link: ")))
        setup._explain("", "Check the site and project code against Jira", f"Jira site  {site}", f"Project    {project}")
        if setup._tty() and not args.yes:
            setup._explain("Next, pm-tools will send your email and API token to this site to check your account and project access.",
                           "This check saves no settings and makes no changes in Jira.")
            correct = "  [C] Correct link" if interactive else ""
            answer = setup._ask(f"Use this Jira project?\n[Y] Continue{correct}  [Enter] Stop\n").casefold()
            if interactive and answer == "c":
                link = None
                continue
            if answer not in ("y", "yes"):
                print("Stopped before sign-in. Nothing saved.")
                return False
        email = (_correct("Email you use to sign in to Jira", _email, email) if interactive else
                 _email(_answer(email, "Atlassian email: ")))
        env, token = _login(args, interactive)
        retry_link = False
        while True:
            if _read(path) != original:
                sys.exit("Settings changed. Reopen guided setup before signing in.")
            jira = dict(base_url=site, project=project, email=email, api_token=token)
            progress.start(f"Checking Jira login and access to {project}")
            try:
                user = sources.fetch_myself(jira)
                credentials.check_identity(user, jira)
                found = sources.fetch_project(jira, project)
                if found.get("key") != project:
                    sys.exit("Jira returned a different project. Check the link with its owner. Nothing saved.")
            except Exception as err:
                if not interactive:
                    sys.exit("Cannot verify Jira access. " + diagnostics.explain(err) +
                             " Check the site and project permissions. Nothing saved. Retry with pm setup --guided.")
                cause = diagnostics.classify(err)
                problem = credentials.advice(err)
            else:
                break
            finally:
                progress.finish()
            choices = [("Retry the same sign-in", "retry"), ("Use a different API token", "token"),
                       ("Correct the email", "email"), ("Correct the Jira link", "link")]
            if cause == "login":
                choices[0], choices[1] = choices[1], choices[0]
            action = _retry(problem + " Nothing saved.", choices)
            if action == "retry":
                continue
            del token, jira
            if action == "link":
                link = None
                retry_link = True
                break
            if action == "email":
                email = _correct("Email you use to sign in to Jira", _email)
            env, token = _login(args, interactive, retry=True)
        if retry_link:
            continue
        break
    if env:
        if os.getenv(env) != token:
            sys.exit("Credential changed. Retry sign-in before saving.")
        jira["api_token"] = "${ENV:" + env + "}"

    else:
        from core import vault
        jira["api_token"] = vault.reference()
    prior = yaml.safe_load(original) if original and not migrations.is_starter(original) else {}
    additions = {}
    if interactive:
        setup._explain(f"Sign-in worked. You have access to {project}. No settings saved yet.")
    if interactive and "learn_commands" not in prior:
        additions["learn_commands"] = True

    while True:
        try:
            return _save_connection(path, original, args, prior, additions, jira, env, token)
        except setup.ChangeReview:
            additions["learn_commands"] = not additions["learn_commands"]


def _save_connection(path, original, args, prior, additions, jira, env, token):
    site, project = jira["base_url"], jira["project"]
    # Keep updates from supplying example field IDs for an unverified site.
    jira.update(story_points_field="", start_date_field="")
    if prior:
        from core import config_template
        # Retain personal folders, earlier approvals, comments and upgrade defaults.
        text = config_template.remove_key(original.decode("utf-8"), ("local_only",))
        if text is None:
            sys.exit("Cannot update these personal settings safely. Nothing saved.")
        if text and not text.endswith("\n"):
            text += "\n"
        text += yaml.safe_dump(dict(jira=jira, **additions), sort_keys=False)
        expected = dict(prior, jira=jira, **additions)
        del expected["local_only"]
        if yaml.safe_load(text) != expected:
            sys.exit("Cannot preserve the existing settings. Nothing saved.")
    else:
        text = yaml.safe_dump(dict(config_version=migrations.template_version(), jira=jira, **additions),
                              sort_keys=False) + "workstreams:\n"
    preview = [f"Jira: {site}", f"Project: {project}", "Save your sign-in email in settings (hidden here).",
               "Save the variable name only. Keep the token in the environment variable." if env else
               "Keep the token in the operating system credential store."]
    edit = None
    if "learn_commands" in additions:
        show = additions["learn_commands"]
        edit = "Hide commands" if show else "Show commands"
        preview.append("Show the commands pm-tools runs for you. You do not need to type them."
                       if show else "Hide commands. This does not change what runs.")
    if original is not None and not prior:
        preview.insert(0, "Replace the example settings and sample workstreams. Your inbox stays as it is.")
    preview.append("Jira stays unchanged. You choose separately whether to read issues for a report.")
    if _save(path, original, text, args, preview, verified_env=(env, token) if env else None,
             edit=edit, entry=None if env else (("jira", "api_token"), token),
             decision=f"Save this Jira connection for {project} on this device?"):
        setup._explain(f"Project saved. Jira access verified for {project}.")
        return text.encode("utf-8")
    return False


def _choose(question, choices, *, aliases=None):
    from commands import maintenance
    if not choices:
        sys.exit("No choices available. Check Jira components and project access.")
    return maintenance.choose(question, choices, continuous=True, aliases=aliases, by_name=True)


def _scope(cfg, product_only=False):
    choices = [("No product" if product_only else "Whole team", (None, None))]
    aliases = {}
    for kind in ("product",) if product_only else ("product", "workstream"):
        for row in cfg.get(kind + "s") or []:
            value = kind, row["abbrev"]
            choices.append((f"{kind.title()} {row.get('name')} ({row['abbrev']})", value))
            aliases[value] = {str(row.get(field) or "").casefold() for field in ("name", "abbrev")}
    if len(choices) == 1:
        if not product_only:
            setup._explain("This applies to the whole team because there are no products or workstreams yet.")
        return None, None
    if product_only:
        setup._explain("Choose No product to track this work separately. You can still use Today.")
        return _choose("Which product should include this workstream in reports?", choices, aliases=aliases)
    return _choose("Which group is this source for? This does not change who has access.", choices, aliases=aliases)


def _plain(value):
    if not value or "${ENV:" in value or not value.isprintable():
        sys.exit("Use a plain name.")
    return value


def _field(prompt):
    return _correct(prompt.strip(), _plain)


def _read_service(cfg, message, operation, alternatives=(), *, advice=None):
    """Retry only this read, never a save or a previous consent."""
    from commands import credentials
    while True:
        resources.check(cfg["_config_path"], cfg["_revision"])
        progress.start(message)
        try:
            return operation()
        except Exception as error:
            problem = (advice or credentials.advice)(error)
        finally:
            progress.finish()
        choice = _retry(f"{message} failed. {problem} This check changed nothing. Earlier saves are safe.",
                        [("Retry this check", None), *alternatives])
        if choice:
            return choice


def _group(cfg, entry, project, settings):
    from commands import doctor
    mode = settings["by"]
    switch = mode == "component" and not cfg.get("workstreams") and not settings["child_component_wins"]
    setup._explain("", f"Choose issues in Jira project {project}",
                   "pm-tools will read Jira to count open matches. It will not edit any issues.")
    if settings["inherit_from_parent"]:
        setup._explain("If an Epic matches, its child issues can appear too, even without the same tag."
                       if not settings["child_component_wins"]
                       else "A child issue can match through its parent if it has no value of its own.")
    else:
        setup._explain("Each issue needs its own matching value. Parent issues do not pass it on.")
    while True:
        if mode == "component":
            names = _read_service(cfg, f"Reading Jira components for {project}",
                                  lambda: sources.fetch_project_components(cfg["jira"], project),
                                  [("Use a Jira label instead", "label")] if switch else [])
            if names == "label":
                mode = "label"
            else:
                choices = [(name, name) for name in names if name and "${ENV:" not in name]
                if not choices:
                    print("No components available. Nothing saved. You can still assess the project.")
                if switch:
                    choices.append(("Use an existing Jira label instead", None))
                if not choices or not names:
                    choices.append(("Check for components again", False))
                if choices and choices[0][1]:
                    setup._explain("Open an issue you want to follow. Find Components in its Jira details.",
                                   "Choose the same value below. If unsure, cancel and check with your team.")
                if switch:
                    setup._explain("If your team uses Labels instead, choose that option. Saving it makes labels the rule for all workstreams.")
                component = _choose("Which Jira component or option should this workstream use?", choices)
                if component is False:
                    continue
                if component:
                    entry["components"] = [component]
                    return mode, "component", component
                mode = "label"
        field = mode == "field"
        what = "value of " + settings["field"] if field else "label"
        key = "field_values" if field else "labels"
        setup._explain(f"Copy the value of {settings['field']} from a Jira issue, for example Routing."
                       if field else "Copy one label from the Labels field on a Jira issue, for example routing-team.")
        value = _field(f"Exact Jira {what}")
        probe = dict(cfg, membership=dict(settings, by=mode))

        def matches():
            query = doctor._membership_jql(probe, dict(entry, **{key: [value]}))
            return bool(query and sources.fetch_jira_keys(dict(cfg["jira"], _require_complete_keys=True), query))

        alternatives = [("Try another " + ("field value" if field else "label"), "again")]
        if switch:
            alternatives.append(("Choose a component instead", "component"))
        if field:
            print("If Jira cannot use this field, confirm its name and permissions with your administrator.")
        result = _read_service(cfg, "Checking for matching Jira issues", matches, alternatives)
        if result is True:
            entry[key] = [value]
            return mode, what, value
        if result is False:
            result = _retry("No open issues matched that " + ("field value" if field else "label") +
                            ". Check spelling and access. Nothing saved.", alternatives)
        if result == "component":
            mode = "component"


def _short_name(cfg, kind, value):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", value):
        sys.exit("Start the short name with a letter. Use letters, digits, hyphens, or underscores.")
    if (kind == "product" and value.upper() == "UNASSIGNED" or
            any(row["abbrev"].casefold() == value.casefold() for row in cfg.get(kind + "s") or [])):
        sys.exit(f"That {kind} short name is reserved or already in use. Choose another.")
    return value.upper()


def _save_product(path, original, args, cfg):
    from commands import credentials, products
    setup._explain("", "Add a product for reporting",
                   "A product groups workstreams. For example, Billing could include Invoices and Refunds.",
                   "A product alone selects no issues. Add a workstream to see work in Today.")
    name = _field("Product name (example Billing)")
    text = _list_block(original.decode("utf-8"), "products")
    code = _suggest_names(cfg, name, "products")[1]
    while True:
        entry = dict(name=name, abbrev=code)
        updated = products.add_entry_to_text(text, entry)
        _check_append(text, updated, "products", entry)
        preview = [f"Add product: {name} ({code})",
                   "This creates a local reporting group. Jira and existing workstreams stay unchanged."]
        try:
            saved = _save(path, original, updated, args, preview, edit="Edit short name",
                          decision="Save this product for reports?")
        except setup.ChangeReview:
            code = _correct("Product short name (example BILL)",
                            lambda value: _short_name(cfg, "product", value), default=code)
            continue
        if saved:
            setup._explain(f"Settings saved. Added product {name} ({code}).")
            if not cfg["workstreams"] and credentials.private():
                return updated.encode()
        return None


def _suggest_names(cfg, value, key="workstreams"):
    """Offer editable local labels. Never change the actual Jira match."""
    rows = cfg.get(key) or []
    titles = {row["name"].casefold() for row in rows}
    codes = {row["abbrev"].upper() for row in rows}
    title = _safe(value).strip() or "Workstream"
    words = re.findall("[A-Za-z0-9]+", title)
    base = ("".join(word[0] for word in words) if len(words) > 1 else title[:3]).upper()
    base = re.sub("[^A-Z0-9]", "", base)[:8]
    if not base or base[0].isdigit():
        base = ("WS" if key == "workstreams" else "P") + base
    name, code = title, base
    i = 1
    while name.casefold() in titles or code in codes:
        i += 1
        if name.casefold() in titles:
            name = f"{title} {i}"
        if code in codes:
            code = f"{base}{i}"
    return name, code


def _workstream_rule(cfg, scope, project):
    from commands import doctor
    from core import workstreams
    entry = dict(scope)
    settings = workstreams.membership_settings(cfg)
    mode, what, value = _group(cfg, entry, project, settings)
    probe = dict(cfg, membership=dict(settings, by=mode))
    query = _read_service(cfg, "Finding Jira issues that match this rule",
                          lambda: doctor._membership_jql(probe, dict(entry)))
    if not query:
        sys.exit("Cannot verify workstream membership. Nothing saved.")
    keys = _read_service(cfg, "Counting open issues in this workstream",
                         lambda: sources.fetch_jira_keys(dict(cfg["jira"], _require_complete_keys=True), query))
    count = len(set(keys))
    preview = [f"Jira project {project}, {what}: {value}",
               f"Matching open issues: {count}. Jira issues stay unchanged."]
    if count:
        preview.append("If the count looks wrong, choose [C] to change the rule.")
    else:
        preview.append("No open issues matched. Save only if you expect this workstream to be empty. [C] changes the rule.")
    return entry, value, preview, mode != settings["by"]


def _save_workstream(path, original, args, cfg):
    from commands import maintenance, workstreams
    from core import knowledge_sources, workstreams as membership
    setup._explain("", "Add a workstream for Today and reports",
                   "Choose the Jira issues to follow. You can edit the suggested name before saving.")
    custom = None
    product = None
    choose_product = True
    while True:
        resources.check(path, cfg["_revision"])
        if choose_product:
            _, product = _scope(cfg, product_only=True)
            choose_product = False
            scope = {"product": product} if product else {}
            project = membership.project_of(cfg, scope)
            projects = [] if project else knowledge_sources.projects(cfg)
        if not project:
            if not projects:
                sys.exit("No project is available for this workstream. Check the Jira scope first.")
            try:
                project = projects[0] if len(projects) == 1 else maintenance.choose(
                    "Which Jira project contains this workstream?", [(key, key) for key in projects])
            except maintenance.Back as stop:
                if stop.args != ("back",) or not cfg.get("products"):
                    raise
                choose_product = True
                continue
            scope["project"] = project
        try:
            entry, value, details, switch = _workstream_rule(cfg, scope, project)
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise
            if len(projects) > 1:
                project = None
            elif cfg.get("products"):
                choose_product = True
            else:
                raise
            continue
        text = _list_block(original.decode("utf-8"), "workstreams")
        if switch:
            expected = yaml.safe_load(text)
            expected["membership"] = dict(expected.get("membership") or {}, by="label")
            text = config_edit.ensure_block(text, "membership")
            text, status = config_edit.set_scalar(text, "membership", "by", "label", replace={"component"})
            if status != "written" or yaml.safe_load(text) != expected:
                sys.exit("Cannot safely change membership. Nothing saved.")
            details.append("Use labels for all workstreams in these settings.")
        if product:
            product_name = setup._row(cfg, "product", product)["name"]
            details.append(f"Include in reports for {product_name} ({product}).")
        else:
            details.append("Track separately, without a product.")
        name, code = custom or _suggest_names(cfg, value)
        while True:
            entry.update(name=name, abbrev=code)
            updated = workstreams.add_entry_to_text(text, entry)
            _check_append(text, updated, "workstreams", entry)
            try:
                saved = _save(path, original, updated, args,
                              [f"Add workstream: {name} ({code})", *details],
                              edit={"c": "Change rule", "e": "Edit names"},
                              decision="Save this rule for Today and reports?")
            except setup.ChangeReview as change:
                if change.args == ("c",):
                    break
                setup._explain("These names appear in reports. [Enter] keeps the value shown. [Q] cancels.")
                name = _correct("Workstream name", _plain, default=name)
                code = _correct("Short name for reports (example REF)",
                                lambda val: _short_name(cfg, "workstream", val), default=code)
                custom = name, code
                continue
            if saved:
                setup._explain(f"Settings saved. Added workstream {name} ({code}).")
                return updated.encode()
            return None


def _list_block(text, key):
    # Avoid creating a second YAML key alongside an inline list.
    data = yaml.safe_load(text)
    if data.get(key) == []:
        text = re.sub(rf"^{key}:[ \t]*\[\]", f"{key}:", text, flags=re.M)
    if key in data and config_edit.find_block(text.splitlines(), key)[0] is None:
        sys.exit(f"Cannot safely extend this {key} layout. Nothing saved.")
    return config_edit.ensure_block(text, key)


def _check_append(text, updated, key, entry):
    expected = yaml.safe_load(text)
    expected[key] = (expected.get(key) or []) + [entry]
    if yaml.safe_load(updated) != expected:
        sys.exit("Cannot preserve the settings with this edit. Nothing saved.")


def _documentation(text, cfg, kind):
    from commands import maintenance, wiki_setup
    raw = yaml.safe_load(text)
    block = cfg.get("confluence") or {}
    wiki = cfg["jira"]["base_url"].rstrip("/").lower() + "/wiki"

    if kind == "register":
        setup._explain("A register tracks risks or decisions. Choose the parent page or folder that lists the entries.",
                       "For example, link the Risk log that contains one child page per risk.")
    else:
        setup._explain("Connect a Confluence page or folder so pm-tools can find related documents.",
                       "You will choose which team or group it covers after pm-tools checks access.")
    setup._explain("Open the page or folder in Confluence and copy the full address from your browser.",
                   "Use the same site as Jira. A short sharing link will not work.",
                   "Page    https://example.atlassian.net/wiki/spaces/APP/pages/123",
                   "Folder  https://example.atlassian.net/wiki/spaces/APP/folder/456")

    def page_link(value):
        return wiki_setup.parse_link(value, wiki)

    while True:
        space, section, page_id = _correct("Confluence page or folder link", page_link)
        target = section.rstrip("s")
        if block.get("base_url") and block["base_url"].rstrip("/").lower() != wiki:
            sys.exit("The configured Confluence site differs. Nothing saved.")
        if not block.get("base_url"):
            setup._explain(f"Confluence site  {wiki}",
                           "This sends your Jira email and API token to this site to check your account and read the link.",
                           "You will decide separately whether to save the connection.")
            if not maintenance.consent("Use your Jira sign-in for this check?"):
                raise maintenance.Back
            if "confluence" not in raw:
                text += "\nconfluence:\n"
            from commands import credentials
            from core import vault
            ref = raw["jira"]["api_token"]
            if not credentials.REFERENCE.fullmatch(ref):
                ref = vault.reference()
            for key, value in (("base_url", wiki), ("email", raw["jira"]["email"]),
                               ("api_token", ref)):
                text, status = config_edit.set_scalar(text, "confluence", key, value)
                if status != "written":
                    sys.exit("Cannot safely set the Confluence login. Nothing saved.")
            block = dict(cfg["jira"], base_url=wiki)

            def check_account():
                credentials.check_identity(sources.fetch_confluence_myself(block), block)

            _read_service(cfg, "Checking your Confluence account", check_account,
                          advice=lambda error: wiki_setup.advice(error, account=True))
            setup._explain("Confluence confirmed your account. The link still needs to be checked.")

        probe = dict(cfg, confluence=block)
        page = _read_service(cfg, f"Checking Confluence {target} access",
                             lambda: wiki_setup.read_link(probe, space, target, page_id),
                             [("Enter a different page or folder link at the next prompt", "link")],
                             advice=wiki_setup.advice)
        if page != "link":
            setup._explain(f"Access confirmed for {page.get('title') or 'item ' + page_id} in space {space}.")
            break

    while True:
        scope, code = _scope(cfg)
        if kind == "register":
            break
        if not scope:
            if any(block.get(k) for k in ("team_page", "team_page_id", "root_title", "root_page_id")):
                print("A team page already exists. Use Manage Confluence links and registers in Doctor to change it.")
                raise maintenance.Back
            break
        from commands.wiki_setup import _parent
        row = setup._row(cfg, scope, code)
        if row.get("confluence_page") is False or any(
                row.get(k) for k in ("confluence_page", "confluence_page_id", "confluence_cql")):
            print("That group already has a source. Nothing saved. Choose another group or go back.")
            continue
        parent = _read_service(cfg, "Checking the Confluence parent", lambda: _parent(probe, scope+"s", row))
        if parent and parent not in [str(a.get("id")) for a in page.get("ancestors", [])]:
            print("Page outside the expected hierarchy. Nothing saved. Choose another group or go back.")
            continue
        break
    target = f"{scope} {code}" if scope else "the whole team"
    preview = [f"Confluence link  {wiki}/spaces/{space}/{section}/{page_id}",
               f"Use for {target}. No Confluence content will change."]
    if not (cfg.get("confluence") or {}).get("base_url"):
        preview.append("Save the Jira email for Confluence and reuse the approved sign-in.")
    preview.append("Local search can copy pages below this link and their comments.")
    preview.append("After saving, you can choose whether to check all configured Confluence locations.")
    if kind == "register":
        category = _choose("Which kind of entry should pm-tools look for in this register?", [("Risks", "risk"), ("Decisions", "decision"),
                                              ("Architecture decisions", "adr")])

        def register_name(value):
            if any(row["name"].casefold() == value.casefold() for row in cfg.get("registers") or []):
                sys.exit("That register name already exists. Choose another.")
            return _plain(value)

        name = _correct("Name to show in reports (example Project risks)", register_name)
        entry = {"name": name, "type": category, "page_id": page_id, "space": space}
        entries = _read_service(cfg, "Checking access to register entries",
                                lambda: registers.list_entries(probe, entry, page_id))
        if not entries:
            preview.append("No visible entries. Check the parent page and permissions.")
        else:
            preview.append(f"Visible entries found during this check: {len(entries)}.")
        if scope:
            entry[scope] = code
        text = _list_block(text, "registers")
        updated, _, _ = setup.apply_register(text, entry)
        _check_append(text, updated, "registers", entry)
        label = {"risk": "risks", "decision": "decisions", "adr": "architecture decisions"}[category]
        return updated, preview + [f"Track {label} in {name}." + (" No visible entries." if not entries else "")]
    if scope:
        for field, value in (("confluence_space", space), ("confluence_page_id", page_id)):
            if row.get(field) == value:
                continue
            text, status = config_edit.set_entry_scalar(text, scope + "s", code, field, value)
            if status != "written":
                sys.exit("Cannot change an existing page or space. Nothing saved.")
    else:
        for field, value in (("space", space), ("team_page_id", page_id)):
            if block.get(field) == value:
                continue
            text, status = config_edit.set_scalar(text, "confluence", field, value)
            if status != "written":
                sys.exit("Cannot change an existing page or space. Nothing saved.")
    return text, preview


def _points(text, cfg):
    """Allow a verified field selection without guessing from another Jira site."""
    from commands import doctor
    current = cfg["jira"].get("story_points_field")
    if current:
        setup._explain("Story points are already connected. Nothing changed.",
                       "To check access, open guided Doctor and review Jira fields.")
        return
    setup._explain("Story points are your team's estimates of effort.",
                   "Open a Jira issue and find the estimate, for example Story points. This choice applies to all projects.",
                   "You can skip this if you do not use points or are unsure which field to choose.")
    fields = _read_service(cfg, "Looking for numeric story point fields in Jira",
                           lambda: sources.fetch_fields(cfg["jira"]))
    pattern = dict(doctor.FIELD_HINTS)["story_points_field"]
    candidates = [(field["name"], field["id"]) for field in fields
                  if pattern.search(field.get("name") or "")
                  and (field.get("schema") or {}).get("type") == "number"
                  and re.fullmatch("customfield_[0-9]+", field.get("id") or "")]
    names = [name.casefold() for name, _ in candidates]
    choices = [(name if names.count(name.casefold()) == 1 else f"{name} ({key})", key)
               for name, key in candidates]
    if not choices:
        setup._explain("No matching numeric field. Nothing saved. You can use Today without estimates.",
                       "If your team uses points, check the field name with them.")
        return
    field = choices[0][1] if len(choices) == 1 else _choose(
        "Choose the field your team uses. If unsure, press [Enter] to stop.", choices)
    updated, status = config_edit.set_jira_field_if_blank(text, "story_points_field", field)
    expected = yaml.safe_load(text)
    expected["jira"]["story_points_field"] = field
    if status != "written" or yaml.safe_load(updated) != expected:
        sys.exit("Cannot safely change the field. Nothing saved.")
    label = next(name for name, key in choices if key == field)
    return updated, [f"Read estimates from {label} across all configured Jira projects.",
                     "This does not change estimates in Jira."]


def _role(text, cfg, audience=False):
    from core import config_template as ct
    from commands.tasks import AUDIENCES
    setup._explain("Choose the default style for help and reports. This sends no reports.",
                   "For example, Leadership gives a decision summary. Your working role in the task menu stays the same.")
    role = (_choose("Who usually reads your updates?", [(v, k) for k, v in AUDIENCES.items()])
            if audience else _choose("Which style should pm-tools use? Current setting: " +
                                     AUDIENCES.get(cfg.get("role"), "automatic"), [
        ("Product management", "pm"), ("Business analysis", "analyst"),
        ("Development", "developer"), ("Service design", "service-designer"),
        ("Leadership report", "leadership"), ("Partner report", "partner")]))
    expected = dict(yaml.safe_load(text), role=role)
    updated = (ct.set_value(text, ("role",), role) if "role" in yaml.safe_load(text)
               else text.rstrip("\n") + "\nrole: " + role + "\n")
    if not updated or yaml.safe_load(updated) != expected:
        sys.exit("Cannot safely update this role. Nothing saved.")
    return updated, ["Default style for help and reports: " + AUDIENCES[role]]


def _more():
    from commands import maintenance
    options = [("Local AI for drafts or meaning-based search", "model"),
               ("Add or manage approved document folders", "folder"),
               ("Collect or verify one approved source for search", "verify"),
               ("Choose default help and report style", "role"),
               ("Review automatic knowledge refresh times", "timer"),
               ("Connect Jira story points", "points")]
    return maintenance.choose("Optional setup. Choose what to review.", options, by_name=True,
                              finish="finish setup. [B] returns to setup and [Q] cancels")


def _report(cfg, *args):
    from commands import assess, credentials, maintenance
    while True:
        resources.check(cfg["_config_path"], cfg["_revision"])
        try:
            maintenance.invoke(cfg, *args)
            return True
        except SystemExit as error:
            if error.code == 1:
                print("Check the incomplete result above before using it.")
                return False
            if not error.code:
                return True
            if isinstance(error.__context__, Exception):
                problem = credentials.advice(error.__context__)
            elif isinstance(error, assess.InventoryFailure):
                problem = "Jira inventory failed. Check access and the connection."
            else:
                raise
        except Exception as error:
            problem = credentials.advice(error)
        progress.finish()
        resources.check(cfg["_config_path"], cfg["_revision"])
        print(problem, "Report incomplete. Earlier settings are saved.")
        if not maintenance.consent("Retry this report? [Enter] returns to setup."):
            return False


def _assessment(cfg):
    from commands import maintenance
    project = cfg["jira"].get("project")
    scope = _safe(project) if project else "your configured projects"
    setup._explain("", f"Optional backlog assessment for {scope}",
                   "Read open Jira issues to find work worth reviewing, such as overdue issues.",
                   "Keep earlier reports and save a new one with issue details in this folder.",
                   f"  {os.path.normpath(os.path.expanduser(cfg['output']['directory']))}",
                   "Jira stays unchanged. You can skip this and still set up Today.")
    if maintenance.consent("Read Jira and save the assessment now?"):
        if _report(cfg, "assess", *(["--project=" + project] if project else [])):
            setup._explain("Report saved. Use it to discuss any flagged issues with your team.")
    else:
        setup._explain("Assessment skipped. To run it later, press [A] in setup.")


def _refine(args, path, original, kind=None, *, onboarding=False):
    first = True
    while True:
        saved = _step(args, path, original, kind, onboarding, first=first)
        first = False
        if not isinstance(saved, bytes):
            return
        original = saved
        kind = None
        onboarding = False


def _step(args, path, original, kind, onboarding, *, first=True):
    from commands import credentials, maintenance
    if args.yes or not setup._tty() or (args.project_url and not onboarding and kind is None):
        sys.exit("Settings already exist. Run pm setup --guided interactively to add a scope.")
    resources.editable(path)
    services = config.STATUS if kind == "wiki" else ("jira",)
    if kind in ("page", "register"):
        services = ("jira", "confluence")
    cfg = credentials.load(path, expected=hashlib.sha256(original).hexdigest(), services=services)
    if cfg is None:
        return
    original = path.read_bytes()
    if cfg["_revision"] != hashlib.sha256(original).hexdigest():
        sys.exit("Settings changed. Reopen guided setup before continuing.")
    if not (cfg.get("jira") or {}).get("base_url"):
        sys.exit("Set up Jira before adding a scope. Nothing saved.")
    if kind is not None:
        return _dispatch(args, path, original, cfg, kind, selecting=False)

    optional = False
    brief = first and not cfg["workstreams"] and not cfg.get("products")
    while True:
        resources.check(path, cfg["_revision"])
        if not optional:
            kind = _setup_menu(cfg, brief)
            brief = False
            optional = kind == "more"
        if optional:
            try:
                kind = _more()
            except maintenance.Back as stop:
                if stop.args != ("back",):
                    raise
                optional = False
                continue
        try:
            return _dispatch(args, path, original, cfg, kind, selecting=True)
        except maintenance.Back as stop:
            if stop.args != ("back",):
                raise
            setup._explain("Back to optional setup." if optional else "Back to setup.")


def _setup_menu(cfg, brief):
    from commands import maintenance
    from core import knowledge_sources
    projects = ", ".join(knowledge_sources.projects(cfg)) or "saved queries"
    products = cfg.get("products") or []
    streams = cfg["workstreams"]
    setup._explain("", f"Jira scope: {projects}",
                   f"Saved here  {len(products)} product{'s' if len(products) != 1 else ''}"
                   f" and {len(streams)} workstream{'s' if len(streams) != 1 else ''}")
    if products:
        recent = ", ".join(f"{p['name']} ({p['abbrev']})" for p in products[-3:])
        setup._explain(("Last three products  " if len(products) > 3 else "Products  ") + recent)
    if not streams:
        setup._explain("A workstream groups Jira issues for Today. Products are optional.")
    else:
        setup._explain("Choose 9 to open Today or 5 to check which issues match your workstreams.")
    title = "What would you like to do next?" if streams else "For a daily list, start with 1."
    return maintenance.choose(title, [
        ("Add a workstream for Today", "workstream"), ("Add a product for reporting", "product"),
        ("Connect a Confluence page or folder", "page"), ("Add a decision or risk register", "register"),
        ("Check workstream membership against Jira", "membership"),
        ("More options for folders, search, AI, reports, schedules and estimates", "more"),
        ("Choose your usual working role for the task menu", "working"),
        ("Assess the project and save a report", "assessment"),
        ("Open Today", "today")], sign_in=True, continuous=True, shortcuts={"a": "assessment"},
        finish="finish setup and keep your saved settings",
        overview=("  [A] Assess the whole project and save a report",
                  "  [M] All setup tasks, including products and documents") if brief else None)


def _dispatch(args, path, original, cfg, kind, *, selecting):
    from commands import credentials, maintenance
    from core import knowledge_sources
    if kind == "today" and not cfg["workstreams"]:
        setup._explain("Today needs a workstream. Choose the issues to follow now. Jira stays unchanged.")
        kind = "workstream"
    resources.check(path, cfg["_revision"])
    if selecting and kind in ("product", "workstream", "page", "register", "model", "role", "points", "wiki"):
        saved = maintenance.invoke(cfg, "setup", "--change", kind)
        if kind == "workstream" and saved and credentials.private():
            current = credentials.load(path, expected=hashlib.sha256(saved).hexdigest(),
                                       resume_read=True, services=("jira",))
            if current is None or _today(current) is not False:
                return
        return saved if credentials.private() else None
    text = original.decode("utf-8")
    if kind == "wiki":
        from commands import wiki_setup
        return wiki_setup.manage(cfg)
    if kind == "assessment":
        _assessment(cfg)
        return original
    if kind == "today":
        if _today(cfg) is False:
            return original
        return
    if kind == "working":
        setup._explain("Your role puts relevant tasks first. It leaves your report audience unchanged.")
        return maintenance.invoke(cfg, "role", "--usual")
    if kind == "membership":
        if not cfg["workstreams"]:
            setup._explain("There are no saved workstreams to check yet.",
                           "Choose Add a workstream to group Jira issues for Today.")
            return original
        setup._explain("This reads Jira to check your saved rules. It makes no edits.",
                       "Compare the counts with your Jira project. A number after ~ is an estimate.")
        return maintenance.invoke(cfg, "workstreams", "check")
    entry = verified_env = None
    if kind == "workstream":
        return _save_workstream(path, original, args, cfg)
    if kind == "product":
        return _save_product(path, original, args, cfg)
    if kind in ("role", "audience"):
        updated, preview = _role(text, cfg, kind == "audience")
    elif kind == "points":
        result = _points(text, cfg)
        if not result:
            return
        updated, preview = result
    elif kind in ("page", "register"):
        updated, preview = _documentation(text, cfg, kind)
        if not (cfg.get("confluence") or {}).get("base_url"):
            from core import vault
            location = ("confluence", "api_token")
            ref = yaml.safe_load(updated)["confluence"]["api_token"]
            variable = credentials.REFERENCE.fullmatch(ref)
            if variable:
                verified_env = (variable[1], cfg["jira"]["api_token"])
            elif vault.REFERENCE.fullmatch(ref):
                entry = (location, cfg["jira"]["api_token"])
                preview.append("Keep a separate Confluence entry in the operating system credential store.")
            else:
                sys.exit("Cannot safely reuse this sign-in. Nothing saved.")
    elif kind == "model":
        text = text.replace("\r\n", "\n")
        updated = setup._discover_models(text, True, guided=True, path=path)
        if updated == text:
            setup._explain("Local AI settings unchanged.")
            return
        from core import vault
        vault.check_edit(yaml.safe_load(text), yaml.safe_load(updated))
        config.parse_config(updated.encode(), path, services=("jira", "model"))
        resources.save_settings(path, updated, text, expected=cfg["_revision"])
        print("Model settings saved.")
        return
    elif kind == "verify":
        sources = [(maintenance.source_name(s), s) for s in knowledge_sources.configured(cfg)]
        source = sources[0][1] if len(sources) == 1 else maintenance.choose(
            "Which source do you want to check for local search?", sources)
        resources.check(path, cfg["_revision"])
        return maintenance.finish_check(maintenance.verify(cfg, source))
    else:
        return maintenance.action(cfg, kind, [], {})
    decision = {
        "role": "Save this default style?",
        "audience": "Save this default audience for reports?",
        "points": "Use this field for estimates across all configured Jira projects?",
        "page": "Save this Confluence connection and document location?",
        "register": "Save this Confluence connection and register?",
    }[kind]
    if _save(path, original, updated, args, preview, verified_env=verified_env, entry=entry, decision=decision):
        if kind in ("page", "register"):
            setup._explain("Location saved. No scan started.", preview[-1] if kind == "register" else preview[0])
            maintenance.after_save(cfg, hashlib.sha256(updated.encode()).hexdigest(), "confluence")
        else:
            setup._explain("Settings saved.", preview[-1] if kind in ("role", "audience") else preview[0])


def _today(cfg):
    from commands import maintenance
    setup._explain("Today reads current work for all configured workstreams.",
                   "It can include Confluence registers and a summary of your private inbox.",
                   "Opening Today replaces your saved daily list. Jira issues and inbox notes stay unchanged.")
    if maintenance.consent("Read Jira and replace the daily list now?"):
        return _report(cfg, "today", "--plain")
    setup._explain("Today was skipped. Your saved workstreams are ready for the next visit. Choose Open Today in setup.")


def _perspective(path, original, args):
    """Compatibility spelling for the usual working role."""
    from commands import maintenance
    cfg = config.parse_config(original, path, local=True)
    return maintenance.invoke(cfg, "role", args.save_view, "--usual", *(["--yes"] if args.yes else []))


def run(args, dest):
    from commands import maintenance
    if args.section or args.review or args.all:
        sys.exit("Run guided setup separately from section or review commands.")
    path = Path(dest).absolute()
    try:
        if path.is_symlink():
            sys.exit("Use --path with the original settings file instead of a link.")
        original = _read(path)
        template = Path(migrations.bundled_template_path())
        if path.resolve() == template.resolve():
            sys.exit("Choose a personal path. The bundled template cannot be edited.")
        # A Windows copy from pm init may use CRLF even when the wheel ships LF.
        # Compare only for recognition. Atomic save still checks the original bytes.
        if original is not None and not migrations.is_starter(original):
            if getattr(args, "save_view", None):
                return _perspective(path, original, args)
            existing = yaml.safe_load(original)
            if not (isinstance(existing, dict) and existing.get("local_only") is True
                    and "jira" not in existing and not existing.get("workstreams")):
                if getattr(args, "change", None):
                    return _step(args, path, original, args.change, False)
                return _refine(args, path, original)
        if getattr(args, "save_view", None):
            sys.exit("Connect a project before saving a perspective.")
        saved = _start(args, path, original)
        if saved and not getattr(args, "connect_only", False) and not getattr(args, "section_only", False) and setup._tty() and sys.stdout.isatty() and not args.yes:
            args.project_url = None
            return _refine(args, path, saved, onboarding=True)
        if saved and not getattr(args, "journey", False):
            from core.next_steps import suggest
            suggest({"_config_path": str(path), "learn_commands": yaml.safe_load(saved).get("learn_commands", True)},
                    "Assess Jira separately and save a local report", "assess")
    except maintenance.Back as stop:
        if getattr(args, "journey", False) and stop.args == ("back",):
            raise
        if stop.args == ("leave",):
            setup._explain("Setup closed. Your saved settings are still available.")
        elif stop.args == ("back",):
            setup._explain("Setup closed. Earlier saves are safe.")
        elif not stop.args:
            setup._explain("Cancelled this step. No further changes made.",
                           "Earlier saves are safe. Reopen setup to continue.")
            if getattr(args, "change", None) == "workstream":
                setup._explain("Choose Add a workstream when you return. You can reuse your saved products.")
    except (EOFError, KeyboardInterrupt):
        if path.exists():
            sys.exit("Setup stopped. Earlier approved settings remain available.")
        sys.exit("Setup stopped. No settings saved.")
    except diagnostics.InputError as error:
        sys.exit(str(error))
    except ValueError:
        sys.exit("Cannot add that setting. Check for a duplicate short name or invalid value. Nothing saved.")
    except (OSError, yaml.YAMLError):
        sys.exit("Cannot read or save settings. Check the file and folder permissions.")
