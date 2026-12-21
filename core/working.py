"""Working roles affect orientation only. Dates use the user's local calendar."""
import datetime as dt
import re
from typing import NamedTuple

NAMES = {"pm": "Product Manager", "analyst": "Business Analyst", "scrum-master": "Scrum Master",
         "developer": "Developer", "service-designer": "Service Designer", "mixed": "General"}
ALIASES = {"product-manager": "pm", "business-analyst": "analyst", "general": "mixed",
           "general-or-mixed": "mixed", "ba": "analyst", "sm": "scrum-master"}


def normalize(value):
    key = "-".join(str(value).casefold().replace("-", " ").split())
    return ALIASES.get(key, key)


def date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError
    return dt.date.fromisoformat(value)


class Role(NamedTuple):
    usual: str
    effective: str
    cover: str = ""
    start: object = None
    end: object = None
    active: bool = False

    def reminder(self, cfg=None):
        if not self.cover:
            return ""
        when = f"through {self.end}" if self.end else "with no end date"
        label = "Acting as" if self.active else "Scheduled as"
        from core.next_steps import command
        route = command(cfg or {}, "role back")
        end = "Return or cancel with " + route if route else "Use pm role back in this profile and folder."
        if cfg and cfg.get("learn_commands") is False:
            end = "To end coverage early, choose your working role in settings."
        return (f"{label} {NAMES[self.cover]} from {self.start} {when}.\n"
                f"Usual role: {NAMES[self.usual]}. {end}")


def resolve(cfg, override=None, today=None):
    today = today or dt.date.today()
    usual = normalize(cfg.get("perspective"))
    if usual not in NAMES:
        usual = "mixed"
    selected = normalize(override) if override else None
    value = cfg.get("acting_role")
    if value and value != "none":
        role, first, last = value.split()
        start = date(first)
        end = date(last) if last != "open" else None
        if role not in NAMES or (end and end < start):
            raise ValueError("Invalid acting role or dates.")
        if not end or today <= end:
            active = start <= today
            return Role(usual, selected or (role if active else usual), role, start, end, active)
    return Role(usual, selected or usual)
