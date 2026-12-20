"""Exercise installed readers in check_install's disposable account only."""
import datetime
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import Mock, patch

from commands import changes, schedule, today
from core import audience, config, knowledge, paths, private_context, state, writes


def seed(cfg):
    # Use the actual collector and its eligibility boundary, with synthetic Jira.
    def reply(method, url, **kwargs):
        if method == "POST":
            data = {"issues": [{"id": "1", "key": "APP-1", "fields": {
                "project": {"key": "APP"}, "summary": "Routing decision",
                "status": {"name": "Open", "statusCategory": {"key": "new"}},
                "labels": [], "updated": "2026-01-01"}}], "isLast": True}
        elif url.endswith("/comment"):
            data = {"comments": [], "total": 0}
        else:
            assert url.endswith("/changelog")
            data = {"values": [], "isLast": True}
        result = Mock()
        result.json.return_value = data
        return result

    with patch("core.sources.send", side_effect=reply), patch("core.sources.fetch_jira_keys", return_value=["APP-1"]), \
            knowledge.connect(cfg) as db:
        assert knowledge.sync(db, cfg, "jira")["status"] == "complete"
    path = paths.today_path(cfg)
    today._reserve_numbers(path, [{} for _ in range(26)])
    action = {"key": "APP-1", "summary": "Routing",
              "preview": writes.action_update_issue("APP-1", {"labels": ["routing"]}, "review")}
    today._reserve_numbers(path, [action])
    today.save_actions(path, dict(jira_site=cfg["jira"]["base_url"], generated_at=knowledge.now(),
                                  date=datetime.date.today().isoformat(), actions=[action]))
    state.save_state(paths.changes_path(cfg), {"_through": "2025-01-01"})
    state.save_state(changes._checkpoint(cfg)[0], changes._memory({"sprint_keys": {"RT": ["APP-1"]}}, {}))
    for who in ("pm", "partner"):
        items = [dict(uid="APP-1", title="Routing", watch=who)]
        state.save_state(audience.state_path(cfg, who, None), {"RT": dict(
            state.snapshot_items(items), _ran_at=knowledge.now())})
    schedule._save(cfg, {"jobs": [dict(name="today", kind="weekdays", time="08:00", args=[],
                                      command="today", days=["mon", "tue", "wed", "thu", "fri"],
                                      config=os.environ["PM_CONFIG"])]})


def verify(cfg):
    assert cfg["jira"]["api_token"] == os.environ["APP_TOKEN"]
    assert cfg["custom"] == 17 and cfg["role"] == "partner"
    assert any(name == "routing" and kind == "question" for _, name, kind in private_context.catalogue(cfg))
    saved = private_context.load(cfg, "routing", "question")
    assert saved["references"] and saved["scope"]["workstream"] == "RT"
    with knowledge.connect(cfg) as db:
        assert knowledge.status(db, cfg, ["jira"])["jira"]["status"] == "complete"
        other = dict(cfg, jira=dict(cfg["jira"], api_token="different"))
        assert knowledge.status(db, other, ["jira"])["jira"]["status"] == "settings changed"
    path = paths.today_path(cfg)
    assert today.load_actions(path)["actions"][0]["key"] == "APP-1"
    # Allocate on a copy so a check never consumes the live next number.
    with tempfile.TemporaryDirectory() as tmp:
        copy = str(Path(tmp, "today.json"))
        shutil.copyfile(path + ".numbers", copy + ".numbers")
        actions = [{}]
        today._reserve_numbers(copy, actions)
        assert actions == [{"n": 28}]
    checkpoint, memory = changes._checkpoint(cfg)
    assert checkpoint != paths.changes_path(cfg) and memory["_sprint_keys"]["RT"] == ["APP-1"]
    assert state.load_checkpoint(paths.changes_path(cfg))["_through"] == "2025-01-01"
    for who in ("pm", "partner"):
        report = Path(audience.state_path(cfg, who, None))
        assert report.parent == Path.home() / ".pm-tools" / "out"
        previous = state.load_checkpoint(report)["RT"]
        new, changed, dropped = state.compute_changes(previous, [dict(uid="APP-1", watch="next")])
        assert not new and not dropped and changed[0][1] == who and previous["_ran_at"]
    job, = schedule._store(cfg)["jobs"]
    assert job["config"] == os.environ["PM_CONFIG"] and job["command"] == "today"


if __name__ == "__main__":
    assert sys.flags.isolated and Path(os.environ["PIPX_HOME"]).parent == Path.cwd() == Path.home()
    assert Path(sys.prefix).resolve() == (Path.cwd() / "pipx/venvs/pm-tools").resolve()
    profile = Path(os.environ["PM_CONFIG"])
    assert profile == Path.home() / ".pm-tools/selected profile.yaml"
    settings = config.load_config(str(profile))
    settings["_workstreams"] = settings["workstreams"][:1]
    if sys.argv[1] == "seed":
        seed(settings)
    else:
        verify(settings)
