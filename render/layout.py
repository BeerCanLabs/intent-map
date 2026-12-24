"""Deterministic layout engine for Epic Maps (v3) and Initiative Maps (v1).

Computes dynamic lane label widths, multi-line text wrapping, side-by-side
or stacked multi-card cells, phase column widths, lane band heights, merge wait
bars, and clean curved bezier arrow paths.
"""
from __future__ import annotations

import math

from render.routing import route_edges

MARGIN_X = 24
MARGIN_TOP = 16
MARGIN_BOTTOM = 24
HEADER_H = 38
HEADER_GAP = 16
LANE_GAP = 14
LANE_PAD_Y = 16
LANE_PAD_X = 14
CARD_MIN_W = 224
CARD_GAP_X = 14
CARD_GAP_Y = 12
COL_GAP = 28
MERGE_GATE_GAP = 88
MERGE_HEADER_H = 30
CARD_PAD_X = 12
CARD_PAD_TOP = 10
CARD_PAD_BOTTOM = 12
CARD_HEADER_H = 22
TITLE_LINE_H = 16
TITLE_FONT_SIZE = 12.5
PILL_H = 18


def approx_text_w(text: str, font_size: float = 12.5, bold: bool = False) -> float:
    """Deterministic character-width heuristic for sans-serif UI text."""
    scale = 0.56 if not bold else 0.60
    wide = set("MWQG@%")
    narrow = set("ilI1jtfr.,:;!|()[]' ")
    total = 0.0
    for ch in text:
        if ch in wide:
            total += font_size * (scale + 0.22)
        elif ch in narrow:
            total += font_size * (scale - 0.20)
        elif ch.isupper():
            total += font_size * (scale + 0.08)
        else:
            total += font_size * scale
    return total


def _split_long_words(words: list[str], max_w: float, font_size: float, bold: bool) -> list[str]:
    """Break any single word wider than max_w into pieces that fit."""
    out: list[str] = []
    for w in words:
        while len(w) > 1 and approx_text_w(w, font_size, bold) > max_w:
            k = len(w) - 1
            while k > 1 and approx_text_w(w[:k], font_size, bold) > max_w:
                k -= 1
            out.append(w[:k])
            w = w[k:]
        out.append(w)
    return out


def wrap_text(text: str, max_w: float, font_size: float = 12.5, bold: bool = False, max_lines: int = 4, split_long: bool = False) -> list[str]:
    """Word-wrap text deterministically to fit within max_w pixels."""
    words = (text or "").strip().split()
    if split_long:
        words = _split_long_words(words, max_w, font_size, bold)
    if not words:
        return [""]
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        candidate = f"{cur} {word}"
        if approx_text_w(candidate, font_size, bold) <= max_w:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
            if len(lines) == max_lines - 1:
                break
    remaining_idx = sum(len(l.split()) for l in lines)
    rest = " ".join(words[remaining_idx:])
    if rest:
        if approx_text_w(rest, font_size, bold) > max_w and len(lines) == max_lines - 1:
            while len(rest) > 4 and approx_text_w(rest + "…", font_size, bold) > max_w:
                rest = rest[:-1].rstrip()
            rest = rest + "…"
        lines.append(rest)
    return lines[:max_lines]


SUB_FONT_SIZE = 14.5
SUB_LINE_H = 20
TITLE_BASELINE = 34

# Intent / outcome lead block geometry (relative to the SVG top).
INTENT_BLOCK_TOP = 48
INTENT_PAD_TOP = 9
INTENT_EYEBROW_H = 15
INTENT_PAD_BOTTOM = 11
INTENT_PAD_X = 16
INTENT_ACCENT_W = 4
INTENT_GAP_BELOW = 16


def map_heading(doc: dict) -> tuple[str, str]:
    """Return (title, subtitle) shown in the map header."""
    if doc.get("kind") == "initiative-map":
        init = doc["initiative"]
        return init["title"], (init.get("summary") or f'Initiative {init["id"]} · Informational only — no approval gate')
    ep = doc["epic"]
    ref = f'#{ep["number"]} · ' if ep.get("number") is not None else ""
    return f'{ref}{ep["title"]}', ep.get("outcome", "")


def intent_text_x() -> float:
    return MARGIN_X + INTENT_ACCENT_W + INTENT_PAD_X


def subtitle_lines(doc: dict, total_w: float) -> list[str]:
    """Wrap the intent/outcome statement to the lead block width (never truncated)."""
    _, sub = map_heading(doc)
    max_w = max(240.0, total_w - intent_text_x() - MARGIN_X - INTENT_PAD_X)
    lines = wrap_text(sub, max_w, font_size=SUB_FONT_SIZE, bold=False, max_lines=50)
    return [l for l in lines if l] or [""]


def intent_block_height(n_lines: int) -> int:
    return int(INTENT_PAD_TOP + INTENT_EYEBROW_H + n_lines * SUB_LINE_H + INTENT_PAD_BOTTOM)


def title_block_height(doc: dict, total_w: float, show_pills: bool, show_title: bool) -> int:
    if show_title:
        n = len(subtitle_lines(doc, total_w))
        # Distance from MARGIN_TOP to the phase header row.
        return (INTENT_BLOCK_TOP - MARGIN_TOP) + intent_block_height(n) + INTENT_GAP_BELOW
    return 28 if (show_pills and doc.get("kind", "epic-map") == "epic-map") else 0


def lane_color_map(lanes: list[dict], theme: dict, default_kind: str = "slice") -> dict[str, str]:
    """Accent color for each lane/track id, in lane order (same rule the bands use)."""
    counter: dict[str, int] = {}
    out: dict[str, str] = {}
    for lane in lanes:
        out[lane["id"]] = _lane_color({"kind": lane.get("kind", default_kind)}, counter, theme)
    return out


def _lane_color(lane: dict, index_by_kind: dict[str, int], theme: dict) -> str:
    lanes_palette = theme["colors"]["lanes"]
    kind = lane.get("kind", "slice")
    if kind == "merge":
        return lanes_palette["merge"]
    palette = lanes_palette.get(kind) or lanes_palette["slice"]
    idx = index_by_kind.get(kind, 0)
    index_by_kind[kind] = idx + 1
    return palette[idx % len(palette)]



def _feeding_merge_targets(lanes: list[dict], items: list[dict], edges: list[dict], *, lane_key: str) -> dict[str, set[str]]:
    """Map each non-merge lane_id -> set of merge lane_ids it feeds (directly or transitively)."""
    item_lane = {it["id"]: it[lane_key] for it in items if isinstance(it, dict) and "id" in it}
    merge_ids = {l["id"] for l in lanes if l.get("kind") == "merge"}
    rev: dict[str, list[str]] = {}
    for e in edges:
        rev.setdefault(e.get("to"), []).append(e.get("from"))
    result: dict[str, set[str]] = {}
    for mlid in merge_ids:
        m_items = {it["id"] for it in items if it.get(lane_key) == mlid}
        seen = set(m_items)
        stack = list(m_items)
        while stack:
            cur = stack.pop()
            for prev in rev.get(cur, []):
                if prev not in seen:
                    seen.add(prev)
                    stack.append(prev)
        for did in seen:
            lid = item_lane.get(did)
            if lid and lid != mlid:
                result.setdefault(lid, set()).add(mlid)
    return result


def _lane_display_labels(lanes: list[dict], kind: str) -> dict[str, dict]:
    """Display tag + title for each lane. Post-merge ('merge') lanes are labelled as regular
    slices/tracks continuing the numbering, e.g. 'SLICE 6'."""
    import re
    word = "SLICE" if kind == "epic-map" else "TRACK"
    out: dict[str, dict] = {}
    n = 0
    for lane in lanes:
        n += 1
        name = str(lane.get("name", lane["id"]))
        m = re.match(r"^\s*(?:slice|track|merge)\s*\d*\s*[:.\u00b7-]\s*(.+)$", name, re.IGNORECASE)
        title = m.group(1).strip() if m else name
        out[lane["id"]] = {"tag": f"{word} {n}", "title": title, "stripped": bool(m)}
    return out


def _compute_grid_layout(
    *,
    kind: str,
    doc: dict,
    lanes: list[dict],
    items: list[dict],
    edges: list[dict],
    theme: dict,
    lane_key: str,
    col_key: str,
    title_key: str,
    card_w_std: int,
    min_card_h: int,
    col_prefix: str,
    show_pills: bool,
    show_title: bool,
    closure: dict | None = None,
) -> dict:
    """Unified deterministic layout engine for Epic Maps and Initiative Maps.

    Rule 1: X = phase/layer (strictly 1 card wide, uniform column width);
            Y = parallelism (multiple cards in the same cell stack vertically).
    Rule 2: Merge lanes render as post-merge bands beginning at a vertically
            centered Merge Choke Point gate; feeding lanes terminate at P_merge - 1.
    """
    max_col = max((it[col_key] for it in items), default=1)
    col_list = list(range(1, max_col + 1))

    label_lines_map: dict[str, list[str]] = {}
    max_label_w = 142.0
    for lane in lanes:
        raw_name = lane["name"]
        wrapped = wrap_text(raw_name, 152.0, font_size=13.0, bold=True, max_lines=3)
        label_lines_map[lane["id"]] = wrapped
        if lane.get("kind") != "merge":
            for line in wrapped:
                max_label_w = max(max_label_w, approx_text_w(line, 13.0, bold=True) + 34.0)
    lane_label_w = int(min(188, max(146, math.ceil(max_label_w))))

    kind_counter: dict[str, int] = {}
    lane_colors: dict[str, str] = {}
    for lane in lanes:
        lane_colors[lane["id"]] = _lane_color({"kind": lane.get("kind", "slice" if kind == "epic-map" else "track")}, kind_counter, theme)

    sort_key = (
        (lambda it: (it["demo"], it["id"])) if kind == "epic-map"
        else (lambda it: (it.get("number") if it.get("number") is not None else 999999, it["id"]))
    )
    cells: dict[tuple[str, int], list[dict]] = {}
    for it in sorted(items, key=sort_key):
        cells.setdefault((it[lane_key], it[col_key]), []).append(it)

    # Identify post-merge lanes (kind: merge) that start at col >= 2
    merge_start_col: dict[str, int] = {}
    for lane in lanes:
        if lane.get("kind") == "merge":
            l_cols = [it[col_key] for it in items if it[lane_key] == lane["id"]]
            if l_cols:
                merge_start_col[lane["id"]] = min(l_cols)

    item_col = {it["id"]: it[col_key] for it in items}
    item_lane = {it["id"]: it[lane_key] for it in items}
    incoming_by_target: dict[str, set[str]] = {}
    for e in edges:
        if e["from"] in item_col and e["to"] in item_col:
            incoming_by_target.setdefault(e["to"], set()).add(e["from"])
    join_boundary_cols: set[int] = set()
    join_col_edge_count: dict[int, int] = {}
    for t, srcs in incoming_by_target.items():
        if len(srcs) >= 2 and item_col[t] >= 2:
            if any(item_lane[s] != item_lane[t] for s in srcs):
                c_t = item_col[t]
                join_boundary_cols.add(c_t)
                join_col_edge_count[c_t] = join_col_edge_count.get(c_t, 0) + len(srcs)

    merge_boundary_cols = {c for c in merge_start_col.values() if c >= 2} | join_boundary_cols
    feeding_map = _feeding_merge_targets(lanes, items, edges, lane_key=lane_key)

    # Rule 1: Uniform 1-card-wide column width across all phases/layers
    col_widths: dict[int, int] = {c: card_w_std + LANE_PAD_X * 2 for c in col_list}

    col_x: dict[int, int] = {}
    cursor_x = MARGIN_X + lane_label_w + 16
    for c in col_list:
        if c > 1:
            if c in merge_boundary_cols:
                n_join = join_col_edge_count.get(c, 0)
                gap = max(MERGE_GATE_GAP, 24 + 8 * n_join) if n_join > 10 else MERGE_GATE_GAP
                cursor_x += gap
            else:
                cursor_x += COL_GAP
        col_x[c] = cursor_x
        cursor_x += col_widths[c]
    total_w = cursor_x + MARGIN_X

    card_layout: dict[str, dict] = {}
    item_key = "demo" if kind == "epic-map" else "epic"
    for (lid, c), cell_items in cells.items():
        card_w = col_widths[c] - LANE_PAD_X * 2
        inner_w = card_w - CARD_PAD_X * 2
        for it in cell_items:
            title_lines = wrap_text(it[title_key], inner_w, font_size=TITLE_FONT_SIZE, bold=True, max_lines=6)
            card_h = CARD_PAD_TOP + CARD_HEADER_H + 6 + len(title_lines) * TITLE_LINE_H + CARD_PAD_BOTTOM
            card_h = max(card_h, min_card_h)
            human_rows = human_tag_rows(human_step_tags(it), inner_w) if kind == "epic-map" else []
            card_h += human_rows_height(len(human_rows))
            card_layout[it["id"]] = {
                item_key: it,
                "w": card_w,
                "h": card_h,
                "title_lines": title_lines,
                "human_rows": human_rows,
                "color": lane_colors[lid],
            }

    y = MARGIN_TOP
    title_block_h = title_block_height(doc, total_w, show_pills, show_title)
    y += title_block_h

    header_y = y
    y_grid_start = header_y + HEADER_H + HEADER_GAP

    grid_left = MARGIN_X
    grid_right = total_w - MARGIN_X

    feeding_lanes = [l for l in lanes if not (l.get("kind") == "merge" and merge_start_col.get(l["id"], 0) >= 2)]
    post_merge_lanes = [l for l in lanes if l.get("kind") == "merge" and merge_start_col.get(l["id"], 0) >= 2]

    def _lane_content_h(lid: str) -> int:
        max_h = min_card_h + 4
        for c in col_list:
            cell_items = cells.get((lid, c), [])
            if not cell_items:
                continue
            ch = sum(card_layout[it["id"]]["h"] for it in cell_items) + CARD_GAP_Y * (len(cell_items) - 1)
            max_h = max(max_h, ch)
        return max_h

    # Measure feeding lanes
    feed_heights: dict[str, int] = {}
    for lane in feeding_lanes:
        lid = lane["id"]
        label_h = len(label_lines_map[lid]) * 18 + 20
        feed_heights[lid] = max(_lane_content_h(lid) + LANE_PAD_Y * 2, label_h + 24, 108)

    # Measure post-merge lanes (with top header strip inside band)
    pm_heights: dict[str, int] = {}
    for lane in post_merge_lanes:
        lid = lane["id"]
        pm_heights[lid] = max(_lane_content_h(lid) + MERGE_HEADER_H + LANE_PAD_Y * 2, 128)

    total_feed_h = (
        sum(feed_heights.values()) + LANE_GAP * max(0, len(feeding_lanes) - 1)
        if feeding_lanes else 0
    )
    total_pm_h = (
        sum(pm_heights.values()) + LANE_GAP * max(0, len(post_merge_lanes) - 1)
        if post_merge_lanes else 0
    )

    # Vertically center post-merge lanes against feeding lanes (and vice versa if post-merge is taller)
    feed_y_offset = y_grid_start + (max(0.0, (total_pm_h - total_feed_h) / 2.0) if (feeding_lanes and post_merge_lanes) else 0.0)
    pm_y_offset = y_grid_start + (max(0.0, (total_feed_h - total_pm_h) / 2.0) if (feeding_lanes and post_merge_lanes) else 0.0)

    lane_rects: list[dict] = []

    # Place feeding lanes & their vertically stacked cards
    cur_y = feed_y_offset
    for lane in feeding_lanes:
        lid = lane["id"]
        lh = feed_heights[lid]
        ly = round(cur_y)

        # Feeding lane terminates at the end of P_merge - 1 unless it owns cards in later phases
        max_item_col = max((it[col_key] for it in items if it[lane_key] == lid), default=1)
        fed_merges = [mlid for mlid in feeding_map.get(lid, set()) if merge_start_col.get(mlid, 0) >= 2]
        if fed_merges:
            p_m = min(merge_start_col[mlid] for mlid in fed_merges)
            end_col = max(p_m - 1, max_item_col)
            band_right = col_x[end_col] + col_widths[end_col]
        elif post_merge_lanes:
            # Even if an Initiative Map track has no direct edge into merge, keep it within pre-merge cols if its cards end before merge
            earliest_m = min(merge_start_col[l["id"]] for l in post_merge_lanes)
            end_col = max(earliest_m - 1, max_item_col)
            band_right = (col_x[end_col] + col_widths[end_col]) if end_col < max_col else grid_right
        else:
            band_right = grid_right

        lane_rects.append({
            "lane": lane,
            "x": grid_left,
            "y": ly,
            "w": band_right - grid_left,
            "h": lh,
            "label_w": lane_label_w,
            "label_lines": label_lines_map[lid],
            "color": lane_colors[lid],
            "header_layout": "left",
        })

        for c in col_list:
            cell_items = cells.get((lid, c), [])
            if not cell_items:
                continue
            total_stack_h = sum(card_layout[it["id"]]["h"] for it in cell_items) + CARD_GAP_Y * (len(cell_items) - 1)
            cy = ly + (lh - total_stack_h) // 2
            for it in cell_items:
                info = card_layout[it["id"]]
                info["x"] = col_x[c] + LANE_PAD_X
                info["y"] = cy
                cy += info["h"] + CARD_GAP_Y

        cur_y += lh + LANE_GAP
    feed_bottom = cur_y - LANE_GAP if feeding_lanes else y_grid_start

    # Place vertically centered post-merge lanes & Merge Choke Point gates
    cur_pm_y = pm_y_offset
    for lane in post_merge_lanes:
        lid = lane["id"]
        lh = pm_heights[lid]
        ly = round(cur_pm_y)
        p_m = merge_start_col[lid]
        band_x = col_x[p_m] - 6
        band_w = grid_right - band_x

        lane_rects.append({
            "lane": lane,
            "x": band_x,
            "y": ly,
            "w": band_w,
            "h": lh,
            "label_w": band_w - 24,
            "label_lines": [lane["name"]],
            "color": lane_colors[lid],
            "header_layout": "top",
        })

        cards_area_top = ly + MERGE_HEADER_H
        cards_area_h = lh - MERGE_HEADER_H
        for c in col_list:
            cell_items = cells.get((lid, c), [])
            if not cell_items:
                continue
            total_stack_h = sum(card_layout[it["id"]]["h"] for it in cell_items) + CARD_GAP_Y * (len(cell_items) - 1)
            cy = cards_area_top + (cards_area_h - total_stack_h) // 2
            for it in cell_items:
                info = card_layout[it["id"]]
                info["x"] = col_x[c] + LANE_PAD_X
                info["y"] = cy
                cy += info["h"] + CARD_GAP_Y

        cur_pm_y += lh + LANE_GAP
    pm_bottom = cur_pm_y - LANE_GAP if post_merge_lanes else y_grid_start

    grid_bottom = int(math.ceil(max(feed_bottom, pm_bottom)))
    total_h = grid_bottom + MARGIN_BOTTOM
    closure_layout = None
    if closure:
        closure_layout = _closure_block(closure, grid_left, grid_right - grid_left, grid_bottom + CLOSURE_GAP)
        total_h = int(math.ceil(closure_layout["y"] + closure_layout["h"])) + MARGIN_BOTTOM

    edge_paths, join_nodes = route_edges(
        edges, card_layout, lane_rects, header_y + HEADER_H + 6, grid_bottom
    )

    phase_headers = [
        {
            "phase": c,
            "label": f"{col_prefix} {c}",
            "x": col_x[c],
            "y": header_y,
            "w": col_widths[c],
            "h": HEADER_H,
            "guide_x": col_x[c] + col_widths[c] / 2.0,
        }
        for c in col_list
    ]

    return {
        "kind": kind,
        "width": total_w,
        "height": total_h,
        "title_block_h": title_block_h,
        "subtitle_lines": subtitle_lines(doc, total_w) if show_title else [],
        "header_y": header_y,
        "grid_top": header_y + HEADER_H + 6,
        "grid_bottom": grid_bottom,
        "phase_headers": phase_headers,
        "lanes": lane_rects,
        "merge_bars": [],
        "join_nodes": join_nodes,
        "lane_labels": _lane_display_labels(lanes, kind),
        "cards": [card_layout[it["id"]] for it in sorted(items, key=sort_key)],
        "edges": edge_paths,
        "closure": closure_layout,
    }


CLOSURE_GAP = 28.0
CLOSURE_PAD = 16.0
CLOSURE_LINE_H = 18.0
CLOSURE_LABEL_W = 200.0


def _closure_block(closure: dict, x: float, w: float, y: float) -> dict:
    """Pixel geometry for the epic closure footer: a confirmation block below the slice grid.

    It is not a lane and carries no phase: it lists the exit criteria plus one check and one confirm.
    Text wraps fully (no truncation); validators cap lengths so the block stays readable.
    """
    inner_w = w - 2 * CLOSURE_PAD - CLOSURE_LABEL_W
    title_w = w - 2 * CLOSURE_PAD
    title_line = str(closure.get("title", "Epic closure")) + (f' · {closure["owner"]}' if closure.get("owner") else "")
    title_lines = wrap_text(title_line, title_w, font_size=15.0, bold=True, max_lines=8, split_long=True)
    entries = []
    for crit in closure.get("criteria", []):
        entries.append({"label": "Criterion", "lines": wrap_text(str(crit), inner_w, font_size=13.0, max_lines=12, split_long=True)})
    for key, label in (("check", "Check"), ("confirm", "Confirm")):
        act = closure.get(key) or {}
        entries.append({
            "label": f"{label} ({act.get('execution', '')})",
            "lines": wrap_text(str(act.get("summary", "")), inner_w, font_size=13.0, max_lines=12, split_long=True),
        })
    body_h = sum(len(e["lines"]) * CLOSURE_LINE_H + 20 for e in entries)
    h = CLOSURE_PAD + 16 + len(title_lines) * 20 + body_h + CLOSURE_PAD
    return {
        "x": x, "y": y, "w": w, "h": h,
        "title_lines": title_lines,
        "entries": entries,
    }


def compute_epic_layout(doc: dict, theme: dict, *, show_pills: bool = True, show_title: bool = True) -> dict:
    """Compute full pixel geometry for a validated epic-map-v3 view."""
    return _compute_grid_layout(
        kind="epic-map",
        closure=doc.get("closure"),
        doc=doc,
        lanes=doc["lanes"],
        items=doc["demos"],
        edges=doc.get("edges") or [],
        theme=theme,
        lane_key="lane_id",
        col_key="phase",
        title_key="name",
        card_w_std=CARD_MIN_W,
        min_card_h=76,
        col_prefix="Phase",
        show_pills=show_pills,
        show_title=show_title,
    )


def compute_initiative_layout(doc: dict, theme: dict, *, show_pills: bool = True, show_title: bool = True) -> dict:
    """Compute pixel geometry for an initiative-map-v1 document."""
    return _compute_grid_layout(
        kind="initiative-map",
        doc=doc,
        lanes=doc["tracks"],
        items=doc["epics"],
        edges=doc.get("edges") or [],
        theme=theme,
        lane_key="track_id",
        col_key="layer",
        title_key="title",
        card_w_std=248,
        min_card_h=78,
        col_prefix="Layer",
        show_pills=show_pills,
        show_title=show_title,
    )


# Human gates & actions markers (demos[].human_steps). These are secondary tags placed on their
# own row under the card title, visually separate from the DETERMINISTIC / INTERACTIVE pill.
HUMAN_KIND_ORDER = ("approval", "decision", "manual-action")
HUMAN_KIND_TAG = {"approval": "APPROVAL", "decision": "DECISION", "manual-action": "MANUAL"}
HUMAN_TAG_FONT = 8.5
HUMAN_TAG_H = 15
HUMAN_TAG_GAP = 4
HUMAN_ROW_GAP = 7


def human_steps_of(demo: object) -> list[dict]:
    """Valid-looking human step objects of a demo (empty when absent)."""
    if not isinstance(demo, dict) or not isinstance(demo.get("human_steps"), list):
        return []
    return [h for h in demo["human_steps"] if isinstance(h, dict)]


def human_step_tags(demo: object) -> list[tuple[str, str]]:
    """Return [(kind, label)] compact tags, one per kind present, in a fixed order.

    A single step of a kind reads "APPROVAL"; several read "2 APPROVALS".
    """
    steps = human_steps_of(demo)
    out: list[tuple[str, str]] = []
    for kind in HUMAN_KIND_ORDER:
        n = sum(1 for h in steps if h.get("kind") == kind)
        if n:
            tag = HUMAN_KIND_TAG[kind]
            out.append((kind, tag if n == 1 else f"{n} {tag}S"))
    unknown = [h for h in steps if h.get("kind") not in HUMAN_KIND_ORDER]
    if unknown and not out:
        out.append(("manual-action", "HUMAN"))
    return out


def human_tag_width(label: str) -> float:
    return approx_text_w(label, font_size=HUMAN_TAG_FONT, bold=True) + 12


def human_tag_rows(tags: list[tuple[str, str]], inner_w: float) -> list[list[tuple[str, str]]]:
    """Pack tags into rows that fit the card's inner width."""
    rows: list[list[tuple[str, str]]] = []
    cur: list[tuple[str, str]] = []
    used = 0.0
    for kind, label in tags:
        w = human_tag_width(label)
        if cur and used + HUMAN_TAG_GAP + w > inner_w:
            rows.append(cur)
            cur, used = [], 0.0
        used += (HUMAN_TAG_GAP if cur else 0) + w
        cur.append((kind, label))
    if cur:
        rows.append(cur)
    return rows


def human_rows_height(n_rows: int) -> int:
    return (HUMAN_ROW_GAP + n_rows * HUMAN_TAG_H + (n_rows - 1) * 3) if n_rows else 0
