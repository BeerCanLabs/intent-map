"""Parallel-demo independence rule for Epic Maps (v0.9.0).

Demos that share a lane and a phase are stacked in parallel in the same cell of the map
(one lane row, one phase column). On the map a blank stack silently claims those demos are
independent, so each of them must say why it can be shown without the others finished
(demos[].independent_because), unless a dependency arrow joins it to another demo in the
same cell.

Newly authored maps (handoff: "v1") fail validation when a parallel demo has neither.
Existing maps without the marker only get a non-blocking warning. A malformed
independent_because is an error on every map.
"""
from __future__ import annotations

import re

FIELD = "independent_because"
REASON_MIN_CHARS = 15
REASON_MAX_CHARS = 240

_PLACEHOLDERS = {
    "tbd", "tba", "tbc", "todo", "to do", "fixme", "xxx", "xx", "x", "n/a", "na", "none", "null", "nil",
    "placeholder", "reason", "independent", "independent demo", "is independent", "they are independent",
    "parallel", "no dependency", "no dependencies", "no deps", "not dependent", "unrelated", "separate",
    "different", "same", "ditto", "see above", "as above", "lorem ipsum", "coming soon",
    "to be determined", "to be defined", "to be added", "fill in", "pending", "unknown", "yes", "no",
    "true", "false", "because", "why", "foo", "bar", "test", "-", "--",
}
_PLACEHOLDER_LEAD = re.compile(
    r"^\s*(?:[\[(<{]\s*)?(tbd|tba|todo|fixme|placeholder|lorem ipsum|to be (?:determined|defined|added|filled)"
    r"|coming soon|insert\b.{0,40}\bhere|fill (?:this )?in)\b",
    re.IGNORECASE,
)
_BRACKET_ONLY = re.compile(r"^\s*(?:<[^<>\n]{1,80}>|\[[^\[\]\n]{1,80}\]|\{\{[^{}\n]{1,80}\}\})\s*$")
_LINE_BREAK = re.compile(r"[\r\n\u0085\u2028\u2029]")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _norm(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower().strip(" .:;,!?-_*`\"'")


def reason_problem(demo: dict) -> str | None:
    """Why a present independent_because is not a usable one-line reason, or None."""
    if FIELD not in demo or demo.get(FIELD) is None:
        return None
    val = demo[FIELD]
    if not isinstance(val, str):
        return f"{FIELD} must be a one-line string"
    if _LINE_BREAK.search(val):
        return f"{FIELD} must be one line (no line breaks)"
    if _CTRL.search(val):
        return f"{FIELD} contains control characters"
    text = val.strip()
    if not text:
        return f"{FIELD} is empty"
    if len(text) > REASON_MAX_CHARS:
        return f"{FIELD} must be at most {REASON_MAX_CHARS} characters, got {len(text)}"
    n = _norm(text)
    if not any(ch.isalnum() for ch in text) or n in _PLACEHOLDERS or _BRACKET_ONLY.match(text):
        return f"{FIELD} is a placeholder ({text[:60]!r})"
    if _PLACEHOLDER_LEAD.match(text):
        return f"{FIELD} is a placeholder ({text[:60]!r})"
    if len(text) < REASON_MIN_CHARS or len(n.split(" ")) < 3:
        return f"{FIELD} is too short to say why this demo can be shown without the others ({text[:60]!r})"
    for key in ("name", "demo_line"):
        if n == _norm(demo.get(key)):
            return f"{FIELD} only repeats the demo's {key}"
    return None


def has_valid_reason(demo: dict) -> bool:
    val = demo.get(FIELD)
    return isinstance(val, str) and bool(val.strip()) and reason_problem(demo) is None


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parallel_cells(data: dict) -> list[tuple[str, int, list[dict]]]:
    """Cells (lane_id, phase) holding 2+ demos, in lane order then phase order."""
    lanes = [l for l in data.get("lanes") or [] if isinstance(l, dict)]
    lane_order = {l.get("id"): i for i, l in enumerate(lanes)}
    cells: dict[tuple[str, int], list[dict]] = {}
    for d in data.get("demos") or []:
        if not isinstance(d, dict) or not isinstance(d.get("lane_id"), str) or not _is_int(d.get("phase")):
            continue
        if not isinstance(d.get("id"), str):
            continue
        cells.setdefault((d["lane_id"], d["phase"]), []).append(d)
    out = [(lid, ph, ds) for (lid, ph), ds in cells.items() if len(ds) >= 2]
    out.sort(key=lambda c: (lane_order.get(c[0], 9999), c[1]))
    return out


def uncovered_parallel_demos(data: dict) -> list[tuple[str, int, list[dict], list[dict]]]:
    """For each parallel cell, the demos that have neither a valid reason nor an arrow inside the cell."""
    edges = [e for e in data.get("edges") or [] if isinstance(e, dict)]
    linked: set[str] = set()
    for lid, ph, ds in parallel_cells(data):
        ids = {d["id"] for d in ds}
        for e in edges:
            src, dst = e.get("from"), e.get("to")
            if src in ids and dst in ids and src != dst:
                linked.add(src)
                linked.add(dst)
    out = []
    for lid, ph, ds in parallel_cells(data):
        missing = [d for d in ds if d["id"] not in linked and not has_valid_reason(d)]
        if missing:
            out.append((lid, ph, ds, missing))
    return out


def _demo_label(d: dict) -> str:
    num = d.get("demo")
    return f"Demo {num} ({d['id']})" if _is_int(num) else f"demo {d['id']}"


def check_independence(data: dict, errors: list[str], warnings: list[str], marked: bool) -> None:
    demos = [d for d in data.get("demos") or [] if isinstance(d, dict)]
    for d in demos:
        prob = reason_problem(d)
        if prob:
            errors.append(f"demo {d.get('id')} {prob}")
    for lid, ph, ds, missing in uncovered_parallel_demos(data):
        names = ", ".join(_demo_label(d) for d in missing)
        stack = ", ".join(_demo_label(d) for d in ds)
        msg = (
            f"{names}: stacked in parallel with {len(ds) - 1} other demo{'s' if len(ds) != 2 else ''} "
            f"in lane {lid!r}, phase {ph} ({stack}), with no dependency arrow between them and no "
            f"{FIELD}. A blank parallel stack claims these demos are independent: add a dependency edge "
            f"if one needs another finished first (then derive moves it to a later phase), or give each "
            f"a one-line {FIELD} saying why it can be shown without the others finished"
        )
        if marked:
            errors.append(msg)
        else:
            warnings.append(msg + " (existing map without the handoff marker: warning only)")
