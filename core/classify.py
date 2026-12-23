"""Strict DETERMINISTIC vs INTERACTIVE classification for demo actions."""
from __future__ import annotations

import re

HARNESS_RULE = (
    "A harness-driven action is DETERMINISTIC only when it is config-only or API-driven, "
    "executable end to end with no human intervention, and neither its input nor its output "
    "is meant for human eyes."
)
HUMAN_RULE = "A human-driven action is INTERACTIVE."
UI_RULE = "Any UI interaction is INTERACTIVE, even when a backend check is automatable."
GRAY_RULE = "Any gray area between DETERMINISTIC and INTERACTIVE is INTERACTIVE."
EYES_RULE = (
    "Any step whose input or output is meant for human eyes, including a status badge, "
    "a rendered refusal message, or a console display, is INTERACTIVE."
)
CLASSIFICATION_RULES = (HARNESS_RULE, HUMAN_RULE, UI_RULE, GRAY_RULE, EYES_RULE)

HARNESS_SURFACES = {"api", "config"}
UI_SURFACES = {"ui", "display"}
EYES_SURFACES = {"badge", "console", "message", "display"}
KNOWN_SURFACES = HARNESS_SURFACES | UI_SURFACES | EYES_SURFACES

_EYES_TEXT = re.compile(
    r"status badge|\bbadge\b|\brendered\b|refusal message|"
    r"\bconsole\s+(?:display|output|view|screen|ui|switcher)\b|\bbrowser\s+console\b|"
    r"\bopen\s+the\b[^\n]{0,40}\b(?:console|page|app|ui|screen|view|dashboard|browser|portal)\b|"
    r"\b(?:is|are)\s+shown\b|\bdisplayed\s+(?:on|in)\b|\bvisible\s+(?:on|in)\b|"
    r"\bon screen\b|\bclick\b|\bbutton\b|human eyes|\bfor a person\b|\ba person\b",
    re.IGNORECASE,
)


# Human-judgment cues. An action whose summary asks a person to judge, review, or decide
# something is a gray area at best, so it is INTERACTIVE even when its labels say harness-driven.
_JUDGMENT_TEXT = re.compile(
    r"\blooks\b|\blook(?:s|ed|ing)?\s+(?:right|correct|good|ok|okay|fine|proper)\b|"
    r"\breview(?:s|ed|ing)?\b|\bdecid(?:e|es|ed|ing)\b|\bapprovers?\b|\bhuman judgment\b|\bjudg(?:e|es|ed|ing)\b",
    re.IGNORECASE,
)

# Ambiguous nouns. "form" can mean an HTML form a person fills in, or a request payload
# ("POST a form payload"). On its own it does not force INTERACTIVE; when the labels say the
# action is harness-driven API/config work, it is reported as a warning instead.
_AMBIGUOUS_TEXT = re.compile(r"\bforms?\b", re.IGNORECASE)


def _add(rules: list[str], rule: str) -> None:
    if rule not in rules:
        rules.append(rule)


def classify_action(action: object) -> tuple[str, list[str]]:
    """Return (DETERMINISTIC|INTERACTIVE, rules that forced INTERACTIVE).

    The tie-breaker is strict: a missing driver, surface, intervention, or summary, an unknown
    surface, or ambiguous=true is a gray area and classifies as INTERACTIVE.
    """
    rules: list[str] = []
    if not isinstance(action, dict):
        return "INTERACTIVE", [GRAY_RULE]
    driver = action.get("driver")
    surfaces = action.get("surfaces")
    intervention = action.get("intervention", None)
    summary = action.get("summary") if isinstance(action.get("summary"), str) else ""

    if driver == "human-driven" or intervention == "person":
        _add(rules, HUMAN_RULE)
    if driver not in ("harness-driven", "human-driven"):
        _add(rules, GRAY_RULE)
    if action.get("ambiguous") is True:
        _add(rules, GRAY_RULE)
    if action.get("human_eyes") is True:
        _add(rules, EYES_RULE)
    if not isinstance(surfaces, list) or not surfaces:
        _add(rules, GRAY_RULE)
        surfaces = []
    else:
        if any(s not in KNOWN_SURFACES for s in surfaces):
            _add(rules, GRAY_RULE)
        if any(s in UI_SURFACES for s in surfaces):
            _add(rules, UI_RULE)
        if any(s in EYES_SURFACES for s in surfaces):
            _add(rules, EYES_RULE)
    if _EYES_TEXT.search(summary):
        _add(rules, EYES_RULE)
    if _JUDGMENT_TEXT.search(summary):
        _add(rules, GRAY_RULE)
    if intervention not in ("none", "person"):
        _add(rules, GRAY_RULE)
    if len(summary.strip()) < 10:
        _add(rules, GRAY_RULE)
    if rules:
        return "INTERACTIVE", rules
    if not set(surfaces) <= HARNESS_SURFACES:
        return "INTERACTIVE", [GRAY_RULE]
    return "DETERMINISTIC", []


def demo_execution(actions: object) -> tuple[str, list[str]]:
    """Return (DETERMINISTIC|INTERACTIVE, combined triggering rules) for a demo's actions.

    A demo is DETERMINISTIC only when every action is DETERMINISTIC. Empty or invalid actions
    are treated as a gray area (INTERACTIVE).
    """
    if not isinstance(actions, list) or not actions:
        return "INTERACTIVE", [GRAY_RULE]
    all_rules: list[str] = []
    classes: list[str] = []
    for action in actions:
        cls, rules = classify_action(action)
        classes.append(cls)
        for r in rules:
            _add(all_rules, r)
    if classes and all(c == "DETERMINISTIC" for c in classes):
        return "DETERMINISTIC", []
    return "INTERACTIVE", all_rules or [GRAY_RULE]


def _explicit_harness_labels(action: dict) -> bool:
    """True when the labels explicitly say harness-driven, API/config only, no intervention."""
    surfaces = action.get("surfaces")
    return (
        action.get("driver") == "harness-driven"
        and action.get("intervention") == "none"
        and isinstance(surfaces, list)
        and bool(surfaces)
        and set(surfaces) <= HARNESS_SURFACES
        and action.get("ambiguous") is not True
        and action.get("human_eyes") is not True
    )


def action_warnings(action: object) -> list[str]:
    """Advisory warnings about an action's summary that do not change its classification.

    An ambiguous keyword such as "form" in a summary whose labels explicitly say
    harness-driven, API/config, no intervention is reported here instead of forcing INTERACTIVE.
    """
    if not isinstance(action, dict) or not _explicit_harness_labels(action):
        return []
    summary = action.get("summary") if isinstance(action.get("summary"), str) else ""
    found = sorted({m.group(0).lower() for m in _AMBIGUOUS_TEXT.finditer(summary)})
    if not found:
        return []
    words = ", ".join(repr(w) for w in found)
    return [
        f"summary contains {words}, which can mean a UI form a person fills in; the labels say "
        "harness-driven API/config with no intervention. Confirm no person interacts with a form, "
        "or set human_eyes/ambiguous to true"
    ]


def demo_warnings(demo: object) -> list[str]:
    """Advisory classification warnings for every action of a demo."""
    if not isinstance(demo, dict) or not isinstance(demo.get("actions"), list):
        return []
    out: list[str] = []
    label = demo.get("demo")
    for action in demo["actions"]:
        for w in action_warnings(action):
            aid = action.get("id") if isinstance(action, dict) else None
            out.append(f"demo {label} action {aid}: {w}")
    return out
