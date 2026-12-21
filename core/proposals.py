"""Compare saved proposals with fresh, complete Jira reads before sending."""
import sys

from core import artifacts, resources


def fresh(cfg):
    jira = dict(cfg["jira"], _require_complete_keys=True, _report_limits=set())
    jira.pop("_fetch_cache", None)
    streams = [{k: v for k, v in ws.items() if not k.startswith("_resolved_")}
               for ws in cfg["_workstreams"]]
    return dict(cfg, jira=jira, _workstreams=streams)


def check(cfg):
    if cfg["jira"].get("_report_limits"):
        sys.exit("Incomplete Jira search. Verify scope and access before trying again.")
    if cfg.get("_revision"):
        resources.check(cfg["_config_path"], cfg["_revision"])
        if cfg.get("_proposal_revision"):
            from core import config
            current = config.load_config(cfg["_config_path"], services=cfg.get("_credential_services"))
            if current["_proposal_revision"] != cfg["_proposal_revision"]:
                sys.exit("Settings or credentials changed. Reopen this task.")


def identity(cfg):
    return artifacts.digest([artifacts.binding(cfg, cfg["_workstreams"]),
                             cfg["jira"].get("api_token")])
