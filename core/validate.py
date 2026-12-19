"""Full structural, DAG, front-loaded phase, classification, and outcome validator."""
from __future__ import annotations

import json
import re

from .classify import HARNESS_RULE, classify_action, demo_execution
from .convert import v1_to_v3, v2_to_v3
from .derive import longest_chain_depths

_SLUG = re.compile(r"\A[a-z][a-z0-9-]{0,48}\Z")
_STORY = re.compile(r"\A(#[0-9]+|[A-Z][A-Z0-9]+-[0-9]+)\Z")
_NO_USER_FACING = re.compile(r"no\s+(user|client)[\s-]*facing\s+(change|outcome|value)", re.IGNORECASE)

_V3_KEYS = {
    "kind", "template", "version", "epic", "approval", "stories",
    "lanes", "phases", "demos", "edges", "shared_contract",
}
_EPIC_KEYS = {"id", "title", "outcome", "number", "repo", "initiative_ref"}
_DEMO_KEYS = {
    "id", "demo", "name", "lane_id", "phase", "value_statement", "demo_line",
    "observable", "sample_output", "acceptance_criteria", "status", "status_tone",
    "stories", "actions",
}
_ACTION_KEYS = {"id", "summary", "driver", "execution", "surfaces", "intervention", "ambiguous", "human_eyes"}
_INIT_KEYS = {"kind", "template", "version", "initiative", "approval", "layers", "tracks", "epics", "edges"}

NO_APPROVAL_GATE = (
    "An initiative map is informational only and has no approval gate. "
    "Only an epic and its epic map require product-team approval."
)


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def outcome_problem(text: object) -> str | None:
    """Reject missing or non-client-facing outcomes."""
    if not isinstance(text, str) or len(text.strip()) < 10:
        return "epic.outcome must state the client-facing outcome (at least 10 characters)"
    if _NO_USER_FACING.search(text):
        return "epic.outcome cannot say there is no user-facing or client-facing change"
    return None


def _fail(errors: list[str], warnings: list[str] | None = None) -> dict:
    return {"ok": False, "errors": errors, "warnings": warnings or []}


def _check_v3(data: dict, *, cover_stories: bool, require_value_statement: bool) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return _fail(["epic map file is not an object"])

    extra = set(data) - _V3_KEYS
    if extra:
        errors.append(f"unknown top-level fields: {', '.join(sorted(extra))}")
    if data.get("kind") != "epic-map":
        errors.append("kind must be 'epic-map'")
    if data.get("template") != "epic-map-v3":
        errors.append("template must be 'epic-map-v3'")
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
        if approval.get("state") not in ("proposed", "approved"):
            errors.append("approval.state must be 'proposed' or 'approved'")

    lanes = data.get("lanes") if isinstance(data.get("lanes"), list) else []
    phases = data.get("phases") if isinstance(data.get("phases"), list) else []
    demos = data.get("demos") if isinstance(data.get("demos"), list) else []
    edges = data.get("edges") if isinstance(data.get("edges"), list) else []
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
        if not isinstance(lane.get("name"), str) or not lane["name"].strip():
            errors.append(f"lane {lane['id']} needs a name")
        lane_by_id[lane["id"]] = lane
    if errors:
        return _fail(errors, warnings)

    demo_by_id: dict[str, dict] = {}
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
            expected, fired = classify_action(action)
            if action.get("execution") != expected:
                why = " ".join(fired) if fired else HARNESS_RULE
                errors.append(
                    f"action {aid} on demo {did} is {expected}, not {action.get('execution')!r}. {why}"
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
        if not isinstance(edge.get("intent"), str) or len(edge["intent"].strip()) < 10:
            errors.append(f"edge {src} -> {dst} needs an intent stating the behavioral boundary")
    if errors:
        return _fail(errors, warnings)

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
                for req in ("name", "kind", "value_or_signature", "owner_slice", "consumers"):
                    if req not in item:
                        errors.append(f"shared_contract entry missing {req!r}")
                cname = item.get("name")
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

    view = json.loads(json.dumps(data))
    for demo in view["demos"]:
        exec_cls, reasons = demo_execution(demo.get("actions"))
        demo["execution"] = exec_cls
        demo["execution_reasons"] = reasons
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
    if tpl == "epic-map-v3":
        res = _check_v3(data, cover_stories=False, require_value_statement=True)
        res["source_template"] = "epic-map-v3"
        return res
    return _fail(["template must be 'epic-map-v1', 'epic-map-v2', or 'epic-map-v3'"])


def check_initiative_map(data: dict) -> dict:
    """Validate an initiative-map-v1 object."""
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
        if not isinstance(init.get("id"), str) or not _SLUG.fullmatch(init.get("id") or ""):
            errors.append("initiative.id must be a lowercase slug")
        if not isinstance(init.get("title"), str) or len(init.get("title", "").strip()) < 3:
            errors.append("initiative.title is missing")
        if not isinstance(init.get("summary"), str) or len(init.get("summary", "").strip()) < 10:
            errors.append("initiative.summary must describe the outcome")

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
        if tr["id"] in track_by_id:
            errors.append(f"track {tr['id']} is used twice")
        if tr.get("kind") not in ("track", "merge"):
            errors.append(f"track {tr['id']} kind must be 'track' or 'merge'")
        if not isinstance(tr.get("name"), str) or not tr["name"].strip():
            errors.append(f"track {tr['id']} needs a name")
        track_by_id[tr["id"]] = tr

    epic_by_id: dict[str, dict] = {}
    for ep in epics:
        if not isinstance(ep, dict) or not _SLUG.fullmatch(str(ep.get("id") or "")):
            errors.append("each epic needs a lowercase slug id")
            continue
        eid = ep["id"]
        if eid in epic_by_id:
            errors.append(f"epic {eid} is used twice")
        epic_by_id[eid] = ep
        if ep.get("track_id") not in track_by_id:
            errors.append(f"epic {eid} references unknown track_id {ep.get('track_id')!r}")
        if not isinstance(ep.get("title"), str) or len(ep["title"].strip()) < 3:
            errors.append(f"epic {eid} needs a title")
        if not isinstance(ep.get("summary"), str) or len(ep["summary"].strip()) < 10:
            errors.append(f"epic {eid} needs a summary")
        if "approval_state" in ep and ep["approval_state"] not in ("proposed", "approved"):
            errors.append(f"epic {eid} approval_state must be 'proposed' or 'approved'")

    for edge in edges:
        if not isinstance(edge, dict):
            errors.append("each edge must be an object")
            continue
        src, dst = edge.get("from"), edge.get("to")
        if src not in epic_by_id or dst not in epic_by_id:
            errors.append(f"edge {src} -> {dst} must name two epics on this map")
            continue
        if src == dst:
            errors.append(f"epic {src} depends on itself")
        if not isinstance(edge.get("intent"), str) or len(edge["intent"].strip()) < 10:
            errors.append(f"edge {src} -> {dst} needs an intent")
    if errors:
        return _fail(errors, warnings)

    try:
        want = longest_chain_depths(list(epic_by_id), edges)
    except ValueError as exc:
        return _fail([str(exc)], warnings)

    for ep in epics:
        got = ep.get("layer")
        need = want[ep["id"]]
        if got != need:
            errors.append(f"epic {ep['id']} is in layer {got} but front-loaded dependencies require layer {need}")
        tr = track_by_id[ep["track_id"]]
        if tr["kind"] == "merge":
            span = tr.get("span")
            if not (isinstance(span, list) and len(span) == 2 and all(_is_int(n) for n in span)):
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
        if not any(e.get("layer") == l.get("layer") for e in epics):
            errors.append(f"layer {l.get('layer')} has no epic")
        if not isinstance(l.get("summary"), str) or len(l["summary"].strip()) < 10:
            errors.append(f"layer {l.get('layer')} needs a summary")

    return {"ok": not errors, "errors": errors, "warnings": warnings, "view": json.loads(json.dumps(data))}


def check_map(data: dict) -> dict:
    """Dispatch validation for either an epic-map or an initiative-map."""
    if not isinstance(data, dict):
        return _fail(["map file is not an object"])
    kind = data.get("kind")
    if kind == "epic-map":
        return check_epic_map(data)
    if kind == "initiative-map":
        return check_initiative_map(data)
    return _fail([f"kind must be 'epic-map' or 'initiative-map', got {kind!r}"])
