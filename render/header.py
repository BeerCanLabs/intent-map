"""Deterministic layout for the map title and the header pills (v0.10.2).

When the title and the pills fit on one row, the original single-row header is kept
unchanged. Otherwise the title takes the full width at the top, wrapped onto as many
lines as needed, and the pills move to one or more rows below it.
"""
from __future__ import annotations

import math

from core.classify import SYSTEM, USER_FACING

MAP_TITLE_FONT = 18
MAP_TITLE_LINE_H = 24
TITLE_PILL_GAP = 16
PILL_ROW_STEP = 26


def header_pills(doc: dict, show_pills: bool) -> list[dict]:
    """Header pills from left to right. Each gap is the space between a pill and the one to its right."""
    if not show_pills or doc.get("kind", "epic-map") != "epic-map":
        return []
    from render import layout as L
    from render.svg import _pill_width

    pills: list[dict] = []

    def add(key: str, width: float, gap: float) -> None:
        pills.append({"key": key, "width": width, "gap": gap})

    add("system", _pill_width(SYSTEM), 0)
    add("user", _pill_width(USER_FACING), 8)
    gap = 14.0
    hard_n, cond_n = L.human_step_counts(doc)
    skip_n = L.skipped_acceptance_count(doc)
    if hard_n or cond_n or skip_n:
        text = L.stoppage_summary_text(hard_n, cond_n, skip_n)
        icon_w = (15.0 if hard_n else 0.0) + (22.0 if cond_n else 0.0)
        add("stoppage", round(9 + icon_w + L.approx_text_w(text, 10.0, bold=True) + 9, 1), gap)
        gap = 8
    up_open, up_done, inline_n = L.decision_counts(doc)
    if up_open or up_done or inline_n:
        text = L.decisions_summary_text(up_open, up_done, inline_n)
        add("decisions", round(9 + 10 + 5 + L.approx_text_w(text, 10.0, bold=True) + 9, 1), gap)
        gap = 8
    done_n, in_prog_n, wait_n, total_n = L.progress_counts(doc)
    if done_n or in_prog_n or wait_n:
        if in_prog_n == 0 and wait_n == 0:
            text = L.completion_summary_text(done_n, total_n)
            width = round(9 + 11 + 5 + L.approx_text_w(text, 10.0, bold=True) + 9, 1)
        else:
            parts = L.progress_summary_parts(done_n, in_prog_n, wait_n, total_n)
            sep_w = L.approx_text_w(" " + chr(183) + " ", 10.0, bold=True)
            total = sum(L.approx_text_w(txt, 10.0, bold=True) for _, txt in parts)
            total += sep_w * max(0, len(parts) - 1)
            width = round(9 + 11 + 5 + total + 10, 1)
        add("progress", width, gap)
    pills.reverse()
    return pills


# Extra width, in em, for characters that the shared heuristic underestimates
# in the 18px extra-bold (800) map title.
_WIDE_TITLE_EM = {
    "M": 0.90, "W": 0.90, "m": 0.88, "w": 0.75,
    "H": 0.72, "N": 0.72, "&": 0.68, "@": 0.92, "~": 0.66, "1": 0.58,
}


def title_text_w(text: str) -> float:
    """Deterministic title width, based on the renderer's shared text-width heuristic."""
    from render.layout import approx_text_w

    total = approx_text_w(text, MAP_TITLE_FONT, bold=True)
    for ch, minimum in _WIDE_TITLE_EM.items():
        n = text.count(ch)
        if n:
            total += n * max(0.0, minimum * MAP_TITLE_FONT - approx_text_w(ch, MAP_TITLE_FONT, bold=True))
    return total


def wrap_title(title: str, max_w: float) -> list[str]:
    """Wrap a title to max_w without dropping any text; split only words wider than a full line."""


    max_w = max(1.0, float(max_w))
    widths: dict[str, float] = {}

    def cw(ch: str) -> float:
        if ch not in widths:
            widths[ch] = title_text_w(ch)
        return widths[ch]

    pieces: list[str] = []
    for word in str(title).split():
        cur = ""
        cur_w = 0.0
        for ch in word:
            w = cw(ch)
            if cur and cur_w + w > max_w:
                pieces.append(cur)
                cur, cur_w = ch, w
            else:
                cur += ch
                cur_w += w
        if cur:
            pieces.append(cur)

    lines: list[str] = []
    cur = ""
    cur_w = 0.0
    space = cw(" ")
    for piece in pieces:
        pw = sum(cw(ch) for ch in piece)
        if not cur:
            cur, cur_w = piece, pw
        elif cur_w + space + pw <= max_w:
            cur += " " + piece
            cur_w += space + pw
        else:
            lines.append(cur)
            cur, cur_w = piece, pw
    if cur or not lines:
        lines.append(cur)
    return lines


def header_layout(doc: dict, total_w: float, show_pills: bool, show_title: bool) -> dict:
    """Return header geometry. stacked=False means the original header is used as is."""
    from render.layout import MARGIN_X, PILL_H, map_heading

    pills = header_pills(doc, show_pills)
    left = MARGIN_X
    right = total_w - MARGIN_X
    avail = max(1.0, right - left)
    pills_w = sum(p["width"] for p in pills) + sum(p["gap"] for p in pills[:-1])
    title = map_heading(doc)[0] if show_title else ""
    title_w = title_text_w(str(title))

    if show_title:
        needed = title_w + (TITLE_PILL_GAP + pills_w if pills else 0)
        fits = needed <= avail
    else:
        fits = pills_w <= avail
    if fits:
        height = 42 if show_title else (28 if (show_pills and doc.get("kind", "epic-map") == "epic-map") else 0)
        return {"stacked": False, "height": height}

    lines = wrap_title(str(title), avail) if show_title else []
    rows: list[list[dict]] = []
    current: list[dict] = []
    used = 0.0
    for p in pills:
        if current:
            added = current[-1]["gap"] + p["width"]
            if used + added <= avail:
                current.append(p)
                used += added
                continue
            rows.append(current)
        current = [p]
        used = p["width"]
    if current:
        rows.append(current)

    if show_title:
        last_baseline = 34 + (len(lines) - 1) * MAP_TITLE_LINE_H
        pill_y = last_baseline + 14
    else:
        last_baseline = 0
        pill_y = 14

    placed: list[dict] = []
    for i, row in enumerate(rows):
        y = pill_y + i * PILL_ROW_STEP
        x = float(left)
        for j, p in enumerate(row):
            scale = min(1.0, avail / p["width"]) if p["width"] else 1.0
            placed.append({
                "key": p["key"],
                "x": x,
                "right": x + p["width"],
                "y": y,
                "scale": scale,
            })
            x += p["width"] * scale + p["gap"]

    if rows:
        bottom = pill_y + (len(rows) - 1) * PILL_ROW_STEP + PILL_H
        phase_y = bottom + 20
    else:
        phase_y = 58 + (len(lines) - 1) * MAP_TITLE_LINE_H
    return {
        "stacked": True,
        "height": int(math.ceil(phase_y)) - 16,
        "lines": lines,
        "pills": placed,
    }
