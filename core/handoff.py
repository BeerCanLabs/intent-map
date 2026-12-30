"""Handoff-completeness rules for Epic Maps (v0.8.0).

A newly authored Epic Map carries the root marker "handoff": "v1". Marked maps must give every
demo a concrete sample_output and need a current, fully resolved cold_read before approval.
Maps without the marker are existing maps: the new fields stay optional and nothing is required.
"""
from __future__ import annotations

import json
import re

HANDOFF_MARKER = "v1"
SCHEMA_MAX_CHARS = 100_000
SAMPLE_MAX_CHARS = 20_000
SAMPLE_MIN_CHARS = 20

TERM_KEYS = {"term", "definition"}
EDGE_CASE_KEYS = {"case", "expected", "applies_to"}
COLD_READ_KEYS = {"reader", "at", "map_version", "mode", "unavailable_reason", "guesses"}
COLD_READ_MODES = ("fresh_agent", "fresh_session", "unavailable")
GUESS_KEYS = {"question", "where", "resolution", "resolution_kind", "decision"}
RESOLUTION_KINDS = ("resolved", "decision", "left_to_builder")

MODE_LABELS = {
    "fresh_agent": "fresh agent",
    "fresh_session": "separate fresh session",
    "unavailable": "no fresh reader available",
}
SECTION_LABELS = {
    "epic": "Intent", "intent": "Intent", "outcome": "Intent",
    "upfront_decisions": "Decisions", "decisions": "Decisions",
    "shared_contract": "Shared Contract", "defined_terms": "Defined terms",
    "edge_cases": "Edge cases", "closure": "Closure", "lanes": "Slices",
    "phases": "Phases", "edges": "Dependencies", "map": "Whole map", "whole_map": "Whole map",
}

_PLACEHOLDERS = {
    "tbd", "tba", "todo", "to do", "fixme", "xxx", "xx", "x", "n/a", "na", "none", "null", "nil",
    "placeholder", "sample", "sample output", "sample_output", "example", "output", "result",
    "end result", "see above", "see below", "same as above", "as above", "same", "ditto",
    "lorem ipsum", "coming soon", "to be determined", "to be defined", "to be added",
    "fill in", "fill me in", "insert here", "insert sample output here", "insert output here",
    "pending", "unknown", "wip", "work in progress", "not applicable", "foo", "bar", "foo bar",
    "foobar", "test", "stuff", "data", "json", "yaml", "text", "body", "heading", "tbc",
}
_PLACEHOLDER_LEAD = re.compile(
    r"^\s*(?:[\[(<{]\s*)?(tbd|tba|todo|fixme|placeholder|lorem ipsum|to be (?:determined|defined|added|filled)"
    r"|coming soon|insert\b.{0,40}\bhere|fill (?:this )?in)\b",
    re.IGNORECASE,
)
_BRACKET_ONLY = re.compile(r"^\s*(?:<[^<>\n]{1,80}>|\[[^\[\]\n]{1,80}\]|\{\{[^{}\n]{1,80}\}\})\s*$")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def is_marked(doc: object) -> bool:
    return isinstance(doc, dict) and doc.get("handoff") == HANDOFF_MARKER


def _norm(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower().strip(" .:;!?-_*`\"'")


def sample_output_problem(demo: dict) -> str | None:
    """Why a demo's sample_output is not a concrete example of its end result, or None."""
    if "sample_output" not in demo or demo.get("sample_output") is None:
        return "has no sample_output"
    so = demo["sample_output"]
    if not isinstance(so, dict):
        return "sample_output must be an object with heading and body"
    extra = set(so) - {"heading", "body"}
    if extra:
        return f"sample_output has unknown fields: {', '.join(sorted(extra))}"
    heading, body = so.get("heading"), so.get("body")
    if not isinstance(body, str) or not body.strip():
        return "has an empty sample_output body"
    if not isinstance(heading, str) or not heading.strip():
        return "has an empty sample_output heading"
    if len(body) > SAMPLE_MAX_CHARS:
        return f"sample_output body must be at most {SAMPLE_MAX_CHARS} characters, got {len(body)}"
    nb = _norm(body)
    alnum = re.sub(r"[^0-9a-z]+", "", nb)
    if not alnum and not any(ch.isalnum() for ch in body):
        return "sample_output body is only punctuation"
    if nb in _PLACEHOLDERS or _BRACKET_ONLY.match(body):
        return f"sample_output body is a placeholder ({body.strip()[:60]!r})"
    if _PLACEHOLDER_LEAD.match(body) and len(body.strip()) < 200:
        return f"sample_output body is a placeholder ({body.strip()[:60]!r})"
    if _norm(heading) in {"tbd", "tba", "todo", "fixme", "placeholder", "xxx"}:
        return f"sample_output heading is a placeholder ({heading.strip()[:60]!r})"
    if len(body.strip()) < SAMPLE_MIN_CHARS:
        return f"sample_output body is too short to show a concrete result (at least {SAMPLE_MIN_CHARS} characters)"
    for key in ("name", "demo_line", "observable", "value_statement"):
        if nb == _norm(demo.get(key)):
            return f"sample_output body only repeats the demo's {key}"
    return None


def schema_text(value: object) -> str:
    """The full contract schema as text: strings verbatim, structured JSON pretty-printed."""
    if isinstance(value, str):
        return value.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    if isinstance(value, (dict, list)):
        return _compact_json(value, 0)
    return ""


def _compact_json(value: object, depth: int) -> str:
    """Pretty JSON that keeps short objects and arrays on one line."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value or (depth and len(flat) + depth * 2 <= 88):
        return flat
    pad, end = "  " * (depth + 1), "  " * depth
    if isinstance(value, dict):
        items = [f"{pad}{json.dumps(k, ensure_ascii=False)}: {_compact_json(v, depth + 1)}" for k, v in value.items()]
        return "{\n" + ",\n".join(items) + f"\n{end}}}"
    items = [pad + _compact_json(v, depth + 1) for v in value]
    return "[\n" + ",\n".join(items) + f"\n{end}]"


def schema_format_of(item: dict) -> str:
    fmt = item.get("schema_format")
    if isinstance(fmt, str) and fmt.strip():
        return fmt.strip()
    return "json" if isinstance(item.get("schema"), (dict, list)) else "text"


def contract_has_detail(item: object) -> bool:
    return isinstance(item, dict) and ("schema" in item or "schema_url" in item)


def _text(errors: list[str], label: str, value: object, lo: int, hi: int) -> bool:
    if not isinstance(value, str) or len(value.strip()) < lo or len(value) > hi:
        errors.append(f"{label} must be a string of {lo} to {hi} characters")
        return False
    if _CTRL.search(value):
        errors.append(f"{label} contains control characters")
        return False
    return True


def check_contract_detail(item: dict, errors: list[str], is_safe_link) -> None:
    cname = item.get("name")
    label = f"shared_contract {cname!r}"
    if "schema" in item:
        sch = item["schema"]
        if isinstance(sch, str):
            if not sch.strip():
                errors.append(f"{label} schema is empty")
            elif len(sch) > SCHEMA_MAX_CHARS:
                errors.append(f"{label} schema must be at most {SCHEMA_MAX_CHARS} characters, got {len(sch)}; use schema_url for larger schemas")
            elif _CTRL.search(sch):
                errors.append(f"{label} schema contains control characters")
        elif isinstance(sch, (dict, list)):
            if not sch:
                errors.append(f"{label} schema is empty")
            else:
                n = len(json.dumps(sch, ensure_ascii=False))
                if n > SCHEMA_MAX_CHARS:
                    errors.append(f"{label} schema must be at most {SCHEMA_MAX_CHARS} characters, got {n}; use schema_url for larger schemas")
        else:
            errors.append(f"{label} schema must be a JSON object or array, or text such as YAML, SQL, or protobuf")
    if "schema_format" in item:
        _text(errors, f"{label} schema_format", item["schema_format"], 1, 40)
        if "schema" not in item:
            errors.append(f"{label} schema_format needs an inline schema")
    if "schema_url" in item:
        url = item["schema_url"]
        if not isinstance(url, str) or not url.strip() or len(url) > 300:
            errors.append(f"{label} schema_url must be a non-empty string (<= 300 chars)")
        elif url != url.strip() or not is_safe_link(url):
            errors.append(
                f"{label} schema_url {url!r} is not a safe link: use an https:// URL or a relative path "
                "(no javascript:, data:, http:, file:, or protocol-relative // links)"
            )


def _entries(data: dict, key: str, errors: list[str]) -> list:
    if key not in data:
        return []
    items = data[key]
    if not isinstance(items, list):
        errors.append(f"{key} must be a list")
        return []
    if len(items) > 100:
        errors.append(f"{key} may list at most 100 entries")
    return items


def _decision_index(data: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    items = data.get("upfront_decisions")
    if not isinstance(items, list):
        return out
    for idx, u in enumerate(items, start=1):
        if not isinstance(u, dict):
            continue
        code = u.get("code") if isinstance(u.get("code"), str) and u.get("code") else f"D{idx}"
        out[code] = code
        if isinstance(u.get("id"), str):
            out[u["id"]] = code
    return out


def guess_is_resolved(g: dict) -> bool:
    res = g.get("resolution")
    if isinstance(res, str) and res.strip():
        return True
    return resolution_kind_of(g) == "decision" and isinstance(g.get("decision"), str) and bool(g["decision"].strip())


def resolution_kind_of(g: dict) -> str:
    kind = g.get("resolution_kind")
    if kind in RESOLUTION_KINDS:
        return kind
    return "decision" if g.get("decision") else "resolved"


def check_handoff(data: dict, errors: list[str], warnings: list[str], demo_ids: set[str], is_valid_date) -> None:
    if "handoff" in data and data["handoff"] != HANDOFF_MARKER:
        errors.append(f"handoff must be {HANDOFF_MARKER!r} (the marker for a newly authored map), got {data['handoff']!r}")
    marked = is_marked(data)
    approval = data.get("approval") if isinstance(data.get("approval"), dict) else {}
    approved = approval.get("state") == "approved"
    demos = [d for d in data.get("demos") or [] if isinstance(d, dict)]

    if marked:
        decisions = [u for u in data.get("upfront_decisions") or [] if isinstance(u, dict)] if isinstance(data.get("upfront_decisions"), list) else []
        restated = {_norm(u.get(k)) for u in decisions for k in ("answer", "question") if u.get(k)}
        for d in demos:
            who = f"demo {d.get('id')} ({d.get('name')!r})"
            prob = sample_output_problem(d)
            if prob:
                errors.append(
                    f"{who} {prob}. Newly authored maps (handoff: \"v1\") need a concrete sample_output on every demo: "
                    "example data, a record, a manifest, or a step-by-step walkthrough of what appears on screen"
                )
            ac = d.get("acceptance_criteria")
            if isinstance(ac, list):
                for c in ac:
                    if isinstance(c, str) and _norm(c) in restated:
                        warnings.append(f"{who} acceptance criterion only restates a decision; describe the result that can be checked instead")

    seen_terms: set[str] = set()
    for i, t in enumerate(_entries(data, "defined_terms", errors), start=1):
        label = f"defined_terms entry {i}"
        if not isinstance(t, dict):
            errors.append(f"{label} must be an object")
            continue
        extra = set(t) - TERM_KEYS
        if extra:
            errors.append(f"{label} has unknown fields: {', '.join(sorted(extra))}")
        if _text(errors, f"{label} term", t.get("term"), 1, 120):
            key = _norm(t["term"])
            if key in seen_terms:
                errors.append(f"defined term {t['term']!r} is listed twice")
            seen_terms.add(key)
        _text(errors, f"{label} definition", t.get("definition"), 5, 2000)

    for i, e in enumerate(_entries(data, "edge_cases", errors), start=1):
        label = f"edge_cases entry {i}"
        if not isinstance(e, dict):
            errors.append(f"{label} must be an object")
            continue
        extra = set(e) - EDGE_CASE_KEYS
        if extra:
            errors.append(f"{label} has unknown fields: {', '.join(sorted(extra))}")
        _text(errors, f"{label} case", e.get("case"), 3, 1000)
        _text(errors, f"{label} expected", e.get("expected"), 3, 2000)
        if "applies_to" in e:
            applies = e["applies_to"]
            if not isinstance(applies, list) or not applies:
                errors.append(f"{label} applies_to must be a non-empty list of demo ids")
            else:
                for ref in applies:
                    if not isinstance(ref, str) or ref not in demo_ids:
                        errors.append(f"{label} applies_to {ref!r} is not a known demo id")

    gate = errors if approved else warnings
    lead = "Epic is marked approved but " if approved else ""
    if "cold_read" not in data:
        if marked:
            gate.append(
                f"{lead}no cold_read is recorded: before approval, have a fresh reader check only this map "
                "(python3 cli/map.py cold-read <map>) and record what it would have to guess"
            )
        return
    cr = data["cold_read"]
    if not isinstance(cr, dict):
        errors.append("cold_read must be an object")
        return
    extra = set(cr) - COLD_READ_KEYS
    if extra:
        errors.append(f"cold_read has unknown fields: {', '.join(sorted(extra))}")
    _text(errors, "cold_read.reader", cr.get("reader"), 1, 120)
    if not is_valid_date(cr.get("at")):
        errors.append("cold_read.at must be an ISO 8601 date or date-time")
    mv = cr.get("map_version")
    if not isinstance(mv, int) or isinstance(mv, bool) or mv < 1:
        errors.append("cold_read.map_version must be the map version the cold read covered (an integer of 1 or more)")
    elif marked and mv != data.get("version"):
        gate.append(
            f"{lead}cold_read is stale: it covered map version {mv} and this is version {data.get('version')}. "
            "Run a new cold read of this version"
        )
    mode = cr.get("mode", "fresh_agent")
    if mode not in COLD_READ_MODES:
        errors.append("cold_read.mode must be 'fresh_agent', 'fresh_session', or 'unavailable'")
    if mode == "unavailable":
        _text(errors, "cold_read.unavailable_reason", cr.get("unavailable_reason"), 5, 500)
    elif "unavailable_reason" in cr:
        errors.append("cold_read.unavailable_reason only applies when mode is 'unavailable'")
    guesses = cr.get("guesses")
    if not isinstance(guesses, list):
        errors.append("cold_read.guesses must be a list (empty when the reader found nothing to guess)")
        return
    decisions_idx = _decision_index(data)
    unresolved: list[str] = []
    for i, g in enumerate(guesses, start=1):
        label = f"cold_read guess {i}"
        if not isinstance(g, dict):
            errors.append(f"{label} must be an object")
            continue
        extra = set(g) - GUESS_KEYS
        if extra:
            errors.append(f"{label} has unknown fields: {', '.join(sorted(extra))}")
        _text(errors, f"{label} question", g.get("question"), 5, 1000)
        _text(errors, f"{label} where", g.get("where"), 1, 120)
        if "resolution" in g:
            _text(errors, f"{label} resolution", g["resolution"], 3, 2000)
        if "resolution_kind" in g and g["resolution_kind"] not in RESOLUTION_KINDS:
            errors.append(f"{label} resolution_kind must be 'resolved', 'decision', or 'left_to_builder'")
        kind = resolution_kind_of(g)
        if "decision" in g:
            ref = g["decision"]
            if not isinstance(ref, str) or ref not in decisions_idx:
                errors.append(f"{label} decision {ref!r} is not a known upfront_decisions id or code")
            if kind != "decision":
                errors.append(f"{label} decision only applies when resolution_kind is 'decision'")
        elif kind == "decision":
            errors.append(f"{label} resolution_kind 'decision' needs a decision id or code")
        if kind in ("resolved", "left_to_builder") and "resolution_kind" in g and "resolution" not in g:
            what = "the reason it is left to the builder" if kind == "left_to_builder" else "how it was resolved"
            errors.append(f"{label} resolution_kind {kind!r} needs a resolution giving {what}")
        if not guess_is_resolved(g):
            unresolved.append(f"{g.get('where')}: {g.get('question')}")
    if marked and unresolved:
        n = len(unresolved)
        gate.append(
            f"{lead}the cold-read check lists {n} unresolved guess{'es' if n != 1 else ''}: " + "; ".join(unresolved)
        )


def defined_terms_of(doc: object) -> list[dict]:
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return []
    items = doc.get("defined_terms")
    return [t for t in items if isinstance(t, dict)] if isinstance(items, list) else []


def edge_cases_of(doc: object) -> list[dict]:
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return []
    items = doc.get("edge_cases")
    return [e for e in items if isinstance(e, dict)] if isinstance(items, list) else []


def cold_read_of(doc: object) -> dict | None:
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return None
    cr = doc.get("cold_read")
    return cr if isinstance(cr, dict) else None


def demo_labels(doc: dict) -> dict[str, str]:
    return {
        d["id"]: f"Demo {d.get('demo')}"
        for d in doc.get("demos") or [] if isinstance(d, dict) and isinstance(d.get("id"), str)
    }


def where_label(doc: dict, where: object) -> tuple[str | None, str]:
    """(demo id or None, display label) for a cold-read guess location."""
    w = str(where or "")
    labels = demo_labels(doc)
    if w in labels:
        return w, labels[w]
    head = re.split(r"[.\[]", w, maxsplit=1)[0]
    if head in labels:
        return head, labels[head] + w[len(head):]
    if w.lower() in SECTION_LABELS:
        return None, SECTION_LABELS[w.lower()]
    return None, w


def cold_read_rows(doc: dict) -> list[dict]:
    cr = cold_read_of(doc)
    if cr is None:
        return []
    idx = _decision_index(doc)
    rows = []
    for g in cr.get("guesses") or []:
        if not isinstance(g, dict):
            continue
        did, wlabel = where_label(doc, g.get("where"))
        res = str(g.get("resolution") or "")
        kind = resolution_kind_of(g)
        if not guess_is_resolved(g):
            status = "Open"
        elif kind == "decision":
            status = f"Decision {idx.get(str(g.get('decision')), g.get('decision'))}"
        elif kind == "left_to_builder":
            status = "Left to the builder"
        else:
            status = "Resolved"
        rows.append({"demo_id": did, "where": wlabel, "question": str(g.get("question") or ""),
                     "status": status, "resolution": res, "open": status == "Open"})
    return rows


def cold_read_summary(doc: dict, date_text: str) -> str:
    cr = cold_read_of(doc) or {}
    mode = cr.get("mode", "fresh_agent")
    rows = cold_read_rows(doc)
    n = len(rows)
    done = sum(1 for r in rows if not r["open"])
    mv = cr.get("map_version")
    reader = str(cr.get("reader", ""))
    label = MODE_LABELS.get(mode, mode)
    who = reader if label.lower() in reader.lower() else f"{reader} ({label})"
    parts = [f"Map version {mv}", date_text, who]
    if mode == "unavailable":
        parts.append(f"Reason: {cr.get('unavailable_reason', '')}")
    if n or mode != "unavailable":
        parts.append(f"{n} guess{'es' if n != 1 else ''}, {done} resolved" if n else "Nothing to guess")
    if mv != doc.get("version"):
        parts.append(f"Stale: this map is version {doc.get('version')}")
    return " · ".join(p for p in parts if p)
