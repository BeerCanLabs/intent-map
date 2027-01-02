"""Full structural, DAG, front-loaded phase, classification, and outcome validator."""
from __future__ import annotations

import json
from datetime import date, datetime
import re

from urllib.parse import urlsplit

from .classify import SYSTEM_RULE, classify_action, demo_execution, demo_warnings, is_legacy_action, normalize_execution
from .convert import v1_to_v3, v2_to_v3
from .derive import longest_chain_depths
from .handoff import HANDOFF_MARKER, check_contract_detail, check_handoff, is_marked
from .independence import check_independence
from .outputs import check_demo_output, check_demo_test_cases, check_output_home
from .titles import check_title

_SLUG = re.compile(r"\A[a-z][a-z0-9-]{0,48}\Z")
_STORY = re.compile(r"\A(#[0-9]+|[A-Z][A-Z0-9]*-[0-9]+|[A-Z][A-Z0-9]*[0-9]+(?:\.[0-9]+)*)\Z")
_NO_USER_FACING = re.compile(r"no\s+(user|client)[\s-]*facing\s+(change|outcome|value)", re.IGNORECASE)

_V3_KEYS = {
    "kind", "template", "version", "epic", "approval", "stories",
    "lanes", "phases", "demos", "edges", "shared_contract", "closure", "upfront_decisions",
    "handoff", "defined_terms", "edge_cases", "cold_read", "output_home",
}
_EPIC_KEYS = {"id", "title", "outcome", "number", "repo", "initiative_ref"}
_DEMO_KEYS = {
    "id", "demo", "name", "lane_id", "phase", "value_statement", "demo_line",
    "observable", "sample_output", "acceptance_criteria", "status", "status_tone",
    "stories", "actions", "human_steps", "completed", "progress", "sign_off",
    "independent_because", "output", "test_cases",
}
_HUMAN_STEP_KEYS = {"id", "kind", "when", "summary", "reason", "owner", "skippable", "risk_acknowledged", "expected_input", "depends_on"}
_PROGRESS_KEYS = {"state", "waiting_on", "reason", "since"}
_PROGRESS_STATES = ("in_progress", "waiting")
_SIGN_OFF_KEYS = {"by", "on_behalf_of", "at", "note"}
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ISO_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?$")


def is_valid_iso_date_or_datetime(value: object) -> bool:
    """Return True if value is a valid ISO 8601 calendar date (YYYY-MM-DD) or date-time string."""
    if not isinstance(value, str):
        return False
    s = value.strip()
    if not s or s != value:
        return False
    if _ISO_DATE_RE.match(s):
        try:
            date.fromisoformat(s)
            return True
        except ValueError:
            return False
    if _ISO_DATETIME_RE.match(s):
        try:
            datetime.fromisoformat(s.replace("Z", "+00:00"))
            return True
        except ValueError:
            return False
    return False
_HUMAN_STEP_KINDS = ("approval", "decision", "manual-action", "acceptance")
_HUMAN_STEP_WHENS = ("before", "if-needed")
_UPFRONT_KEYS = {"id", "question", "why_needed", "options", "owner", "status", "answer", "code", "applies_to", "expected_input"}
_UPFRONT_STATUSES = ("open", "answered")


def upfront_decision_status(item: dict) -> str:
    """Status of an upfront decision; omitted status means 'open'."""
    return "answered" if item.get("status") == "answered" else "open"


def _check_upfront_decisions(data: dict, errors: list[str], warnings: list[str], demo_ids: set[str] | None = None) -> None:
    """Validate root-level upfront_decisions[] and emit advisory approval warnings."""
    items = data.get("upfront_decisions")
    if items is None:
        return
    if not isinstance(items, list):
        errors.append("upfront_decisions must be a list")
        return
    seen: set[str] = set()
    open_count = 0
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            errors.append(f"upfront_decisions entry {index} must be an object")
            continue
        extra = set(item) - _UPFRONT_KEYS
        if extra:
            errors.append(f"upfront decision {index} has unknown fields: {', '.join(sorted(extra))}")
        for req in ("id", "question"):
            if req not in item:
                errors.append(f"upfront decision {index} is missing {req!r}")
        did = item.get("id")
        label = did if isinstance(did, str) else f"entry {index}"
        if "id" in item:
            if not isinstance(did, str) or not _SLUG.fullmatch(did):
                errors.append(f"upfront_decisions has an entry with invalid slug id {did!r}")
            elif did in seen:
                errors.append(f"upfront decision {did} is listed twice")
            else:
                seen.add(did)
        if "question" in item:
            q = item.get("question")
            if not isinstance(q, str) or not 10 <= len(q) <= 300:
                errors.append(f"upfront decision {label} question must be a string of 10 to 300 characters")
        if "why_needed" in item:
            why = item.get("why_needed")
            if not isinstance(why, str) or not 5 <= len(why) <= 300:
                errors.append(f"upfront decision {label} why_needed must be a string of 5 to 300 characters")
        if "expected_input" in item:
            exp = item.get("expected_input")
            if not isinstance(exp, str) or not 5 <= len(exp) <= 300:
                errors.append(f"upfront decision {label} expected_input must be a string of 5 to 300 characters")
        if "options" in item:
            opts = item.get("options")
            if not isinstance(opts, list) or not 2 <= len(opts) <= 6:
                errors.append(f"upfront decision {label} options must be a list of 2 to 6 choices")
            else:
                for opt in opts:
                    if not isinstance(opt, str) or not 1 <= len(opt) <= 120:
                        errors.append(f"upfront decision {label} options must be strings of 1 to 120 characters")
                        break
        if "owner" in item:
            owner = item.get("owner")
            if not isinstance(owner, str) or not 1 <= len(owner) <= 80:
                errors.append(f"upfront decision {label} owner must be a string of 1 to 80 characters")
        if "status" in item and item.get("status") not in _UPFRONT_STATUSES:
            errors.append(f"upfront decision {label} status must be 'open' or 'answered'")
        if "answer" in item:
            ans = item.get("answer")
            if not isinstance(ans, str) or not 1 <= len(ans) <= 300:
                errors.append(f"upfront decision {label} answer must be a string of 1 to 300 characters")
        if "code" in item:
            code = item.get("code")
            if not isinstance(code, str) or not re.fullmatch(r"D[1-9][0-9]{0,2}", code):
                errors.append(f"upfront decision {label} code must look like 'D1', 'D2', ...")
        if "applies_to" in item:
            applies = item.get("applies_to")
            if not isinstance(applies, list) or not applies:
                errors.append(f"upfront decision {label} applies_to must be a non-empty list of demo ids")
            else:
                for ref in applies:
                    if not isinstance(ref, str) or not _SLUG.fullmatch(ref):
                        errors.append(f"upfront decision {label} applies_to entries must be demo id slugs")
                    elif demo_ids is not None and ref not in demo_ids:
                        errors.append(f"upfront decision {label} applies_to {ref!r} is not a known demo id")
        if upfront_decision_status(item) == "answered":
            ans = item.get("answer")
            if not isinstance(ans, str) or not ans.strip():
                warnings.append(f"upfront decision {label} is marked answered but has no answer recorded")
        else:
            open_count += 1
    approval = data.get("approval") if isinstance(data.get("approval"), dict) else {}
    if open_count and approval.get("state") == "approved":
        errors.append(
            f"Epic is marked approved while {open_count} upfront decision(s) remain open: "
            "every upfront decision must be answered before the map can be approved"
        )
    elif open_count:
        warnings.append(
            f"{open_count} upfront decision(s) remain open: every upfront decision must be answered before the map can be approved"
        )

# High-precision cues that an actions[] entry is a pre-work approval gate, coordination step, or
# human decision instead of proof that the work is done. Advisory only: they never change the
# classification and never make a map invalid. Phrases are deliberately narrow so genuine
# verification wording ("assert the approval status is stored", "check the badge is shown") is not flagged.
_GATE_IN_ACTION = re.compile(
    r"\b(?:get|gets|getting|obtain|obtains|seek|seeks|request|requests|await|awaits|wait\s+for|secure|secures)"
    r"\s+(?:the\s+|an?\s+)?(?:(?!(?:assert|asserts|check|checks|verify|verifies|response|result|results|status|and|then)\b)[\w'-]+(?:'s)?\s+){0,3}?(?:explicit\s+|written\s+|formal\s+|final\s+)?approvals?\b"
    r"|\bexplicit(?:ly)?\s+approv(?:al|ed|e)\b"
    r"|\bapproval\s+(?:to|before|from)\b"
    r"|\b(?:agree|agrees|coordinate|coordinates|schedule|schedules|negotiate|negotiates)\b[^.;]{0,80}?\bbefore\b"
    r"|\bask\s+(?:the\s+)?[\w'-]+(?:\s+[\w'-]+){0,3}?\s+to\s+(?:decide|choose|pick|approve|confirm\s+whether)\b"
    r"|\b(?:ask|check\s+with)\s+(?:the\s+)?(?:stakeholder|approver|owner|admin|product\s+team)\s+(?:for|to\s+give)\s+(?:the\s+)?(?:go-ahead|approval|permission)\b",
    re.IGNORECASE,
)


def gate_action_warnings(demo: object) -> list[str]:
    """Advisory warnings when an action reads like a human gate or decision, not a demo check."""
    if not isinstance(demo, dict) or not isinstance(demo.get("actions"), list):
        return []
    out: list[str] = []
    for action in demo["actions"]:
        if not isinstance(action, dict) or not isinstance(action.get("summary"), str):
            continue
        m = _GATE_IN_ACTION.search(action["summary"])
        if m:
            out.append(
                f"demo {demo.get('demo')} action {action.get('id')}: {m.group(0).strip()!r} reads like a human "
                "approval, coordination step, or decision rather than proof of completed work. A demo shows work "
                "that is already done; record approvals, decisions and manual steps in the demo's human_steps[] instead"
            )
    return out


def _check_human_steps(did: str, demo: dict, errors: list[str], warnings: list[str] | None = None) -> None:
    steps = demo.get("human_steps")
    if steps is None:
        return
    if not isinstance(steps, list):
        errors.append(f"demo {did} human_steps must be a list")
        return
    seen: set[str] = set()
    for index, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            errors.append(f"demo {did} human_steps entry {index} must be an object")
            continue
        extra = set(step) - _HUMAN_STEP_KEYS
        if extra:
            errors.append(f"demo {did} human step {index} has unknown fields: {', '.join(sorted(extra))}")
        for req in ("id", "kind", "when", "summary"):
            if req not in step:
                errors.append(f"demo {did} human step {index} is missing {req!r}")
        sid = step.get("id")
        label = sid if isinstance(sid, str) else f"entry {index}"
        if "id" in step:
            if not isinstance(sid, str) or not _SLUG.fullmatch(sid):
                errors.append(f"demo {did} has a human step with invalid slug id {sid!r}")
            elif sid in seen:
                errors.append(f"human step {sid} is used twice on demo {did}")
            else:
                seen.add(sid)
        if "kind" in step and step.get("kind") not in _HUMAN_STEP_KINDS:
            errors.append(f"demo {did} human step {label} kind must be 'approval', 'decision', 'manual-action', or 'acceptance'")
        if "when" in step and step.get("when") not in _HUMAN_STEP_WHENS:
            errors.append(f"demo {did} human step {label} when must be 'before' or 'if-needed'")
        if "summary" in step:
            summ = step.get("summary")
            if not isinstance(summ, str) or not 10 <= len(summ) <= 300:
                errors.append(f"demo {did} human step {label} summary must be a string of 10 to 300 characters")
        if "reason" in step:
            reason = step.get("reason")
            if not isinstance(reason, str) or not 5 <= len(reason) <= 300:
                errors.append(f"demo {did} human step {label} reason must be a string of 5 to 300 characters")
        if "expected_input" in step:
            exp = step.get("expected_input")
            if not isinstance(exp, str) or not 5 <= len(exp) <= 300:
                errors.append(f"demo {did} human step {label} expected_input must be a string of 5 to 300 characters")
        if "depends_on" in step:
            deps = step.get("depends_on")
            if not isinstance(deps, list) or not 1 <= len(deps) <= 8:
                errors.append(f"demo {did} human step {label} depends_on must be a list of 1 to 8 items")
            else:
                for dep in deps:
                    if not isinstance(dep, str) or not 1 <= len(dep) <= 120:
                        errors.append(f"demo {did} human step {label} depends_on entries must be strings of 1 to 120 characters")
                        break
        if "owner" in step:
            owner = step.get("owner")
            if not isinstance(owner, str) or not 1 <= len(owner) <= 80:
                errors.append(f"demo {did} human step {label} owner must be a string of 1 to 80 characters")
        if "skippable" in step and not isinstance(step.get("skippable"), bool):
            errors.append(f"demo {did} human step {label} skippable must be true or false")
        if "risk_acknowledged" in step:
            risk = step.get("risk_acknowledged")
            if not isinstance(risk, str) or not 5 <= len(risk) <= 300:
                errors.append(f"demo {did} human step {label} risk_acknowledged must be a string of 5 to 300 characters")
        if step.get("skippable") is True:
            if step.get("kind") != "acceptance":
                if warnings is not None:
                    warnings.append(
                        f"demo {did} human step {label} sets skippable on a {step.get('kind')} step; "
                        "skippable only applies to acceptance steps"
                    )
            else:
                risk = step.get("risk_acknowledged")
                if not isinstance(risk, str) or not risk.strip():
                    errors.append(
                        f"demo {did} human step {label} is a skippable acceptance and must record risk_acknowledged"
                    )


def is_skipped_acceptance(step: object) -> bool:
    """A skippable acceptance step does not stop the flow."""
    return isinstance(step, dict) and step.get("kind") == "acceptance" and step.get("skippable") is True

_ACTION_KEYS = {"id", "summary", "user_facing", "user_sees", "execution", "driver", "surfaces", "intervention", "ambiguous", "human_eyes"}
_APPROVAL_KEYS = {"required", "state", "approver"}
_LANE_KEYS = {"id", "kind", "name", "span", "span_label"}
_PHASE_KEYS = {"phase", "working"}
_EDGE_KEYS = {"from", "to", "label", "intent"}
_CONTRACT_KEYS = {"name", "kind", "value_or_signature", "owner_slice", "consumers", "notes", "schema", "schema_format", "schema_url"}
_INIT_KEYS = {"kind", "template", "version", "initiative", "approval", "layers", "tracks", "epics", "edges"}
_INIT_META_KEYS = {"id", "title", "summary"}
_INIT_LAYER_KEYS = {"layer", "summary"}
_INIT_TRACK_KEYS = {"id", "kind", "name", "span", "span_label"}
_INIT_EPIC_KEYS = {"id", "number", "kind", "title", "track_id", "layer", "summary", "epic_map", "approval_state", "child_issues"}
_INIT_EDGE_KEYS = {"from", "to", "label", "intent"}

NO_APPROVAL_GATE = (
    "An initiative map is informational only and has no approval gate. "
    "Only an epic and its epic map require product-team approval."
)


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_safe_link(value: object) -> bool:
    """True for an https:// URL with a host, or a relative link with no scheme.

    Rejects javascript:, data:, vbscript:, http:, file: and any other scheme, protocol-relative
    links (//host/...), backslashes, and control characters or whitespace (which browsers may
    strip, turning "java\tscript:" into a script URL).
    """
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text or len(text) > 300:
        return False
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text) or "\\" in text:
        return False
    if text.startswith("//"):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    if parts.scheme:
        return parts.scheme.lower() == "https" and bool(parts.netloc)
    return True


def outcome_problem(text: object) -> str | None:
    """Reject missing or non-client-facing outcomes."""
    if not isinstance(text, str) or len(text.strip()) < 10:
        return "epic.outcome must state the client-facing outcome (at least 10 characters)"
    if _NO_USER_FACING.search(text):
        return "epic.outcome cannot say there is no user-facing or client-facing change"
    return None


def _fail(errors: list[str], warnings: list[str] | None = None) -> dict:
    return {"ok": False, "errors": errors, "warnings": warnings or []}


# "What you should expect from this demo" (observable) is one plain sentence (v0.10.0).
OBSERVABLE_WARN_CHARS = 250
OBSERVABLE_ERROR_CHARS = 1000


def _observable_length(did: str, text: str, errors: list[str], warnings: list[str], marked: bool) -> None:
    """Warn past 250 characters; refuse past 1,000 on maps marked handoff: "v1"."""
    n = len(text)
    msg = (
        f"demo {did} observable is {n} characters: 'What you should expect from this demo' should be one plain "
        f"sentence (at most {OBSERVABLE_WARN_CHARS} characters) saying what the person sees; move the detail "
        f"into acceptance_criteria or sample_output"
    )
    if marked and n > OBSERVABLE_ERROR_CHARS:
        errors.append(msg + f' (over {OBSERVABLE_ERROR_CHARS} characters on a map marked handoff: "v1")')
    elif n > OBSERVABLE_ERROR_CHARS:
        warnings.append(msg + " (existing map without the handoff marker: warning only)")
    else:
        warnings.append(msg)


def _check_v3(data: dict, *, cover_stories: bool, require_value_statement: bool, require_output: bool = False) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return _fail(["epic map file is not an object"])

    extra = set(data) - _V3_KEYS
    if extra:
        errors.append(f"unknown top-level fields: {', '.join(sorted(extra))}")
    if data.get("kind") != "epic-map":
        errors.append("kind must be 'epic-map'")
    if data.get("template") not in ("epic-map-v3", "epic-map-v4"):
        errors.append("template must be 'epic-map-v3' or 'epic-map-v4'")
    check_output_home(data, errors)
    if not _is_int(data.get("version")) or data.get("version", 0) < 1:
        errors.append("version must be an integer of 1 or more")

    epic = data.get("epic") if isinstance(data.get("epic"), dict) else None
    if epic is None:
        errors.append("epic object is missing")
    else:
        if set(epic) - _EPIC_KEYS:
            errors.append(f"epic has unknown fields: {', '.join(sorted(set(epic) - _EPIC_KEYS))}")
        if not isinstance(epic.get("id"), str) or not _SLUG.fullmatch(epic.get("id") or ""):
            errors.append("epic.id must be a lowercase slug")
        if not isinstance(epic.get("title"), str) or len(epic.get("title", "").strip()) < 3:
            errors.append("epic.title is missing or too short")
        else:
            check_title(data, errors, warnings, is_marked(data))
        op = outcome_problem(epic.get("outcome"))
        if op:
            errors.append(op)
        if "number" in epic and (not _is_int(epic["number"]) or epic["number"] < 1):
            errors.append("epic.number must be an integer >= 1")
        if "initiative_ref" in epic:
            iref = epic["initiative_ref"]
            if not isinstance(iref, dict) or not _SLUG.fullmatch(str(iref.get("id") or "")):
                errors.append("epic.initiative_ref must be an object with a slug id")

    approval = data.get("approval") if isinstance(data.get("approval"), dict) else None
    if approval is None or approval.get("required") is not True:
        errors.append("an epic map requires product-team approval (approval.required must be true)")
    else:
        if set(approval) - _APPROVAL_KEYS:
            errors.append(f"approval has unknown fields: {', '.join(sorted(set(approval) - _APPROVAL_KEYS))}")
        if approval.get("state") not in ("proposed", "approved"):
            errors.append("approval.state must be 'proposed' or 'approved'")

    _known_demo_ids = {
        d.get("id") for d in (data.get("demos") if isinstance(data.get("demos"), list) else [])
        if isinstance(d, dict) and isinstance(d.get("id"), str)
    }
    _check_upfront_decisions(data, errors, warnings, _known_demo_ids)

    lanes = data.get("lanes") if isinstance(data.get("lanes"), list) else []
    phases = data.get("phases") if isinstance(data.get("phases"), list) else []
    demos = data.get("demos") if isinstance(data.get("demos"), list) else []
    edges = data.get("edges") if isinstance(data.get("edges"), list) else []
    # Optional epic closure (exit confirmation). It is not a lane or a demo: it must not be
    # referenced by any demo or edge, and it carries criteria plus one check and one confirm.
    closure = data.get("closure")
    if closure is not None:
        if not isinstance(closure, dict):
            errors.append("closure must be an object")
        else:
            if set(closure) - {"title", "owner", "criteria", "check", "confirm"}:
                errors.append(f"closure has unknown fields: {', '.join(sorted(set(closure) - {'title','owner','criteria','check','confirm'}))}")
            title = closure.get("title")
            if not isinstance(title, str) or len(title) < 3:
                errors.append("closure.title must be a string of at least 3 characters")
            elif len(title) > 140:
                errors.append(f"closure.title must be at most 140 characters, got {len(title)}")
            owner = closure.get("owner")
            if owner is not None and (not isinstance(owner, str) or not 1 <= len(owner) <= 80):
                errors.append("closure.owner must be a string of 1 to 80 characters")
            crit = closure.get("criteria")
            if not isinstance(crit, list) or not crit or not all(isinstance(c, str) and c.strip() for c in crit):
                errors.append("closure.criteria must be a non-empty list of strings")
            elif isinstance(crit, list):
                for i, c in enumerate(crit):
                    if isinstance(c, str) and not 5 <= len(c) <= 300:
                        errors.append(f"closure.criteria[{i}] must be 5 to 300 characters, got {len(c)}")
            for key, want in (("check", "DETERMINISTIC"), ("confirm", "INTERACTIVE")):
                act = closure.get(key)
                if not isinstance(act, dict):
                    errors.append(f"closure.{key} must be an action object")
                    continue
                if act.get("execution") != want:
                    errors.append(f"closure.{key} must be {want}, got {act.get('execution')!r}")
                summ = act.get("summary")
                if not isinstance(summ, str) or len(summ) < 10:
                    errors.append(f"closure.{key}.summary must be at least 10 characters")
                elif len(summ) > 300:
                    errors.append(f"closure.{key}.summary must be at most 300 characters, got {len(summ)}")
                extra_a = set(act) - {"driver", "execution", "surfaces", "summary"}
                if extra_a:
                    errors.append(f"closure.{key} has unknown fields: {', '.join(sorted(extra_a))}")
                if act.get("driver") not in ("harness-driven", "human-driven"):
                    errors.append(f"closure.{key}.driver must be harness-driven or human-driven")
                surf = act.get("surfaces")
                if not isinstance(surf, list) or not surf or not all(s in ("api", "config", "ui", "display", "badge", "console", "message") for s in surf):
                    errors.append(f"closure.{key}.surfaces must be a non-empty list of known surfaces")
            for dm in demos:
                if str(dm.get("id", "")).lower() == "closure":
                    errors.append("a demo id must not be 'closure': closure is a footer, not a demo")
    if not lanes:
        errors.append("lanes must list every slice and merge row")
    if not phases:
        errors.append("phases must list every dependency column")
    if not demos:
        errors.append("demos must list every demo")
    if not isinstance(data.get("edges"), list):
        errors.append("edges must be a list")
    if errors:
        return _fail(errors, warnings)

    lane_by_id: dict[str, dict] = {}
    for lane in lanes:
        if not isinstance(lane, dict) or not _SLUG.fullmatch(str(lane.get("id") or "")):
            errors.append("each lane needs a lowercase slug id")
            continue
        if lane["id"] in lane_by_id:
            errors.append(f"lane {lane['id']} is used twice")
        if lane.get("kind") not in ("slice", "merge"):
            errors.append(f"lane {lane['id']} kind must be 'slice' or 'merge'")
        if set(lane) - _LANE_KEYS:
            errors.append(f"lane {lane['id']} has unknown fields: {', '.join(sorted(set(lane) - _LANE_KEYS))}")
        if not isinstance(lane.get("name"), str) or not lane["name"].strip():
            errors.append(f"lane {lane['id']} needs a name")
        if "span_label" in lane and (not isinstance(lane["span_label"], str) or not lane["span_label"].strip() or len(lane["span_label"]) > 120):
            errors.append(f"lane {lane['id']} span_label must be a non-empty string (max 120 chars)")
        lane_by_id[lane["id"]] = lane
    if errors:
        return _fail(errors, warnings)

    demo_by_id: dict[str, dict] = {}
    missing_output_ids: list[str] = []
    for demo in demos:
        if not isinstance(demo, dict) or not _SLUG.fullmatch(str(demo.get("id") or "")):
            errors.append("each demo needs a lowercase slug id")
            continue
        did = demo["id"]
        if did in demo_by_id:
            errors.append(f"demo {did} is used twice")
        demo_by_id[did] = demo
        extra_d = set(demo) - _DEMO_KEYS
        if extra_d:
            errors.append(f"demo {did} has unknown fields: {', '.join(sorted(extra_d))}")
        if demo.get("lane_id") not in lane_by_id:
            errors.append(f"demo {did} references unknown lane_id {demo.get('lane_id')!r}")
        if not isinstance(demo.get("name"), str) or not 3 <= len(demo["name"].strip()) <= 64:
            errors.append(f"demo {did} name must be 3..64 characters")
        if require_value_statement:
            vs = demo.get("value_statement")
            if not isinstance(vs, str) or len(vs.strip()) < 10:
                errors.append(f"demo {did} needs a value_statement (at least 10 characters)")
        if not isinstance(demo.get("demo_line"), str) or len(demo["demo_line"].strip()) < 10:
            errors.append(f"demo {did} demo_line must say what will be shown (at least 10 characters)")
        if not isinstance(demo.get("observable"), str) or len(demo["observable"].strip()) < 10:
            errors.append(f"demo {did} needs an observable walkthrough of what you see")
        elif len(demo["observable"].strip()) > OBSERVABLE_WARN_CHARS:
            _observable_length(did, demo["observable"].strip(), errors, warnings, is_marked(data))
        if check_demo_output(data, demo, did, errors, warnings, require_output=require_output):
            missing_output_ids.append(did)
        check_demo_test_cases(demo, did, errors)
        if "sample_output" in demo:
            so = demo["sample_output"]
            if not isinstance(so, dict) or not isinstance(so.get("heading"), str) or not isinstance(so.get("body"), str):
                errors.append(f"demo {did} sample_output must have string heading and body")
        if "acceptance_criteria" in demo:
            ac = demo["acceptance_criteria"]
            if not isinstance(ac, list) or any(not isinstance(x, str) or len(x.strip()) < 5 for x in ac):
                errors.append(f"demo {did} acceptance_criteria must be a list of strings")
        if "status_tone" in demo and demo["status_tone"] not in ("success", "warning", "danger", "accent", "neutral"):
            errors.append(f"demo {did} status_tone must be success, warning, danger, accent, or neutral")
        if "completed" in demo:
            if not isinstance(demo["completed"], bool):
                errors.append(f"demo {did} completed must be true or false")
            elif demo["completed"] is True:
                appr = data.get("approval") if isinstance(data.get("approval"), dict) else {}
                if appr.get("state") != "approved":
                    warnings.append(
                        f"demo {did} is marked completed, but completion tracking is for approved maps "
                        f"(approval.state is {appr.get('state')!r}); the completed check is not drawn until the map is approved"
                    )
        if "progress" in demo:
            prog = demo["progress"]
            if not isinstance(prog, dict):
                errors.append(f"demo {did} progress must be an object")
            else:
                unknown_p = sorted(set(prog.keys()) - _PROGRESS_KEYS)
                if unknown_p:
                    errors.append(f"demo {did} progress has unknown field(s): {', '.join(unknown_p)}")
                pstate = prog.get("state")
                if pstate not in _PROGRESS_STATES:
                    errors.append(f"demo {did} progress.state must be 'in_progress' or 'waiting'")
                if demo.get("completed") is True:
                    errors.append(
                        f"demo {did} cannot have both completed: true and progress; clear completion or remove progress"
                    )
                if pstate == "waiting":
                    if not isinstance(prog.get("waiting_on"), str) or not prog["waiting_on"].strip():
                        errors.append(f"demo {did} progress.waiting_on is required when state is 'waiting'")
                    if not isinstance(prog.get("reason"), str) or not prog["reason"].strip():
                        errors.append(f"demo {did} progress.reason is required when state is 'waiting'")
                elif pstate == "in_progress":
                    if "waiting_on" in prog:
                        errors.append(f"demo {did} progress.waiting_on is not allowed when state is 'in_progress'")
                    if "reason" in prog:
                        errors.append(f"demo {did} progress.reason is not allowed when state is 'in_progress'")
                if "since" in prog:
                    if not is_valid_iso_date_or_datetime(prog["since"]):
                        errors.append(
                            f"demo {did} progress.since must be a valid ISO 8601 date (YYYY-MM-DD) or date-time"
                        )
                appr = data.get("approval") if isinstance(data.get("approval"), dict) else {}
                if appr.get("state") != "approved":
                    warnings.append(
                        f"demo {did} has progress set, but progress tracking is for approved maps "
                        f"(approval.state is {appr.get('state')!r}); progress badges are not drawn until the map is approved"
                    )
        if "sign_off" in demo:
            so = demo["sign_off"]
            if demo.get("completed") is not True:
                errors.append(f"demo {did} sign_off requires completed: true")
            if not isinstance(so, dict):
                errors.append(f"demo {did} sign_off must be an object")
            else:
                unknown_so = sorted(set(so.keys()) - _SIGN_OFF_KEYS)
                if unknown_so:
                    errors.append(f"demo {did} sign_off has unknown field(s): {', '.join(unknown_so)}")
                if not isinstance(so.get("by"), str) or not so["by"].strip():
                    errors.append(f"demo {did} sign_off.by is required and must be a non-empty string")
                if not is_valid_iso_date_or_datetime(so.get("at")):
                    errors.append(
                        f"demo {did} sign_off.at is required and must be a valid ISO 8601 date (YYYY-MM-DD) or date-time"
                    )
                if "on_behalf_of" in so and (not isinstance(so["on_behalf_of"], str) or not so["on_behalf_of"].strip()):
                    errors.append(f"demo {did} sign_off.on_behalf_of must be a non-empty string")
                if "note" in so and (not isinstance(so["note"], str) or not so["note"].strip()):
                    errors.append(f"demo {did} sign_off.note must be a non-empty string")
        _check_human_steps(did, demo, errors, warnings)

        actions = demo.get("actions")
        if not isinstance(actions, list) or not actions:
            errors.append(f"demo {did} needs at least one action")
            continue
        seen_actions: set[str] = set()
        for action in actions:
            if not isinstance(action, dict):
                errors.append(f"demo {did} has a non-object action")
                continue
            if set(action) - _ACTION_KEYS:
                errors.append(f"action on {did} has unknown fields: {', '.join(sorted(set(action) - _ACTION_KEYS))}")
            aid = action.get("id")
            if not isinstance(aid, str) or not _SLUG.fullmatch(aid):
                errors.append(f"demo {did} has an action with invalid slug id {aid!r}")
                continue
            if aid in seen_actions:
                errors.append(f"action {aid} is used twice on demo {did}")
            seen_actions.add(aid)
            if "user_facing" in action:
                if not isinstance(action["user_facing"], bool):
                    errors.append(f"action {aid} on demo {did} user_facing must be true or false")
                    continue
                summ_a = action.get("summary")
                if not isinstance(summ_a, str) or not 10 <= len(summ_a) <= 300:
                    errors.append(f"action {aid} on demo {did} summary must be a string of 10 to 300 characters")
                if "user_sees" in action:
                    seen = action["user_sees"]
                    if not isinstance(seen, str) or not 5 <= len(seen.strip()) or len(seen) > 300:
                        errors.append(f"action {aid} on demo {did} user_sees must be a string of 5 to 300 characters")
                    elif action["user_facing"] is False:
                        errors.append(f"action {aid} on demo {did} has user_sees but user_facing is false; remove user_sees or set user_facing to true")
            elif not is_legacy_action(action):
                errors.append(
                    f"action {aid} on demo {did} needs user_facing: true if someone using the product normally would "
                    "see or experience this result, otherwise false"
                )
                continue
            elif "user_sees" in action:
                errors.append(f"action {aid} on demo {did} user_sees requires user_facing: true")
            expected, fired = classify_action(action)
            if normalize_execution(action.get("execution")) != expected:
                why = " ".join(fired) if fired else SYSTEM_RULE
                errors.append(
                    f"action {aid} on demo {did} is {expected}, not {action.get('execution')!r}. {why}"
                )
    if missing_output_ids:
        warnings.append(
            f"epic-map-v3 compatibility: demo(s) {', '.join(missing_output_ids)} have no output "
            "(required in epic-map-v4; upgrade with 'cli/map.py convert --to v4')"
        )
    if errors:
        return _fail(errors, warnings)

    for edge in edges:
        if not isinstance(edge, dict):
            errors.append("each edge must be an object")
            continue
        src, dst = edge.get("from"), edge.get("to")
        if src not in demo_by_id or dst not in demo_by_id:
            errors.append(f"edge {src} -> {dst} must name two demos on this map")
            continue
        if src == dst:
            errors.append(f"demo {src} depends on itself")
        if not isinstance(edge.get("label"), str) or not edge["label"].strip():
            errors.append(f"edge {src} -> {dst} needs a label")
        if set(edge) - _EDGE_KEYS:
            errors.append(f"edge {src} -> {dst} has unknown fields: {', '.join(sorted(set(edge) - _EDGE_KEYS))}")
        if not isinstance(edge.get("intent"), str) or len(edge["intent"].strip()) < 10:
            errors.append(f"edge {src} -> {dst} needs an intent stating the behavioral boundary")
    if errors:
        return _fail(errors, warnings)

    # Slice independence (HARD errors). A slice is independent from other slices —
    # that is its defining character. Allowed: slice-X -> slice-X, slice-X -> merge-Y,
    # merge-Y -> merge-Z. Illegal: slice-X -> slice-Y (X != Y) and merge-Y -> slice-X.
    def _lane_kind(demo_id: str) -> str:
        return lane_by_id[demo_by_id[demo_id]["lane_id"]].get("kind")

    for edge in edges:
        src, dst = edge["from"], edge["to"]
        if src == dst:
            continue
        src_kind, dst_kind = _lane_kind(src), _lane_kind(dst)
        src_lane = demo_by_id[src]["lane_id"]
        dst_lane = demo_by_id[dst]["lane_id"]
        if dst_kind == "slice" and (src_kind == "merge" or (src_kind == "slice" and src_lane != dst_lane)):
            errors.append(
                f"Cross-slice dependency `{src} -> {dst}` (`{src_lane}` -> `{dst_lane}`) violates slice "
                "independence: slices must be independent parallel lanes. Either put both demos in the same slice, "
                f"decouple them via the Shared Contract so both start in Phase 1, or move `{dst}` to a `merge` row."
            )

    try:
        want = longest_chain_depths(list(demo_by_id), edges)
    except ValueError as exc:
        return _fail([str(exc)], warnings)

    for demo in demos:
        got = demo.get("phase")
        need = want[demo["id"]]
        if got != need:
            errors.append(
                f"demo {demo['id']} is in phase {got} but front-loaded dependencies require phase {need}"
            )
        lane = lane_by_id[demo["lane_id"]]
        if lane["kind"] == "merge":
            span = lane.get("span")
            if not (isinstance(span, list) and len(span) == 2 and all(_is_int(n) for n in span)):
                errors.append(f"merge lane {lane['id']} needs a span of two phase integers [start, end]")
            elif _is_int(got) and not span[0] <= got <= span[1]:
                errors.append(f"demo {demo['id']} is in phase {got}, outside merge lane {lane['id']} span {span[0]}-{span[1]}")
        elif "span" in lane:
            errors.append(f"slice lane {lane['id']} must not have a span")
    for lane in lanes:
        if lane["kind"] == "merge" and "span" not in lane:
            errors.append(f"merge lane {lane['id']} needs a span of two phase integers [start, end]")
    # Rule B: every slice lane with demos starts in Phase 1.
    for lane in lanes:
        if lane["kind"] != "slice":
            continue
        lane_phases = [d.get("phase") for d in demos if d.get("lane_id") == lane["id"] and _is_int(d.get("phase"))]
        if lane_phases and min(lane_phases) != 1:
            errors.append(
                f"Slice `{lane['id']}` starts in Phase {min(lane_phases)} instead of Phase 1: every slice is an "
                "independent parallel lane that starts immediately in Phase 1. Decouple it from other slices via the "
                "Shared Contract (fixtures/stubs), fold it into the slice it waits on, or move its demos to a `merge` row."
            )

    # Rule C: when a Merge lane exists with demos, every slice lane with demos must feed into Merge.
    merge_lane_ids = {l["id"] for l in lanes if l["kind"] == "merge"}
    merge_demo_ids = {d["id"] for d in demos if d.get("lane_id") in merge_lane_ids}
    if merge_demo_ids:
        rev_edges: dict[str, list[str]] = {}
        for edge in edges:
            rev_edges.setdefault(edge["to"], []).append(edge["from"])
        reaches_merge = set(merge_demo_ids)
        stack = list(merge_demo_ids)
        while stack:
            cur = stack.pop()
            for prev in rev_edges.get(cur, []):
                if prev not in reaches_merge:
                    reaches_merge.add(prev)
                    stack.append(prev)
        for lane in lanes:
            if lane["kind"] != "slice":
                continue
            slice_demos = [d["id"] for d in demos if d.get("lane_id") == lane["id"]]
            if slice_demos and not any(did in reaches_merge for did in slice_demos):
                errors.append(
                    f"Slice `{lane['id']}` has no dependency edge into any Merge lane demo; while slices build "
                    "independently against the Shared Contract, Merge cutover/verification demos must explicitly "
                    "depend on every slice they integrate."
                )

    if errors:
        return _fail(errors, warnings)

    chain = max(want.values()) if want else 0
    nums = sorted(p.get("phase") for p in phases if isinstance(p, dict) and _is_int(p.get("phase")))
    if nums != list(range(1, len(phases) + 1)):
        errors.append(f"phases must be numbered 1..{len(phases)} with no gaps or repeats")
    if len(phases) != chain:
        errors.append(f"phases must number {chain} (the longest dependency chain), not {len(phases)}")
    for phase in phases:
        if not isinstance(phase, dict):
            errors.append("each phase must be an object")
            continue
        if set(phase) - _PHASE_KEYS:
            errors.append(f"phase {phase.get('phase')} has unknown fields: {', '.join(sorted(set(phase) - _PHASE_KEYS))}")
        if not any(d.get("phase") == phase.get("phase") for d in demos):
            errors.append(f"phase {phase.get('phase')} has no demo")
        working = phase.get("working")
        if not isinstance(working, str) or len(working.strip()) < 10:
            errors.append(f"phase {phase.get('phase')} needs a 'working' summary")

    order = sorted((d for d in demos if _is_int(d.get("demo"))), key=lambda d: d["demo"])
    if len(order) != len(demos):
        errors.append("every demo needs an integer demo number")
    for index, demo in enumerate(order, start=1):
        if demo["demo"] != index:
            errors.append(f"demos must be numbered 1..{len(order)} with no gaps: expected Demo {index}, found Demo {demo['demo']}")
    for earlier, later in zip(order, order[1:]):
        if later["phase"] < earlier["phase"]:
            errors.append(
                f"demos must be numbered in phase order: Demo {later['demo']} is in phase {later['phase']} "
                f"but Demo {earlier['demo']} is in phase {earlier['phase']}"
            )

    seen_coords: set[tuple] = set()
    for demo in demos:
        coord = (demo.get("lane_id"), demo.get("phase"), demo.get("demo"))
        if coord in seen_coords:
            errors.append(f"demo coordinate {coord} is used twice")
        seen_coords.add(coord)

    stories = data.get("stories") if isinstance(data.get("stories"), list) else None
    if stories is not None:
        for ref in stories:
            if not isinstance(ref, str) or not _STORY.fullmatch(ref):
                errors.append(f"story {ref!r} is not a valid issue ref (e.g. #123 or PROJ-12)")
    covered: dict[str, int] = {}
    for demo in demos:
        for ref in demo.get("stories") or []:
            if not isinstance(ref, str) or not _STORY.fullmatch(ref):
                errors.append(f"demo {demo['id']} lists invalid story ref {ref!r}")
                continue
            if stories is not None and ref not in stories:
                errors.append(f"demo {demo['id']} lists {ref}, which is not in the epic's stories list")
            covered[ref] = covered.get(ref, 0) + 1
    if cover_stories and stories is not None:
        for ref in stories:
            if ref not in covered:
                errors.append(f"story {ref} is not in any demo")
    for ref, count in covered.items():
        if count > 1:
            warnings.append(f"story {ref} appears in {count} demos: consider splitting it")
    for demo in demos:
        warnings.extend(demo_warnings(demo))
        warnings.extend(gate_action_warnings(demo))

    if "shared_contract" in data:
        sc = data["shared_contract"]
        if not isinstance(sc, list):
            errors.append("shared_contract must be a list")
        else:
            seen_names: set[str] = set()
            for item in sc:
                if not isinstance(item, dict):
                    errors.append("each shared_contract entry must be an object")
                    continue
                if set(item) - _CONTRACT_KEYS:
                    errors.append(f"shared_contract {item.get('name')!r} has unknown fields: {', '.join(sorted(set(item) - _CONTRACT_KEYS))}")
                for req in ("name", "kind", "value_or_signature", "owner_slice", "consumers"):
                    if req not in item:
                        errors.append(f"shared_contract entry missing {req!r}")
                cname = item.get("name")
                check_contract_detail(item, errors, is_safe_link)
                if isinstance(cname, str):
                    if cname in seen_names:
                        errors.append(f"shared_contract name {cname!r} is listed twice")
                    seen_names.add(cname)
                owner = item.get("owner_slice")
                if owner not in lane_by_id:
                    errors.append(f"shared_contract {cname!r} owner_slice {owner!r} is not a known lane")
                consumers = item.get("consumers")
                if not isinstance(consumers, list) or not consumers:
                    errors.append(f"shared_contract {cname!r} needs at least one consumer lane")
                else:
                    for c in consumers:
                        if c not in lane_by_id:
                            errors.append(f"shared_contract {cname!r} consumer {c!r} is not a known lane")

    check_handoff(data, errors, warnings, set(demo_by_id), is_valid_iso_date_or_datetime)
    check_independence(data, errors, warnings, is_marked(data))

    # Breakdown advisory: parallel slices are coupled by the Shared Contract, not by edges.
    _slice_ids = [l.get("id") for l in lanes if isinstance(l, dict) and l.get("kind") == "slice"]
    if len(_slice_ids) >= 2 and not data.get("shared_contract"):
        warnings.append(
            "2+ parallel slices but no shared_contract entries: record each interface, schema, config or artifact "
            "that one slice agrees with another in shared_contract (owner + consumers) instead of adding dependency edges"
        )

    view = json.loads(json.dumps(data))
    for demo in view["demos"]:
        exec_cls, reasons = demo_execution(demo.get("actions"))
        demo["execution"] = exec_cls
        demo["execution_reasons"] = reasons
    # Slice consolidation guardrail (advisory warning, non-fatal)
    slice_lanes = [l for l in lanes if isinstance(l, dict) and l.get("kind") == "slice"]
    if slice_lanes:
        demos_per_slice = {
            l["id"]: sum(1 for d in demos if isinstance(d, dict) and d.get("lane_id") == l["id"])
            for l in slice_lanes
        }
        single_demo_slices = sum(1 for cnt in demos_per_slice.values() if cnt == 1)
        if len(slice_lanes) > 6:
            warnings.append(
                f"Epic map has {len(slice_lanes)} parallel slices (recommended: 2-5 slices + 1 optional merge row). "
                "Group sequential or related stories into cohesive parallel slices instead of 1-demo-per-story lanes."
            )
        elif len(slice_lanes) >= 4 and single_demo_slices > len(slice_lanes) / 2:
            warnings.append(
                f"{single_demo_slices} of {len(slice_lanes)} slices contain only 1 demo. "
                "Consider consolidating related sequential demos into 2-5 cohesive parallel slices."
            )

    return {"ok": not errors, "errors": errors, "warnings": warnings, "view": view}


def check_epic_map(data: dict) -> dict:
    """Validate an epic-map-v1, epic-map-v2, or epic-map-v3 object."""
    if not isinstance(data, dict):
        return _fail(["epic map file is not an object"])
    tpl = data.get("template")
    if tpl == "epic-map-v1":
        if data.get("kind") != "epic-map":
            return _fail(["kind must be 'epic-map'"])
        if not isinstance(data.get("slices"), list) or not data["slices"]:
            return _fail(["slices must list every slice"])
        converted = v1_to_v3(data)
        res = _check_v3(converted, cover_stories=True, require_value_statement=False)
        res["source_template"] = "epic-map-v1"
        return res
    if tpl == "epic-map-v2":
        converted = v2_to_v3(data)
        res = _check_v3(converted, cover_stories=False, require_value_statement=False)
        res["source_template"] = "epic-map-v2"
        return res
    if tpl in ("epic-map-v3", "epic-map-v4"):
        # Every listed story must appear in at least one demo, so a dropped ticket is caught.
        res = _check_v3(
            data,
            cover_stories=True,
            require_value_statement=True,
            require_output=(tpl == "epic-map-v4"),
        )
        approval = data.get("approval") if isinstance(data.get("approval"), dict) else {}
        if "handoff" not in data and approval.get("state") == "proposed":
            res["warnings"] = list(res.get("warnings") or []) + [
                f'no "handoff": "{HANDOFF_MARKER}" marker: this proposed map is treated as an existing map. '
                "Every newly authored map must carry the marker, a concrete sample_output per demo, "
                "and a cold_read before approval"
            ]
        res["source_template"] = tpl
        return res
    return _fail(["template must be 'epic-map-v1', 'epic-map-v2', 'epic-map-v3', or 'epic-map-v4'"])


def check_initiative_map(data: dict) -> dict:
    """Validate an initiative-map-v1 object strictly against initiative-map-v1.schema.json."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return _fail(["initiative map file is not an object"])
    extra = set(data) - _INIT_KEYS
    if extra:
        errors.append(f"unknown top-level fields: {', '.join(sorted(extra))}")
    if data.get("kind") != "initiative-map":
        errors.append("kind must be 'initiative-map'")
    if data.get("template") != "initiative-map-v1":
        errors.append("template must be 'initiative-map-v1'")
    if not _is_int(data.get("version")) or data.get("version", 0) < 1:
        errors.append("version must be an integer >= 1")

    init = data.get("initiative") if isinstance(data.get("initiative"), dict) else None
    if init is None:
        errors.append("initiative object is missing")
    else:
        extra_init = set(init) - _INIT_META_KEYS
        if extra_init:
            errors.append(f"initiative has unknown fields: {', '.join(sorted(extra_init))}")
        if not isinstance(init.get("id"), str) or not _SLUG.fullmatch(init.get("id") or ""):
            errors.append("initiative.id must be a lowercase slug")
        title = init.get("title")
        if not isinstance(title, str) or len(title.strip()) < 3:
            errors.append("initiative.title is missing")
        else:
            if len(title) > 140:
                errors.append("initiative.title must be at most 140 characters")
            check_title(data, errors, warnings, is_marked(data))
        summary = init.get("summary")
        if not isinstance(summary, str) or len(summary.strip()) < 10:
            errors.append("initiative.summary must describe the outcome")
        elif len(summary) > 500:
            errors.append("initiative.summary must be at most 500 characters")

    if "approval" in data:
        ap = data["approval"]
        if not isinstance(ap, dict) or ap.get("required") is not False or set(ap) - {"required"}:
            errors.append(NO_APPROVAL_GATE)

    layers = data.get("layers") if isinstance(data.get("layers"), list) else []
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    epics = data.get("epics") if isinstance(data.get("epics"), list) else []
    edges = data.get("edges") if isinstance(data.get("edges"), list) else []
    if not layers:
        errors.append("layers must list every dependency column")
    if not tracks:
        errors.append("tracks must list every parallel track and merge row")
    if len(epics) < 2:
        errors.append("an initiative must contain 2 or more epics (use a single epic map for 1 epic)")
    if not isinstance(data.get("edges"), list):
        errors.append("edges must be a list")
    if errors:
        return _fail(errors, warnings)

    track_by_id: dict[str, dict] = {}
    for tr in tracks:
        if not isinstance(tr, dict) or not _SLUG.fullmatch(str(tr.get("id") or "")):
            errors.append("each track needs a lowercase slug id")
            continue
        extra_tr = set(tr) - _INIT_TRACK_KEYS
        if extra_tr:
            errors.append(f"track {tr['id']} has unknown fields: {', '.join(sorted(extra_tr))}")
        if tr["id"] in track_by_id:
            errors.append(f"track {tr['id']} is used twice")
        if tr.get("kind") not in ("track", "merge"):
            errors.append(f"track {tr['id']} kind must be 'track' or 'merge'")
        tname = tr.get("name")
        if not isinstance(tname, str) or not tname.strip():
            errors.append(f"track {tr['id']} needs a name")
        elif len(tname) > 60:
            errors.append(f"track {tr['id']} name must be at most 60 characters")
        if "span_label" in tr:
            sl = tr["span_label"]
            if not isinstance(sl, str) or not sl.strip() or len(sl) > 120:
                errors.append(f"track {tr['id']} span_label must be a non-empty string (<= 120 chars)")
        track_by_id[tr["id"]] = tr

    epic_by_id: dict[str, dict] = {}
    for ep in epics:
        if not isinstance(ep, dict) or not _SLUG.fullmatch(str(ep.get("id") or "")):
            errors.append("each epic needs a lowercase slug id")
            continue
        eid = ep["id"]
        extra_ep = set(ep) - _INIT_EPIC_KEYS
        if extra_ep:
            errors.append(f"epic {eid} has unknown fields: {', '.join(sorted(extra_ep))}")
        if eid in epic_by_id:
            errors.append(f"epic {eid} is used twice")
        epic_by_id[eid] = ep
        if ep.get("track_id") not in track_by_id:
            errors.append(f"epic {eid} references unknown track_id {ep.get('track_id')!r}")
        etitle = ep.get("title")
        if not isinstance(etitle, str) or len(etitle.strip()) < 3:
            errors.append(f"epic {eid} needs a title")
        elif len(etitle) > 90:
            errors.append(f"epic {eid} title must be at most 90 characters")
        esum = ep.get("summary")
        if not isinstance(esum, str) or len(esum.strip()) < 10:
            errors.append(f"epic {eid} needs a summary")
        elif len(esum) > 320:
            errors.append(f"epic {eid} summary is {len(esum)} characters (maximum is 320)")
        if "number" in ep and (not _is_int(ep["number"]) or ep["number"] < 1):
            errors.append(f"epic {eid} number must be an integer >= 1")
        if "kind" in ep and ep["kind"] not in ("epic", "workstream"):
            errors.append(f"epic {eid} kind must be 'epic' or 'workstream'")
        if "approval_state" in ep and ep["approval_state"] not in ("proposed", "approved"):
            errors.append(f"epic {eid} approval_state must be 'proposed' or 'approved'")
        if "epic_map" in ep:
            em = ep["epic_map"]
            if not isinstance(em, str) or not em.strip() or len(em) > 300:
                errors.append(f"epic {eid} epic_map must be a non-empty string (<= 300 chars)")
            elif not is_safe_link(em):
                errors.append(
                    f"epic {eid} epic_map {em!r} is not a safe link: use an https:// URL or a relative path "
                    "(no javascript:, data:, http:, file:, or protocol-relative // links)"
                )
        if "child_issues" in ep:
            ci = ep["child_issues"]
            if not isinstance(ci, list) or any(
                not ((isinstance(x, str) and 1 <= len(x.strip()) <= 40) or (_is_int(x) and x >= 1))
                for x in ci
            ):
                errors.append(f"epic {eid} child_issues must be a list of non-empty strings or positive integers")

    for edge in edges:
        if not isinstance(edge, dict):
            errors.append("each edge must be an object")
            continue
        extra_ed = set(edge) - _INIT_EDGE_KEYS
        if extra_ed:
            errors.append(f"edge has unknown fields: {', '.join(sorted(extra_ed))}")
        src, dst = edge.get("from"), edge.get("to")
        if src not in epic_by_id or dst not in epic_by_id:
            errors.append(f"edge {src!r} -> {dst!r} references an unknown epic")
        elabel = edge.get("label")
        if not isinstance(elabel, str) or not elabel.strip() or len(elabel) > 60:
            errors.append(f"edge {src} -> {dst} needs a label (1..60 chars)")
        eintent = edge.get("intent")
        if not isinstance(eintent, str) or len(eintent.strip()) < 10 or len(eintent) > 320:
            errors.append(f"edge {src} -> {dst} needs an intent (10..320 chars)")

    if errors:
        return _fail(errors, warnings)

    try:
        want = longest_chain_depths([e["id"] for e in epics], edges)
    except ValueError as exc:
        return _fail([str(exc)], warnings)

    for ep in epics:
        got = ep.get("layer")
        exp = want[ep["id"]]
        if not _is_int(got) or got != exp:
            errors.append(f"epic {ep['id']} is in layer {got}, expected layer {exp} (longest dependency chain)")
        tr = track_by_id[ep["track_id"]]
        if tr["kind"] == "merge":
            span = tr.get("span")
            if not (isinstance(span, list) and len(span) == 2 and all(_is_int(x) and x >= 1 for x in span) and span[0] <= span[1]):
                errors.append(f"merge track {tr['id']} needs a span of two layer integers [start, end]")
            elif _is_int(got) and not span[0] <= got <= span[1]:
                errors.append(f"epic {ep['id']} is in layer {got}, outside merge track {tr['id']} span {span[0]}-{span[1]}")
        elif "span" in tr:
            errors.append(f"parallel track {tr['id']} must not have a span")
    for tr in tracks:
        if tr["kind"] == "merge" and "span" not in tr:
            errors.append(f"merge track {tr['id']} needs a span of two layer integers [start, end]")

    chain = max(want.values()) if want else 0
    nums = sorted(l.get("layer") for l in layers if isinstance(l, dict) and _is_int(l.get("layer")))
    if nums != list(range(1, len(layers) + 1)):
        errors.append(f"layers must be numbered 1..{len(layers)} with no gaps or repeats")
    if len(layers) != chain:
        errors.append(f"layers must number {chain} (the longest dependency chain), not {len(layers)}")
    for l in layers:
        if not isinstance(l, dict):
            errors.append("each layer must be an object")
            continue
        extra_l = set(l) - _INIT_LAYER_KEYS
        if extra_l:
            errors.append(f"layer {l.get('layer')} has unknown fields: {', '.join(sorted(extra_l))}")
        if not any(e.get("layer") == l.get("layer") for e in epics):
            errors.append(f"layer {l.get('layer')} has no epic")
        lsum = l.get("summary")
        if not isinstance(lsum, str) or len(lsum.strip()) < 10:
            errors.append(f"layer {l.get('layer')} needs a summary")
        elif len(lsum) > 300:
            errors.append(f"layer {l.get('layer')} summary must be at most 300 characters")

    # Whole-backlog-dump advisory warning (non-fatal)
    if not errors:
        layer1_count = sum(1 for e in epics if e.get("layer") == 1)
        parallel_tracks = [t for t in tracks if t.get("kind") == "track"]
        cross_track_edges = sum(
            1 for ed in edges
            if epic_by_id[ed["from"]]["track_id"] != epic_by_id[ed["to"]]["track_id"]
        )
        if len(epics) > 10 and (layer1_count / len(epics) >= 0.8 or len(edges) <= 1):
            warnings.append(
                f"Initiative map has {len(epics)} items with {layer1_count} stacked in Layer 1 and only {len(edges)} edge(s). "
                "An Initiative Map should represent one cohesive multi-epic outcome; split each unrelated track/program into its own Initiative Map."
            )
        elif len(parallel_tracks) > 3 and cross_track_edges == 0:
            warnings.append(
                f"Initiative map has {len(parallel_tracks)} tracks with zero cross-track dependencies. "
                "Consider splitting each independent track/program into its own Initiative Map."
            )

    return {"ok": not errors, "errors": errors, "warnings": warnings, "view": json.loads(json.dumps(data))}


def _add_schema_errors(data: dict, res: dict) -> dict:
    """Add problems from the map's own schema file (length limits, patterns, types) not already reported."""
    from .schema_check import schema_errors

    extra = [e for e in schema_errors(data, data.get("template")) if e not in res["errors"]]
    # Legacy v1 and v2 maps have no schema file; they still cannot exceed the epic title limit.
    if data.get("kind") == "epic-map" and data.get("template") in ("epic-map-v1", "epic-map-v2"):
        epic = data.get("epic")
        title = epic.get("title") if isinstance(epic, dict) else None
        if isinstance(title, str):
            from .schema_check import _load
            limit = _load("epic-map-v4")["properties"]["epic"]["properties"]["title"]["maxLength"]
            e = f"epic.title must be at most {limit} characters, got {len(title)}"
            if len(title) > limit and e not in res["errors"]:
                extra.append(e)
    if extra:
        res["errors"] = list(res["errors"]) + extra
        res["ok"] = False
    return res


def check_map(data: dict) -> dict:
    """Dispatch validation for either an epic-map or an initiative-map."""
    if not isinstance(data, dict):
        return _fail(["map file is not an object"])
    kind = data.get("kind")
    if kind == "epic-map":
        return _add_schema_errors(data, check_epic_map(data))
    if kind == "initiative-map":
        return _add_schema_errors(data, check_initiative_map(data))
    return _fail([f"kind must be 'epic-map' or 'initiative-map', got {kind!r}"])
