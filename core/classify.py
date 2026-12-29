"""USER_FACING vs SYSTEM classification for demo actions.

The deciding question is whether someone using the product normally would see or experience
the result. Who drives the check, and whether a person takes part in it, does not matter.
"""
from __future__ import annotations

import re

USER_FACING = "USER_FACING"
SYSTEM = "SYSTEM"
EXECUTION_KINDS = (USER_FACING, SYSTEM)

# Values written by maps made before v0.7.0. They are still accepted and shown with the new labels.
LEGACY_EXECUTION = {"INTERACTIVE": USER_FACING, "DETERMINISTIC": SYSTEM}
LEGACY_ACTION_FIELDS = ("driver", "surfaces", "intervention", "ambiguous", "human_eyes")

EXECUTION_LABELS = {USER_FACING: "User-facing", SYSTEM: "System"}

USER_FACING_DEFINITION = (
    "Someone using the product normally would see or experience this result."
)
SYSTEM_DEFINITION = (
    "This result happens behind the scenes; people using the product normally do not see it."
)
NO_PAUSE_NOTE = "Both kinds can be checked automatically, and neither label makes work wait for a person."

USER_FACING_RULE = (
    "Someone using the product normally would see or experience this result (user_facing: true)."
)
SYSTEM_RULE = (
    "The result happens behind the scenes and is not seen or experienced in normal use of the product "
    "(user_facing: false)."
)
DEMO_RULE = "A demo is USER_FACING when any of its actions is USER_FACING; otherwise it is SYSTEM."
LEGACY_RULE = (
    "Recorded with the pre-v0.7.0 classification fields; set user_facing on this action to state it explicitly."
)
CLASSIFICATION_RULES = (USER_FACING_RULE, SYSTEM_RULE, DEMO_RULE)


def normalize_execution(value: object) -> str | None:
    """Map a new or legacy execution value to USER_FACING or SYSTEM, or None when unknown."""
    if not isinstance(value, str):
        return None
    if value in EXECUTION_KINDS:
        return value
    return LEGACY_EXECUTION.get(value)


def execution_label(value: object) -> str:
    """Plain display label for an execution value."""
    kind = normalize_execution(value)
    return EXECUTION_LABELS[kind] if kind else ""


def is_legacy_action(action: object) -> bool:
    """True when an action has no user_facing field and relies on the pre-v0.7.0 fields."""
    return (
        isinstance(action, dict)
        and "user_facing" not in action
        and any(k in action for k in LEGACY_ACTION_FIELDS)
    )


# --- Pre-v0.7.0 rules, kept only so existing maps keep the classification they were saved with. ---
HARNESS_RULE = SYSTEM_RULE
HUMAN_RULE = UI_RULE = GRAY_RULE = EYES_RULE = LEGACY_RULE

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


def _legacy_classify(action: object) -> tuple[str, list[str]]:
    """Legacy classification used only for actions saved before v0.7.0.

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



def legacy_classify_action(action: object) -> str:
    """Return the new name for the classification a pre-v0.7.0 action was saved with."""
    return LEGACY_EXECUTION[_legacy_classify(action)[0]]


# --- Fallback inference for an unlabeled summary (classify --summary without --user-facing). ---
_DIAGNOSTIC_TEXT = re.compile(
    r"\bsql\b|\b(?:browser|developer|dev)\s+console\b|\bdevtools\b|\bquer(?:y|ies)\b|\blogs?\b|\blog\s+(?:output|entr\w+|lines?)\b|\bunit\s+tests?\b|"
    r"\btest\s+(?:output|suite|results?)\b|\btests?\s+pass\b|\bexit\s+code\b|\bdatabase\b|\bschema\b|"
    r"\bpayload\b|\bform[\s-]?(?:data|encoded|payload)\b|\bhttp\b|\bapi\b|\bconfig(?:uration)?\b",
    re.IGNORECASE,
)
_USER_TEXT = re.compile(
    r"\bscreens?\b|\bpages?\b|\bforms?\b|\bbuttons?\b|\bdashboard\b|\bportal\b|\bbrowser\b|\bui\b|"
    r"\bweb\s*app\b|\bmobile\b|\bmenus?\b|\bmodal\b|\bdialog\b|\bbadges?\b|\bbanners?\b|\bcharts?\b|"
    r"\be-?mails?\b|\bnotifications?\b|\bsms\b|\btext\s+message\b|\baudio\b|\bvoice\b|\bspoken\b|"
    r"\bsound\b|\bvideo\b|\binbox\b|\bon\s+screen\b|\bvisible\b|\bdisplayed\b|\bshows?\s+up\b|"
    r"\bappears?\s+(?:on|in)\b|\b(?:is|are)\s+shown\b|\bopen\s+the\s+console\b|\bcommand[\s-]line\b|\bterminal\b",
    re.IGNORECASE,
)
_STRONG_USER_TEXT = re.compile(
    r"\bon\s+(?:a|the|an)\s+(?:[\w-]+\s+){0,2}(?:screen|page|form|dashboard|portal)\b|"
    r"\bin\s+(?:a|the)\s+(?:browser|ui|app)\b|\bon\s+screen\b|\bform\s+field\b|"
    r"\b(?:receives?|gets?|sees?|hears?)\s+(?:a|an|the)\s+(?:[\w-]+\s+){0,2}(?:e-?mail|notification|message|alert)\b",
    re.IGNORECASE,
)
_USER_SURFACES = {"ui", "display", "badge", "message"}


def infer_user_facing(summary: object, surfaces: object = None) -> bool:
    """Guess from a summary whether the result is user-facing. Judgment words are ignored."""
    text = summary if isinstance(summary, str) else ""
    if isinstance(surfaces, list) and any(isinstance(s, str) and s in _USER_SURFACES for s in surfaces):
        return True
    if _STRONG_USER_TEXT.search(text):
        return True
    if _DIAGNOSTIC_TEXT.search(text):
        return False
    return bool(_USER_TEXT.search(text))


def _add(rules: list[str], rule: str) -> None:
    if rule not in rules:
        rules.append(rule)


def classify_action(action: object) -> tuple[str, list[str]]:
    """Return (USER_FACING|SYSTEM, rules that made it USER_FACING).

    The explicit user_facing boolean decides. driver, intervention, human_eyes and ambiguous never
    override it. An action saved with only the pre-v0.7.0 fields keeps its recorded classification.
    An action with neither is inferred from what its summary describes.
    """
    if not isinstance(action, dict):
        return SYSTEM, []
    if isinstance(action.get("user_facing"), bool):
        return (USER_FACING, [USER_FACING_RULE]) if action["user_facing"] else (SYSTEM, [])
    if is_legacy_action(action) and "execution" in action:
        kind = legacy_classify_action(action)
        return (kind, [LEGACY_RULE]) if kind == USER_FACING else (kind, [])
    if infer_user_facing(action.get("summary"), action.get("surfaces")):
        return USER_FACING, [USER_FACING_RULE]
    return SYSTEM, []


def demo_execution(actions: object) -> tuple[str, list[str]]:
    """Return (USER_FACING|SYSTEM, combined reasons) for a demo's actions.

    A demo is USER_FACING when any of its actions is USER_FACING.
    """
    if not isinstance(actions, list) or not actions:
        return SYSTEM, []
    all_rules: list[str] = []
    user_facing = False
    for action in actions:
        cls, rules = classify_action(action)
        if cls == USER_FACING:
            user_facing = True
            for r in rules:
                _add(all_rules, r)
    if user_facing:
        return USER_FACING, all_rules
    return SYSTEM, []


def user_sees_of(actions: object) -> list[str]:
    """What a person can see or experience in a USER_FACING demo, one entry per USER_FACING action."""
    out: list[str] = []
    for action in actions if isinstance(actions, list) else []:
        if isinstance(action, dict) and classify_action(action)[0] == USER_FACING:
            seen = action.get("user_sees")
            text = seen if isinstance(seen, str) and seen.strip() else action.get("summary")
            if isinstance(text, str) and text.strip():
                out.append(text.strip())
    return out


def action_warnings(action: object) -> list[str]:
    """Advisory warnings about an action's classification that do not change it."""
    if not isinstance(action, dict):
        return []
    summary = action.get("summary") if isinstance(action.get("summary"), str) else ""
    if action.get("user_facing") is False and _STRONG_USER_TEXT.search(summary) and not _DIAGNOSTIC_TEXT.search(summary):
        return [
            "user_facing is false, but the summary describes something on a screen or sent to a person. "
            "If someone using the product normally would see or experience this result, set user_facing to true"
        ]
    return []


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
