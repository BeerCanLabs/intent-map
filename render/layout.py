"""Deterministic layout engine for Epic Maps (v3) and Initiative Maps (v1).

Computes dynamic lane label widths, multi-line text wrapping, side-by-side
or stacked multi-card cells, phase column widths, lane band heights, merge wait
bars, and clean curved bezier arrow paths.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import math

from render.routing import route_edges, JOIN_OFFSET, JOIN_R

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
FOOTER_H = 28


def approx_text_w(text: str, font_size: float = 12.5, bold: bool = False, start: float = 0.0) -> float:
    """Deterministic character-width heuristic for sans-serif UI text, added to the width before it (start)."""
    scale = 0.56 if not bold else 0.60
    wide = set("MWQG@%")
    narrow = set("ilI1jtfr.,:;!|()[]' ")
    total = start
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
        start, width = 0, 0.0
        for k, ch in enumerate(w):
            after = approx_text_w(ch, font_size, bold, width)
            if after > max_w and k > start:
                out.append(w[start:k])
                start, after = k, approx_text_w(ch, font_size, bold)
            width = after
        out.append(w[start:])
    return out


def wrap_text(text: str, max_w: float, font_size: float = 12.5, bold: bool = False, max_lines: int = 4, split_long: bool = False) -> list[str]:
    """Word-wrap text deterministically to fit within max_w pixels."""
    words = (text or "").strip().split()
    if split_long:
        words = _split_long_words(words, max_w, font_size, bold)
    if not words:
        return [""]
    lines: list[str] = []
    first, cur_w = 0, approx_text_w(words[0], font_size, bold)
    for idx, word in enumerate(words[1:], start=1):
        candidate_w = approx_text_w(f" {word}", font_size, bold, cur_w)
        if candidate_w <= max_w:
            cur_w = candidate_w
        else:
            lines.append(" ".join(words[first:idx]))
            first, cur_w = idx, approx_text_w(word, font_size, bold)
            if len(lines) == max_lines - 1:
                break
    rest = " ".join(words[first:])
    if rest:
        if approx_text_w(rest, font_size, bold) > max_w and len(lines) == max_lines - 1:
            widths = [0.0]
            for ch in rest:
                widths.append(approx_text_w(ch, font_size, bold, widths[-1]))
            k = len(rest)
            while k > 4 and approx_text_w("…", font_size, bold, widths[k]) > max_w:
                k = len(rest[k - 5:k - 1].rstrip()) + k - 5
            rest = rest[:k] + "…"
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
    # Compact title + legend bar; the visual map starts immediately below,
    # and Intent + Decisions render below the visual map.
    # Grows only when the title wraps or the pills need their own rows.
    from render.header import header_layout

    return header_layout(doc, total_w, show_pills, show_title)["height"]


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

    # Hard-stop gates (human_steps with when == "before") sit on the flow line just left of
    # their demo card. Gutters and the Phase 1 left margin widen only where a gate needs room.
    gate_info: dict[str, dict] = {}
    if kind == "epic-map":
        for it in items:
            steps = human_steps_of(it)
            before = [h for h in steps if h.get("when") == "before" and not is_skipped_acceptance(h)]
            if before:
                label = stop_gate_label(before)
                gate_info[it["id"]] = {"before": before, "label": label, "w": stop_gate_width(label)}
    incoming_ids: dict[str, set[str]] = {}
    for e in edges:
        if e.get("from") in item_col and e.get("to") in item_col and e.get("from") != e.get("to"):
            incoming_ids.setdefault(e["to"], set()).add(e["from"])

    def _gate_arrow_out(gid: str) -> float:
        # Merge targets start their lane inside the post-join run, so leave room for the
        # lane's left border between the gate and the card.
        if len(incoming_ids.get(gid, ())) >= 2:
            return max(GATE_ARROW_OUT, LANE_PAD_X + 10.0)
        return GATE_ARROW_OUT

    def _gate_need(gid: str) -> float:
        return GATE_LINE_IN + gate_info[gid]["w"] + _gate_arrow_out(gid)

    extra_gap_before: dict[int, float] = {}
    join_offsets: dict[str, float] = {}
    phase1_extra = 0.0
    for gid, g in gate_info.items():
        c = item_col[gid]
        n_in = len(incoming_ids.get(gid, ()))
        need = _gate_need(gid)
        if n_in >= 2:
            # Gate sits between the join dot and the card.
            join_offsets[gid] = JOIN_R + GATE_AFTER_JOIN + g["w"] + _gate_arrow_out(gid)
            base_gap = MERGE_GATE_GAP if c in merge_boundary_cols else COL_GAP
            # Keep the room the merge channels had left of the dot: dot moves left by the delta.
            delta = join_offsets[gid] - JOIN_OFFSET
            extra_gap_before[c] = max(extra_gap_before.get(c, 0.0), delta + 4)
        elif n_in == 1:
            base_gap = MERGE_GATE_GAP if c in merge_boundary_cols else COL_GAP
            avail = LANE_PAD_X + base_gap + LANE_PAD_X
            if c > 1 and avail < need + 2 * GATE_CLEAR:
                extra_gap_before[c] = max(extra_gap_before.get(c, 0.0), need + 2 * GATE_CLEAR - avail)
        if n_in == 0 or c == 1 and n_in == 0:
            # Phase 1 / no incoming edge: entry stub on the left edge of the card.
            left_room = (16 + LANE_PAD_X) if c == 1 else (LANE_PAD_X + (MERGE_GATE_GAP if c in merge_boundary_cols else COL_GAP))
            if c == 1:
                if left_room < need + GATE_CLEAR + 4:
                    phase1_extra = max(phase1_extra, need + GATE_CLEAR + 4 - left_room)
            else:
                base_gap = MERGE_GATE_GAP if c in merge_boundary_cols else COL_GAP
                avail = LANE_PAD_X + base_gap + LANE_PAD_X
                if avail < need + 2 * GATE_CLEAR:
                    extra_gap_before[c] = max(extra_gap_before.get(c, 0.0), need + 2 * GATE_CLEAR - avail)
    if phase1_extra:
        col_widths[1] = col_widths[1] + int(math.ceil(phase1_extra))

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
            if extra_gap_before.get(c):
                cursor_x += int(math.ceil(extra_gap_before[c]))
        col_x[c] = cursor_x
        cursor_x += col_widths[c]
    total_w = cursor_x + MARGIN_X

    card_layout: dict[str, dict] = {}
    item_key = "demo" if kind == "epic-map" else "epic"
    for (lid, c), cell_items in cells.items():
        card_w = col_widths[c] - LANE_PAD_X * 2
        if c == 1 and phase1_extra:
            # The Phase 1 column grew only to make room left of its cards; cards keep their width.
            card_w = card_w_std
        inner_w = card_w - CARD_PAD_X * 2
        for it in cell_items:
            title_lines = wrap_text(it[title_key], inner_w, font_size=TITLE_FONT_SIZE, bold=True, max_lines=6)
            card_h = CARD_PAD_TOP + CARD_HEADER_H + 6 + len(title_lines) * TITLE_LINE_H + CARD_PAD_BOTTOM
            card_h = max(card_h, min_card_h)
            dtags = upfront_tags_by_demo(doc).get(it["id"], []) if kind == "epic-map" else []
            if dtags:
                tag_need = sum(dtag_width(t["label"]) + 4 for t in dtags) - 4
                if 12 + approx_text_w(f"Demo {it.get('demo')}", 12.5, bold=True) + 8 + tag_need + 8 + 107 + 10 > card_w:
                    card_h += DTAG_H + 6
            card_layout[it["id"]] = {
                item_key: it,
                "w": card_w,
                "h": card_h,
                "title_lines": title_lines,
                "color": lane_colors[lid],
                **({"dtags": dtags} if dtags else {}),
            }

    y = MARGIN_TOP
    title_block_h = title_block_height(doc, total_w, show_pills, show_title)
    y += title_block_h

    # Visual map always comes first (immediately below title/legend bar).
    # Intent and Decisions render below the visual map.
    upfront_layout = None
    if kind == "epic-map" and upfront_decisions_of(doc):
        upfront_layout = _upfront_block(doc, MARGIN_X, total_w - 2 * MARGIN_X, 0.0)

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
            ch = sum(card_layout[it["id"]]["h"] for it in cell_items)
            for a, b in zip(cell_items, cell_items[1:]):
                ch += max(CARD_GAP_Y, if_needed_extra()) if any(h.get("when") == "if-needed" for h in human_steps_of(a)) else CARD_GAP_Y
            if cell_items and any(h.get("when") == "if-needed" for h in human_steps_of(cell_items[-1])):
                ch += if_needed_extra()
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
            total_stack_h = sum(card_layout[it["id"]]["h"] for it in cell_items)
            for a, b in zip(cell_items, cell_items[1:]):
                total_stack_h += max(CARD_GAP_Y, if_needed_extra()) if any(h.get("when") == "if-needed" for h in human_steps_of(a)) else CARD_GAP_Y
            if cell_items and any(h.get("when") == "if-needed" for h in human_steps_of(cell_items[-1])):
                total_stack_h += if_needed_extra()
            cy = ly + (lh - total_stack_h) // 2
            for it in cell_items:
                info = card_layout[it["id"]]
                info["x"] = col_x[c] + LANE_PAD_X + (int(math.ceil(phase1_extra)) if c == 1 else 0)
                info["y"] = cy
                cy += info["h"] + (max(CARD_GAP_Y, if_needed_extra()) if any(h.get("when") == "if-needed" for h in human_steps_of(it)) else CARD_GAP_Y)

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
            total_stack_h = sum(card_layout[it["id"]]["h"] for it in cell_items)
            for a, b in zip(cell_items, cell_items[1:]):
                total_stack_h += max(CARD_GAP_Y, if_needed_extra()) if any(h.get("when") == "if-needed" for h in human_steps_of(a)) else CARD_GAP_Y
            if cell_items and any(h.get("when") == "if-needed" for h in human_steps_of(cell_items[-1])):
                total_stack_h += if_needed_extra()
            cy = cards_area_top + (cards_area_h - total_stack_h) // 2
            for it in cell_items:
                info = card_layout[it["id"]]
                info["x"] = col_x[c] + LANE_PAD_X + (int(math.ceil(phase1_extra)) if c == 1 else 0)
                info["y"] = cy
                cy += info["h"] + (max(CARD_GAP_Y, if_needed_extra()) if any(h.get("when") == "if-needed" for h in human_steps_of(it)) else CARD_GAP_Y)

        cur_pm_y += lh + LANE_GAP
    pm_bottom = cur_pm_y - LANE_GAP if post_merge_lanes else y_grid_start

    grid_bottom = int(math.ceil(max(feed_bottom, pm_bottom)))
    total_h = grid_bottom + MARGIN_BOTTOM
    closure_layout = None
    if closure:
        closure_layout = _closure_block(closure, grid_left, grid_right - grid_left, grid_bottom + CLOSURE_GAP)
        total_h = int(math.ceil(closure_layout["y"] + closure_layout["h"])) + MARGIN_BOTTOM

    edge_paths, join_nodes = route_edges(
        edges, card_layout, lane_rects, header_y + HEADER_H + 6, grid_bottom,
        join_offsets=join_offsets or None,
    )
    stop_gates, if_needed_markers, edge_cuts = ([], [], {})
    if kind == "epic-map":
        stop_gates, if_needed_markers, edge_cuts = place_human_markers(
            items, card_layout, edge_paths, join_nodes, incoming_ids, gate_info, lane_rects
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
        "stop_gates": stop_gates,
        "if_needed_markers": if_needed_markers,
        "edge_cuts": edge_cuts,
        "phase1_extra": phase1_extra,
        "upfront": upfront_layout,
        "decisions": all_decisions_of(doc) if kind == "epic-map" else [],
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
    for key, label in (("check", "Automated check"), ("confirm", "Human confirmation")):
        act = closure.get(key) or {}
        entries.append({
            "label": label,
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


# Human gates & actions (demos[].human_steps).
# Every human requirement is a work stoppage, so it is never drawn as a badge inside a demo
# card. Steps with when == "before" become bold hard-stop gates on the flow line just before
# the demo card; steps with when == "if-needed" become dashed markers branching off the
# card's bottom edge, outside the card.
HUMAN_KIND_ORDER = ("approval", "decision", "manual-action", "acceptance")
HUMAN_KIND_TAG = {"approval": "APPROVAL", "decision": "DECISION", "manual-action": "MANUAL", "acceptance": "ACCEPTANCE"}

STOP_GATE_H = 22.0
STOP_GATE_FONT = 9.0
STOP_ICON_W = 9.0
GATE_LINE_IN = 12.0     # visible line before the gate
GATE_ARROW_OUT = 16.0   # short arrow from the gate into the card
GATE_AFTER_JOIN = 9.0   # gap between a join dot's edge and the gate
GATE_CLEAR = 6.0        # breathing room between a gate and neighbouring cards

IF_TICK_H = 9.0         # dashed tick from the card's bottom edge down to the marker
IF_MARKER_H = 18.0
IF_CLEAR = 7.0          # clearance below an if-needed marker
IF_MARKER_FONT = 8.5


def human_steps_of(demo: object) -> list[dict]:
    """Valid-looking human step objects of a demo (empty when absent)."""
    if not isinstance(demo, dict) or not isinstance(demo.get("human_steps"), list):
        return []
    return [h for h in demo["human_steps"] if isinstance(h, dict)]


def stop_gate_label(before: list[dict]) -> str:
    """Label for a hard-stop gate: the kind for one step, otherwise "N STOPS"."""
    if len(before) == 1:
        return HUMAN_KIND_TAG.get(str(before[0].get("kind")), "STOP")
    return f"{len(before)} STOPS"


def stop_gate_width(label: str) -> float:
    return round(7 + STOP_ICON_W + 5 + approx_text_w(label, STOP_GATE_FONT, bold=True) + 8, 1)


def if_needed_label(steps: list[dict]) -> str:
    if len(steps) == 1:
        kind = HUMAN_KIND_TAG.get(str(steps[0].get("kind")), "HUMAN").lower()
        return f"if needed · {kind}"
    return f"if needed · {len(steps)}"


def if_needed_width(label: str) -> float:
    return round(8 + approx_text_w(label, IF_MARKER_FONT, bold=True) + 8, 1)


def if_needed_extra() -> float:
    return IF_TICK_H + IF_MARKER_H + IF_CLEAR


def human_step_counts(doc: dict) -> tuple[int, int]:
    """(hard stops, if-needed steps) across all demos of an epic map."""
    hard = cond = 0
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return 0, 0
    for d in doc.get("demos") or []:
        for h in human_steps_of(d):
            if is_skipped_acceptance(h):
                continue
            if h.get("when") == "before":
                hard += 1
            elif h.get("when") == "if-needed":
                cond += 1
    return hard, cond


def stoppage_summary_text(hard: int, cond: int, skipped: int = 0) -> str:
    parts = []
    if hard:
        parts.append(f"{hard} hard stop{'s' if hard != 1 else ''}")
    if cond:
        parts.append(f"{cond} if needed")
    if skipped:
        parts.append(f"{skipped} skipped risk{'s' if skipped != 1 else ''}")
    return " · ".join(parts)


def _step_title_lines(steps: list[dict], heading: str) -> str:
    kind_words = {"approval": "Approval", "decision": "Decision", "manual-action": "Manual action"}
    lines = [heading]
    for h in steps:
        line = f"{kind_words.get(str(h.get('kind')), str(h.get('kind', '')))}: {h.get('summary', '')}"
        if h.get("reason"):
            line += f" (Why: {h['reason']})"
        if h.get("owner"):
            line += f" — Owner: {h['owner']}"
        lines.append(line)
    lines.append("Click to open this demo's details.")
    return "\n".join(lines)


def _truncate_polyline(points: list, x_cut: float) -> list[tuple[float, float]]:
    """Keep the part of a sampled edge path up to x_cut, ending exactly at x_cut."""
    out: list[tuple[float, float]] = []
    for i, (px, py) in enumerate(points):
        if px < x_cut - 0.05:
            out.append((px, py))
            continue
        if i > 0:
            qx, qy = points[i - 1]
            if px != qx:
                t = (x_cut - qx) / (px - qx)
                out.append((x_cut, qy + (py - qy) * t))
            else:
                out.append((x_cut, py))
        break
    return out


def place_human_markers(items, card_layout, edge_paths, join_nodes, incoming_ids, gate_info, lane_rects):
    """Compute stop gates, if-needed markers, and the edge truncations the gates need."""
    stop_gates: list[dict] = []
    if_markers: list[dict] = []
    cuts: dict[int, dict] = {}
    joins_by_target = {j["target"]: j for j in join_nodes}
    ordered = sorted(items, key=lambda it: (it.get("demo", 0), it["id"]))

    for it in ordered:
        cid = it["id"]
        card = card_layout.get(cid)
        if not card:
            continue
        steps = human_steps_of(it)
        n_in = len(incoming_ids.get(cid, ()))
        if cid in gate_info:
            g = gate_info[cid]
            gw = g["w"]
            arrow_out = GATE_ARROW_OUT
            if n_in >= 2 and cid in joins_by_target:
                arrow_out = max(GATE_ARROW_OUT, LANE_PAD_X + 10.0)
            x_right = card["x"] - arrow_out
            x_left = x_right - gw
            incoming = [ep for ep in edge_paths if ep.get("to") == cid and ep.get("kind") in ("direct", "join-out")]
            if n_in >= 2 and cid in joins_by_target:
                y_mid = joins_by_target[cid]["y"]
                placement = "merge"
            elif incoming:
                pts = incoming[0].get("points") or []
                y_mid = pts[-1][1] if pts else card["y"] + card["h"] / 2.0
                placement = "entry"
            else:
                y_mid = card["y"] + card["h"] / 2.0
                placement = "start"
            gate = {
                "target": cid,
                "demo": it.get("demo"),
                "x": round(x_left, 1),
                "y": round(y_mid - STOP_GATE_H / 2.0, 1),
                "w": gw,
                "h": STOP_GATE_H,
                "label": g["label"],
                "placement": placement,
                "count": len(g["before"]),
                "title": _step_title_lines(g["before"], f"Hard stop before Demo {it.get('demo')}: a person must act before this demo can proceed."),
            }
            if placement == "start":
                gate["stub_x"] = round(x_left - GATE_LINE_IN, 1)
            stop_gates.append(gate)
            for ep in incoming:
                pts = ep.get("points") or []
                kept = _truncate_polyline(pts, x_left)
                if len(kept) >= 2:
                    d = "M " + " L ".join(f"{px:.1f} {py:.1f}" for px, py in kept)
                    cuts[ep["index"]] = {"d": d, "y_end": kept[-1][1]}
            gate["arrow_y"] = round(y_mid, 1)

        cond = [h for h in steps if h.get("when") == "if-needed" and not is_skipped_acceptance(h)]
        if cond:
            label = if_needed_label(cond)
            mw = if_needed_width(label)
            mw = min(mw, card["w"] - 8)
            mx = card["x"] + card["w"] - 12 - mw
            tick_x = mx + mw - 14
            my = card["y"] + card["h"] + IF_TICK_H
            if_markers.append({
                "target": cid,
                "demo": it.get("demo"),
                "x": round(mx, 1),
                "y": round(my, 1),
                "w": round(mw, 1),
                "h": IF_MARKER_H,
                "tick_x": round(tick_x, 1),
                "tick_y0": round(card["y"] + card["h"], 1),
                "label": label,
                "count": len(cond),
                "title": _step_title_lines(cond, f"If needed at Demo {it.get('demo')}: work pauses only if this is triggered."),
            })
    return stop_gates, if_markers, cuts


# Upfront decisions (root-level upfront_decisions[]).
# Decisions that must be answered before the map itself is approved. They are drawn as a
# decision table inside the map, below the INTENT block and above the phase headers, and the
# rest of the map shifts down by the table height only when the list is non-empty.
UPFRONT_GAP_ABOVE = 12.0
UPFRONT_GAP_BELOW = 16.0
UPFRONT_PAD_X = 16.0
UPFRONT_PAD_TOP = 12.0
UPFRONT_PAD_BOTTOM = 10.0
UPFRONT_HEAD_H = 24.0
UPFRONT_COLHEAD_H = 20.0
UPFRONT_ROW_PAD_Y = 9.0
UPFRONT_PILL_W = 78.0
UPFRONT_PILL_H = 18.0
UPFRONT_Q_FONT = 13.0
UPFRONT_Q_LINE_H = 17.0
UPFRONT_SMALL_FONT = 11.5
UPFRONT_SMALL_LINE_H = 15.0
UPFRONT_CHIP_H = 18.0
UPFRONT_CHIP_GAP = 6.0
UPFRONT_COL_GAP = 14.0
UPFRONT_CODE_W = 40.0
UPFRONT_STATUS_W = 84.0
UPFRONT_APPLIES_W = 150.0
UPFRONT_ANSWER_W = 230.0
UPFRONT_OWNER_W = 140.0
DTAG_H = 16.0
DTAG_FONT = 9.5


def upfront_decisions_of(doc: object) -> list[dict]:
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return []
    items = doc.get("upfront_decisions")
    if not isinstance(items, list):
        return []
    return [u for u in items if isinstance(u, dict)]


def upfront_code(item: dict, index: int) -> str:
    """Display code of an upfront decision: explicit code, else D1, D2, ... in array order."""
    code = item.get("code")
    return code if isinstance(code, str) and code else f"D{index}"


def upfront_counts(doc: object) -> tuple[int, int]:
    """(open, answered) upfront decisions."""
    items = upfront_decisions_of(doc)
    answered = sum(1 for u in items if u.get("status") == "answered")
    return len(items) - answered, answered


def decisions_summary_text(open_n: int, answered_n: int, inline_n: int = 0) -> str:
    parts: list[str] = []
    if open_n:
        parts.append(f"{open_n} open decision" + ("s" if open_n != 1 else ""))
    elif answered_n:
        parts.append(
            f"{answered_n} answered" if inline_n
            else f"{answered_n}/{answered_n} decision" + ("s" if answered_n != 1 else "") + " answered"
        )
    if inline_n:
        if parts:
            parts.append(f"{inline_n} inline")
        else:
            parts.append(f"{inline_n} inline decision" + ("s" if inline_n != 1 else ""))
    return " · ".join(parts)


def upfront_summary_text(open_n: int, answered_n: int, inline_n: int = 0) -> str:
    return decisions_summary_text(open_n, answered_n, inline_n)


def decision_counts(doc: object) -> tuple[int, int, int]:
    """(open_upfront, answered_upfront, inline_decisions)."""
    open_n, answered_n = upfront_counts(doc)
    inline_n = 0
    if isinstance(doc, dict):
        for d in doc.get("demos") or []:
            for h in human_steps_of(d):
                if h.get("kind") == "decision":
                    inline_n += 1
    return open_n, answered_n, inline_n


def all_decisions_of(doc: object) -> list[dict]:
    """Unified list of all decisions (upfront first, then inline kind=='decision' human steps).

    Each item includes dependencies and expected_input so humans can see upfront decisions
    (no inline dependencies) alongside in-line decisions and what input each requires.
    """
    if not isinstance(doc, dict):
        return []
    demos = [d for d in doc.get("demos") or [] if isinstance(d, dict) and d.get("id")]
    demo_by_id = {d["id"]: d for d in demos}
    incoming: dict[str, list[str]] = {}
    for e in doc.get("edges") or []:
        if isinstance(e, dict) and e.get("from") in demo_by_id and e.get("to") in demo_by_id:
            lst = incoming.setdefault(e["to"], [])
            if e["from"] not in lst:
                lst.append(e["from"])

    rows: list[dict] = []
    for idx, u in enumerate(upfront_decisions_of(doc), start=1):
        code = upfront_code(u, idx)
        answered = u.get("status") == "answered"
        applies = [
            (ref, f"Demo {demo_by_id[ref].get('demo')}")
            for ref in (u.get("applies_to") or [])
            if isinstance(ref, str) and ref in demo_by_id
        ]
        rows.append({
            "scope": "upfront",
            "id": str(u.get("id") or f"upfront-{idx}"),
            "row_id": f"decision-{code}",
            "code": code,
            "status": "answered" if answered else "open",
            "when": "upfront",
            "title": str(u.get("question") or ""),
            "detail": str(u.get("why_needed") or "").strip(),
            "options": [str(o) for o in (u.get("options") or []) if isinstance(o, str) and o.strip()],
            "answer": str(u.get("answer") or "").strip(),
            "dependencies_text": "None (upfront)",
            "dependency_demos": [],
            "expected_input": str(u.get("expected_input") or "").strip(),
            "applies": applies,
            "owner": str(u.get("owner") or "").strip(),
        })

    for d in sorted(demos, key=lambda d: d.get("demo") or 0):
        did = d["id"]
        dnum = d.get("demo")
        for s_idx, h in enumerate(human_steps_of(d), start=1):
            if h.get("kind") != "decision":
                continue
            sid = str(h.get("id") or f"step-{s_idx}")
            when = "before" if h.get("when") == "before" else "if-needed"
            raw_deps = h.get("depends_on")
            dep_demos: list[tuple[str, str]] = []
            if isinstance(raw_deps, list) and raw_deps:
                labels: list[str] = []
                for dep in raw_deps:
                    if not isinstance(dep, str) or not dep.strip():
                        continue
                    if dep in demo_by_id:
                        lbl = f"Demo {demo_by_id[dep].get('demo')}"
                        dep_demos.append((dep, lbl))
                        labels.append(lbl)
                    else:
                        labels.append(dep.strip())
                dep_text = ", ".join(labels) if labels else f"Demo {dnum}"
            else:
                srcs = sorted(incoming.get(did, []), key=lambda s: demo_by_id[s].get("demo") or 0)
                dep_demos = [(s, f"Demo {demo_by_id[s].get('demo')}") for s in srcs]
                if when == "before":
                    dep_text = ("After " + ", ".join(lbl for _, lbl in dep_demos)) if dep_demos else f"Before Demo {dnum}"
                else:
                    if dep_demos:
                        dep_text = f"Demo {dnum} (if needed, after " + ", ".join(lbl for _, lbl in dep_demos) + ")"
                    else:
                        dep_text = f"Demo {dnum} (if needed)"
            reason = str(h.get("reason") or "").strip()
            exp_in = str(h.get("expected_input") or "").strip()
            if exp_in:
                detail = reason
            else:
                exp_in = reason
                detail = ""
            rows.append({
                "scope": "inline",
                "id": sid,
                "row_id": f"decision-inline-{did}-{sid}",
                "code": "",
                "status": "inline",
                "when": when,
                "title": str(h.get("summary") or ""),
                "detail": detail,
                "options": [],
                "answer": "",
                "dependencies_text": dep_text,
                "dependency_demos": dep_demos,
                "expected_input": exp_in,
                "applies": [(did, f"Demo {dnum}")],
                "owner": str(h.get("owner") or "").strip(),
            })
    return rows


def upfront_tags_by_demo(doc: object) -> dict[str, list[dict]]:
    """demo id -> D-number tags for upfront decisions whose applies_to names that demo."""
    out: dict[str, list[dict]] = {}
    for idx, u in enumerate(upfront_decisions_of(doc), start=1):
        applies = u.get("applies_to")
        if not isinstance(applies, list):
            continue
        answered = u.get("status") == "answered"
        code = upfront_code(u, idx)
        for ref in applies:
            if isinstance(ref, str):
                out.setdefault(ref, []).append({
                    "code": code,
                    "label": code if answered else f"{code}?",
                    "status": "answered" if answered else "open",
                    "id": u.get("id"),
                    "question": str(u.get("question", "")),
                    "answer": u.get("answer") if answered else None,
                })
    return out


def dtag_width(label: str) -> float:
    return round(approx_text_w(label, DTAG_FONT, bold=True) + 12, 1)


def is_skipped_acceptance(step: object) -> bool:
    return isinstance(step, dict) and step.get("kind") == "acceptance" and step.get("skippable") is True


def skipped_acceptance_count(doc: object) -> int:
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return 0
    return sum(1 for d in doc.get("demos") or [] for h in human_steps_of(d) if is_skipped_acceptance(h))


def _upfront_block(doc: dict, x: float, w: float, y: float) -> dict | None:
    items = upfront_decisions_of(doc)
    if not items:
        return None
    open_n, answered_n = upfront_counts(doc)
    demos = {d.get("id"): d for d in (doc.get("demos") or []) if isinstance(d, dict)}
    left = x + UPFRONT_PAD_X
    right = x + w - UPFRONT_PAD_X
    wide = w >= 900
    cols: dict[str, dict] = {}
    cx = left
    cols["code"] = {"x": cx, "w": UPFRONT_CODE_W}
    cx += UPFRONT_CODE_W + UPFRONT_COL_GAP
    cols["status"] = {"x": cx, "w": UPFRONT_STATUS_W}
    cx += UPFRONT_STATUS_W + UPFRONT_COL_GAP
    if wide:
        fixed = UPFRONT_APPLIES_W + UPFRONT_ANSWER_W + UPFRONT_OWNER_W + 3 * UPFRONT_COL_GAP
        dec_w = (right - cx) - fixed
        cols["decision"] = {"x": cx, "w": dec_w}
        cx += dec_w + UPFRONT_COL_GAP
        cols["applies"] = {"x": cx, "w": UPFRONT_APPLIES_W}
        cx += UPFRONT_APPLIES_W + UPFRONT_COL_GAP
        cols["answer"] = {"x": cx, "w": UPFRONT_ANSWER_W}
        cx += UPFRONT_ANSWER_W + UPFRONT_COL_GAP
        cols["owner"] = {"x": cx, "w": UPFRONT_OWNER_W}
    else:
        cols["decision"] = {"x": cx, "w": right - cx}
    dec = cols["decision"]
    rows = []
    cy = y + UPFRONT_PAD_TOP + UPFRONT_HEAD_H + UPFRONT_COLHEAD_H
    for idx, u in enumerate(items, start=1):
        answered = u.get("status") == "answered"
        code = upfront_code(u, idx)
        dw = dec["w"]
        q_lines = wrap_text(str(u.get("question", "")), dw, font_size=UPFRONT_Q_FONT, bold=True, max_lines=12, split_long=True)
        why_lines = wrap_text(str(u["why_needed"]), dw, font_size=UPFRONT_SMALL_FONT, max_lines=12, split_long=True) if u.get("why_needed") else []
        chips = []
        chip_rows = 0
        opts = u.get("options") if isinstance(u.get("options"), list) else []
        if opts:
            chx = dec["x"]
            chip_rows = 1
            for opt in opts:
                label = str(opt)
                cw = min(round(approx_text_w(label, 10.5) + 16, 1), dw)
                if chx > dec["x"] and chx + cw > dec["x"] + dw:
                    chx = dec["x"]
                    chip_rows += 1
                chips.append({"label": label, "x": round(chx, 1), "w": cw, "row": chip_rows - 1})
                chx += cw + UPFRONT_CHIP_GAP
        answer = u.get("answer") if answered and isinstance(u.get("answer"), str) and u.get("answer").strip() else None
        applies = []
        for ref in (u.get("applies_to") if isinstance(u.get("applies_to"), list) else []):
            d = demos.get(ref)
            if d is not None:
                applies.append({"id": ref, "demo": d.get("demo"), "label": f"Demo {d.get('demo')}"})
        applies_lines: list[str] = []
        ans_lines: list[str] = []
        owner_lines: list[str] = []
        body_h = len(q_lines) * UPFRONT_Q_LINE_H
        if why_lines:
            body_h += 2 + len(why_lines) * UPFRONT_SMALL_LINE_H
        if chips:
            body_h += 5 + chip_rows * UPFRONT_CHIP_H + (chip_rows - 1) * 4
        if wide:
            if answer:
                ans_lines = wrap_text(str(answer), cols["answer"]["w"], font_size=UPFRONT_SMALL_FONT, bold=True, max_lines=12, split_long=True)
            if u.get("owner"):
                owner_lines = wrap_text(str(u["owner"]), cols["owner"]["w"], font_size=UPFRONT_SMALL_FONT, max_lines=4, split_long=True)
            side_h = max(len(ans_lines) * UPFRONT_SMALL_LINE_H, len(owner_lines) * UPFRONT_SMALL_LINE_H, len(applies) * UPFRONT_SMALL_LINE_H)
            body_h = max(body_h, side_h)
        else:
            if applies:
                applies_lines = ["Applies to: " + ", ".join(a["label"] for a in applies)]
                body_h += 3 + UPFRONT_SMALL_LINE_H
            if answer:
                ans_lines = wrap_text(f"Answer: {answer}", dw, font_size=UPFRONT_SMALL_FONT, bold=True, max_lines=12, split_long=True)
                body_h += 3 + len(ans_lines) * UPFRONT_SMALL_LINE_H
            if u.get("owner"):
                owner_lines = wrap_text(f"Owner: {u['owner']}", dw, font_size=UPFRONT_SMALL_FONT, max_lines=4, split_long=True)
                body_h += 2 + len(owner_lines) * UPFRONT_SMALL_LINE_H
        row_h = UPFRONT_ROW_PAD_Y * 2 + max(body_h, UPFRONT_PILL_H)
        rows.append({
            "index": idx,
            "id": u.get("id"),
            "code": code,
            "status": "answered" if answered else "open",
            "y": round(cy, 1),
            "h": round(row_h, 1),
            "question_lines": q_lines,
            "why_lines": why_lines,
            "chips": chips,
            "chip_rows": chip_rows,
            "answer": answer,
            "answer_lines": ans_lines,
            "owner_lines": owner_lines,
            "applies": applies,
            "applies_lines": applies_lines,
        })
        cy += row_h
    h = (cy - y) + UPFRONT_PAD_BOTTOM
    subtitle = "All plan-level decisions answered." if not open_n else "Answer open plan-level decisions before approving this map."
    return {
        "x": x, "y": round(y, 1), "w": w, "h": round(h, 1),
        "wide": wide,
        "cols": {k: {"x": round(v["x"], 1), "w": round(v["w"], 1)} for k, v in cols.items()},
        "head_y": round(y + UPFRONT_PAD_TOP + UPFRONT_HEAD_H, 1),
        "open": open_n,
        "answered": answered_n,
        "subtitle": subtitle,
        "rows": rows,
    }


# Demo completion tracking (demos[].completed). Progress on an approved map only; it never
# affects classification, card geometry, or routing.
DONE_CHECK_D = 18.0       # diameter of the completed check badge
DONE_CHECK_INSET = 6.0   # gap from the card's right and bottom edges


def completion_tracking_active(doc: object) -> bool:
    """Completion checks are drawn only on approved Epic Maps."""
    if not isinstance(doc, dict) or doc.get("kind", "epic-map") != "epic-map":
        return False
    approval = doc.get("approval")
    return isinstance(approval, dict) and approval.get("state") == "approved"


def demo_is_completed(demo: object) -> bool:
    return isinstance(demo, dict) and demo.get("completed") is True


def completion_counts(doc: object) -> tuple[int, int]:
    """(completed demos, total demos) when tracking is active and at least one demo is done; else (0, total)."""
    demos = [d for d in (doc.get("demos") or []) if isinstance(d, dict)] if isinstance(doc, dict) else []
    if not completion_tracking_active(doc):
        return 0, len(demos)
    return sum(1 for d in demos if demo_is_completed(d)), len(demos)


def completion_summary_text(done: int, total: int) -> str:
    return f"{done}/{total} demos done"


_MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def demo_progress(demo: object) -> dict | None:
    """Return the demo's progress dict when it has a valid live state (in_progress | waiting), else None."""
    if not isinstance(demo, dict):
        return None
    prog = demo.get("progress")
    if isinstance(prog, dict) and prog.get("state") in ("in_progress", "waiting"):
        return prog
    return None


def demo_sign_off(demo: object) -> dict | None:
    """Return the demo's sign_off dict when completed and sign_off has by & at, else None."""
    if not demo_is_completed(demo):
        return None
    so = demo.get("sign_off")
    if isinstance(so, dict) and isinstance(so.get("by"), str) and so["by"].strip() and isinstance(so.get("at"), str) and so["at"].strip():
        return so
    return None


def progress_counts(doc: object) -> tuple[int, int, int, int]:
    """(done, in_progress, waiting, total) when tracking is active on an approved map, else (0, 0, 0, total)."""
    demos = [d for d in (doc.get("demos") or []) if isinstance(d, dict)] if isinstance(doc, dict) else []
    if not completion_tracking_active(doc):
        return 0, 0, 0, len(demos)
    done = sum(1 for d in demos if demo_is_completed(d))
    in_prog = sum(1 for d in demos if not demo_is_completed(d) and (demo_progress(d) or {}).get("state") == "in_progress")
    waiting = sum(1 for d in demos if not demo_is_completed(d) and (demo_progress(d) or {}).get("state") == "waiting")
    return done, in_prog, waiting, len(demos)


def progress_summary_parts(done: int, in_progress: int, waiting: int, total: int) -> list[tuple[str, str]]:
    """Ordered (kind, text) segments for the header count, omitting zeros."""
    parts: list[tuple[str, str]] = []
    if done > 0:
        parts.append(("done", completion_summary_text(done, total)))
    if in_progress > 0:
        parts.append(("in_progress", f"{in_progress} in progress"))
    if waiting > 0:
        parts.append(("waiting", f"{waiting} waiting"))
    return parts


def format_iso_date(value: object) -> str:
    """Format an ISO 8601 date or date-time deterministically as a fixed date like '28 Dec 2026'."""
    if not isinstance(value, str):
        return ""
    s = value.strip()
    if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-":
        try:
            d = date.fromisoformat(s[:10])
            return f"{d.day} {_MONTH_NAMES[d.month - 1]} {d.year}"
        except ValueError:
            pass
    return s


def format_sign_off_summary(so: dict) -> str:
    """Format sign-off summary, e.g. 'Signed off by Maya Chen for the stakeholder team, 28 Dec 2026'."""
    by = str(so.get("by", "")).strip()
    obo = str(so.get("on_behalf_of", "")).strip()
    at_fmt = format_iso_date(so.get("at", ""))
    who = f"{by} for {obo}" if obo else by
    return f"Signed off by {who}, {at_fmt}" if at_fmt else f"Signed off by {who}"


def _since_sort_key(since: object) -> tuple[int, float]:
    """Oldest ISO date/datetime first; missing or unparseable since last."""
    if not isinstance(since, str) or not since.strip():
        return (1, 0.0)
    s = since.strip()
    try:
        if len(s) == 10:
            d = date.fromisoformat(s)
            dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        else:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        return (0, dt.timestamp())
    except ValueError:
        return (1, 0.0)


def waiting_demos_of(doc: object) -> list[tuple[dict, dict]]:
    """Return waiting (demo, progress) pairs on an approved map, longest waiting first (no since last)."""
    if not completion_tracking_active(doc):
        return []
    demos = [d for d in (doc.get("demos") or []) if isinstance(d, dict)] if isinstance(doc, dict) else []
    rows: list[tuple[dict, dict]] = []
    for d in demos:
        if demo_is_completed(d):
            continue
        prog = demo_progress(d)
        if prog and prog.get("state") == "waiting":
            rows.append((d, prog))
    rows.sort(key=lambda pair: (
        _since_sort_key(pair[1].get("since")),
        pair[0].get("demo") if isinstance(pair[0].get("demo"), int) else 9999,
        str(pair[0].get("id", "")),
    ))
    return rows
