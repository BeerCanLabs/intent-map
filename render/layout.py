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


def wrap_text(text: str, max_w: float, font_size: float = 12.5, bold: bool = False, max_lines: int = 4) -> list[str]:
    """Word-wrap text deterministically to fit within max_w pixels."""
    words = (text or "").strip().split()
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


def compute_epic_layout(doc: dict, theme: dict, *, show_pills: bool = True, show_title: bool = True) -> dict:
    """Compute full pixel geometry for a validated epic-map-v3 view."""
    lanes = doc["lanes"]
    demos = doc["demos"]
    edges = doc.get("edges") or []
    phases = sorted({d["phase"] for d in demos} | {1})
    max_phase = max(phases)
    phase_list = list(range(1, max_phase + 1))

    label_lines_map: dict[str, list[str]] = {}
    max_label_w = 142.0
    for lane in lanes:
        raw_name = lane["name"]
        wrapped = wrap_text(raw_name, 152.0, font_size=13.0, bold=True, max_lines=3)
        label_lines_map[lane["id"]] = wrapped
        for line in wrapped:
            max_label_w = max(max_label_w, approx_text_w(line, 13.0, bold=True) + 34.0)
    lane_label_w = int(min(188, max(146, math.ceil(max_label_w))))

    kind_counter: dict[str, int] = {}
    lane_colors: dict[str, str] = {}
    for lane in lanes:
        lane_colors[lane["id"]] = _lane_color(lane, kind_counter, theme)

    cells: dict[tuple[str, int], list[dict]] = {}
    for demo in sorted(demos, key=lambda d: (d["demo"], d["id"])):
        cells.setdefault((demo["lane_id"], demo["phase"]), []).append(demo)

    col_widths: dict[int, int] = {}
    for p in phase_list:
        has_two = any(len(cells.get((l["id"], p), [])) == 2 for l in lanes)
        if has_two:
            col_widths[p] = CARD_MIN_W * 2 + CARD_GAP_X + LANE_PAD_X * 2
        else:
            col_widths[p] = CARD_MIN_W + LANE_PAD_X * 2

    col_x: dict[int, int] = {}
    cursor_x = MARGIN_X + lane_label_w + 16
    for p in phase_list:
        col_x[p] = cursor_x
        cursor_x += col_widths[p] + COL_GAP
    total_w = cursor_x - COL_GAP + MARGIN_X

    card_layout: dict[str, dict] = {}
    for (lane_id, p), cell_demos in cells.items():
        n = len(cell_demos)
        if n == 2:
            card_w = (col_widths[p] - LANE_PAD_X * 2 - CARD_GAP_X) // 2
        else:
            card_w = col_widths[p] - LANE_PAD_X * 2
        inner_w = card_w - CARD_PAD_X * 2
        for d in cell_demos:
            title_lines = wrap_text(d["name"], inner_w, font_size=TITLE_FONT_SIZE, bold=True, max_lines=6)
            card_h = CARD_PAD_TOP + CARD_HEADER_H + 6 + len(title_lines) * TITLE_LINE_H + CARD_PAD_BOTTOM
            card_h = max(card_h, 76)
            card_layout[d["id"]] = {
                "demo": d,
                "w": card_w,
                "h": card_h,
                "title_lines": title_lines,
                "color": lane_colors[lane_id],
            }

    y = MARGIN_TOP
    title_block_h = title_block_height(doc, total_w, show_pills, show_title)
    y += title_block_h

    header_y = y
    y += HEADER_H + HEADER_GAP

    lane_rects: list[dict] = []
    merge_bars: list[dict] = []
    grid_left = MARGIN_X
    grid_right = total_w - MARGIN_X

    for lane in lanes:
        lid = lane["id"]
        max_cell_h = 80
        lane_demo_phases: list[int] = []
        for p in phase_list:
            cell_demos = cells.get((lid, p), [])
            if not cell_demos:
                continue
            lane_demo_phases.append(p)
            if len(cell_demos) <= 2:
                cell_h = max(card_layout[d["id"]]["h"] for d in cell_demos)
            else:
                cell_h = sum(card_layout[d["id"]]["h"] for d in cell_demos) + CARD_GAP_Y * (len(cell_demos) - 1)
            max_cell_h = max(max_cell_h, cell_h)

        label_h = len(label_lines_map[lid]) * 18 + 20
        lane_h = max(max_cell_h + LANE_PAD_Y * 2, label_h + 24, 108)
        lane_y = y

        lane_rects.append({
            "lane": lane,
            "x": grid_left,
            "y": lane_y,
            "w": grid_right - grid_left,
            "h": lane_h,
            "label_w": lane_label_w,
            "label_lines": label_lines_map[lid],
            "color": lane_colors[lid],
        })

        # Place dashed wait bar for merge lanes across phases before the first merge demo
        span = lane.get("span")
        if lane.get("kind") == "merge" and span and len(span) == 2:
            p_start = int(span[0])
            first_demo_p = min(lane_demo_phases) if lane_demo_phases else int(span[1]) + 1
            wait_end = min(int(span[1]), first_demo_p - 1)
            if p_start <= wait_end and p_start in col_x and wait_end in col_x:
                bar_x = col_x[p_start] + LANE_PAD_X
                bar_right = col_x[wait_end] + col_widths[wait_end] - LANE_PAD_X
                rail_h = 24
                bar_y = lane_y + (lane_h - rail_h) // 2
                rail_w = max(80, bar_right - bar_x)
                nodes = [col_x[p] + col_widths[p] / 2.0 for p in range(p_start, wait_end + 1) if p in col_x]
                nodes = [n for n in nodes if bar_x + 6 <= n <= bar_x + rail_w - 6]
                merge_bars.append({
                    "lane_id": lid,
                    "x": bar_x,
                    "y": bar_y,
                    "w": rail_w,
                    "h": rail_h,
                    "cy": lane_y + lane_h / 2.0,
                    "nodes": nodes,
                    "color": lane_colors[lid],
                    "label": lane.get("span_label") or "Wait for earlier slices to finish",
                })

        for p in phase_list:
            cell_demos = cells.get((lid, p), [])
            if not cell_demos:
                continue
            if len(cell_demos) == 1:
                info = card_layout[cell_demos[0]["id"]]
                info["x"] = col_x[p] + LANE_PAD_X
                info["y"] = lane_y + (lane_h - info["h"]) // 2
            elif len(cell_demos) == 2:
                x0 = col_x[p] + LANE_PAD_X
                for idx, d in enumerate(cell_demos):
                    info = card_layout[d["id"]]
                    info["x"] = x0 + idx * (info["w"] + CARD_GAP_X)
                    info["y"] = lane_y + (lane_h - info["h"]) // 2
            else:
                total_stack_h = sum(card_layout[d["id"]]["h"] for d in cell_demos) + CARD_GAP_Y * (len(cell_demos) - 1)
                cy = lane_y + (lane_h - total_stack_h) // 2
                for d in cell_demos:
                    info = card_layout[d["id"]]
                    info["x"] = col_x[p] + LANE_PAD_X
                    info["y"] = cy
                    cy += info["h"] + CARD_GAP_Y

        y += lane_h + LANE_GAP

    grid_bottom = y - LANE_GAP
    total_h = grid_bottom + MARGIN_BOTTOM

    edge_paths = route_edges(edges, card_layout, lane_rects, header_y + HEADER_H + 6, grid_bottom)

    phase_headers = [
        {
            "phase": p,
            "label": f"Phase {p}",
            "x": col_x[p],
            "y": header_y,
            "w": col_widths[p],
            "h": HEADER_H,
            "guide_x": col_x[p] + col_widths[p] / 2.0,
        }
        for p in phase_list
    ]

    return {
        "kind": "epic-map",
        "width": total_w,
        "height": total_h,
        "title_block_h": title_block_h,
        "subtitle_lines": subtitle_lines(doc, total_w) if show_title else [],
        "header_y": header_y,
        "grid_top": header_y + HEADER_H + 6,
        "grid_bottom": grid_bottom,
        "phase_headers": phase_headers,
        "lanes": lane_rects,
        "merge_bars": merge_bars,
        "cards": [card_layout[d["id"]] for d in sorted(demos, key=lambda d: (d["demo"], d["id"]))],
        "edges": edge_paths,
    }


def _compute_edges(edges: list[dict], card_layout: dict[str, dict]) -> list[dict]:
    """Compute clean bezier curves between cards that route around intermediate cards."""
    incoming: dict[str, list[dict]] = {}
    outgoing: dict[str, list[dict]] = {}
    valid_edges = [e for e in edges if e["from"] in card_layout and e["to"] in card_layout]

    for e in valid_edges:
        incoming.setdefault(e["to"], []).append(e)
        outgoing.setdefault(e["from"], []).append(e)

    for dst, lst in incoming.items():
        lst.sort(key=lambda e: (card_layout[e["from"]]["y"], card_layout[e["from"]]["x"]))
    for src, lst in outgoing.items():
        lst.sort(key=lambda e: (card_layout[e["to"]]["y"], card_layout[e["to"]]["x"]))

    all_cards = list(card_layout.items())

    def has_card_between_same_row(src_id: str, dst_id: str, src: dict, dst: dict) -> bool:
        for cid, c in all_cards:
            if cid in (src_id, dst_id):
                continue
            if abs((c["y"] + c["h"] / 2.0) - (src["y"] + src["h"] / 2.0)) < 24:
                if c["x"] >= src["x"] + src["w"] - 4 and c["x"] + c["w"] <= dst["x"] + 4:
                    return True
        return False

    def has_right_neighbor_same_row(src_id: str, src: dict) -> bool:
        for cid, c in all_cards:
            if cid == src_id:
                continue
            if abs((c["y"] + c["h"] / 2.0) - (src["y"] + src["h"] / 2.0)) < 24:
                if 0 < (c["x"] - (src["x"] + src["w"])) < 48:
                    return True
        return False

    paths: list[dict] = []
    for idx, e in enumerate(valid_edges):
        src_id, dst_id = e["from"], e["to"]
        src = card_layout[src_id]
        dst = card_layout[dst_id]

        out_list = outgoing[src_id]
        in_list = incoming[dst_id]
        out_i = out_list.index(e)
        in_i = in_list.index(e)

        def port_y(card: dict, i: int, total: int) -> float:
            if total <= 1:
                return card["y"] + card["h"] / 2.0
            span = card["h"] * 0.48
            start = card["y"] + (card["h"] - span) / 2.0
            return start + span * (i / (total - 1))

        same_y = abs((src["y"] + src["h"] / 2.0) - (dst["y"] + dst["h"] / 2.0)) < 12

        x1 = src["x"] + src["w"]
        y1 = port_y(src, out_i, len(out_list))
        x2 = dst["x"]
        y2 = port_y(dst, in_i, len(in_list))
        dx = x2 - x1

        if dx <= 8:
            x1 = src["x"] + src["w"] / 2.0
            y1 = src["y"] + src["h"]
            x2 = dst["x"] + dst["w"] / 2.0
            y2 = dst["y"]
            mid_y = (y1 + y2) / 2.0
            d_str = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {mid_y:.1f}, {x2:.1f} {mid_y:.1f}, {x2:.1f} {y2:.1f}"
        elif same_y and has_card_between_same_row(src_id, dst_id, src, dst):
            # Arch cleanly above intermediate card(s) in the same lane
            x1 = src["x"] + src["w"] * 0.82
            y1 = src["y"]
            x2 = dst["x"] + dst["w"] * 0.18
            y2 = dst["y"]
            arch_y = min(src["y"], dst["y"]) - 28.0
            c1x = x1 + (x2 - x1) * 0.25
            c2x = x2 - (x2 - x1) * 0.25
            d_str = f"M {x1:.1f} {y1:.1f} C {c1x:.1f} {arch_y:.1f}, {c2x:.1f} {arch_y:.1f}, {x2:.1f} {y2:.1f}"
        elif not same_y and dst["y"] > src["y"] and has_right_neighbor_same_row(src_id, src):
            # Exit from bottom of source card when another card sits immediately to its right
            x1 = src["x"] + src["w"] * 0.62
            y1 = src["y"] + src["h"]
            c1x = x1 + 14.0
            c1y = y2
            c2x = x2 - 42.0
            c2y = y2
            d_str = f"M {x1:.1f} {y1:.1f} C {c1x:.1f} {c1y:.1f}, {c2x:.1f} {c2y:.1f}, {x2:.1f} {y2:.1f}"
        elif not same_y and dx > 260:
            # Cross-lane arrow skipping 1+ columns: glide across open space in source lane,
            # then drop cleanly in the gutter just before the target column
            gutter_x = x2 - 22.0
            d_str = f"M {x1:.1f} {y1:.1f} C {gutter_x:.1f} {y1:.1f}, {gutter_x - 8.0:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
        else:
            bend = max(24.0, min(dx * 0.45, 96.0))
            d_str = f"M {x1:.1f} {y1:.1f} C {x1 + bend:.1f} {y1:.1f}, {x2 - bend:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"

        paths.append({
            "index": idx,
            "from": src_id,
            "to": dst_id,
            "label": e.get("label", ""),
            "intent": e.get("intent", ""),
            "d": d_str,
        })
    return paths


def compute_initiative_layout(doc: dict, theme: dict, *, show_pills: bool = True, show_title: bool = True) -> dict:
    """Compute pixel geometry for an initiative-map-v1 document."""
    tracks = doc["tracks"]
    epics = doc["epics"]
    edges = doc.get("edges") or []
    max_layer = max((e["layer"] for e in epics), default=1)
    layer_list = list(range(1, max_layer + 1))

    label_lines_map: dict[str, list[str]] = {}
    max_label_w = 136.0
    for tr in tracks:
        wrapped = wrap_text(tr["name"], 156.0, font_size=13.0, bold=True, max_lines=3)
        label_lines_map[tr["id"]] = wrapped
        for line in wrapped:
            max_label_w = max(max_label_w, approx_text_w(line, 13.0, bold=True) + 34.0)
    lane_label_w = int(min(192, max(148, math.ceil(max_label_w))))

    kind_counter: dict[str, int] = {}
    track_colors: dict[str, str] = {}
    for tr in tracks:
        track_colors[tr["id"]] = _lane_color({"kind": tr.get("kind", "track")}, kind_counter, theme)

    cells: dict[tuple[str, int], list[dict]] = {}
    for ep in epics:
        cells.setdefault((ep["track_id"], ep["layer"]), []).append(ep)

    card_w_std = 248
    col_widths: dict[int, int] = {}
    for layer in layer_list:
        has_multi = any(len(cells.get((tr["id"], layer), [])) >= 2 for tr in tracks)
        if has_multi:
            col_widths[layer] = card_w_std * 2 + CARD_GAP_X + LANE_PAD_X * 2
        else:
            col_widths[layer] = card_w_std + LANE_PAD_X * 2

    col_x: dict[int, int] = {}
    cursor_x = MARGIN_X + lane_label_w + 16
    for layer in layer_list:
        col_x[layer] = cursor_x
        cursor_x += col_widths[layer] + COL_GAP
    total_w = cursor_x - COL_GAP + MARGIN_X

    card_layout: dict[str, dict] = {}
    for (tid, layer), cell_epics in cells.items():
        n = len(cell_epics)
        cw = (col_widths[layer] - LANE_PAD_X * 2 - CARD_GAP_X) // 2 if n >= 2 else (col_widths[layer] - LANE_PAD_X * 2)
        inner_w = cw - CARD_PAD_X * 2
        for ep in cell_epics:
            title_lines = wrap_text(ep["title"], inner_w, font_size=TITLE_FONT_SIZE, bold=True, max_lines=6)
            card_h = CARD_PAD_TOP + CARD_HEADER_H + 6 + len(title_lines) * TITLE_LINE_H + CARD_PAD_BOTTOM
            card_h = max(card_h, 78)
            card_layout[ep["id"]] = {
                "epic": ep,
                "w": cw,
                "h": card_h,
                "title_lines": title_lines,
                "color": track_colors[tid],
            }

    y = MARGIN_TOP
    title_block_h = title_block_height(doc, total_w, show_pills, show_title)
    y += title_block_h

    header_y = y
    y += HEADER_H + HEADER_GAP

    lane_rects: list[dict] = []
    merge_bars: list[dict] = []
    grid_left = MARGIN_X
    grid_right = total_w - MARGIN_X

    for tr in tracks:
        tid = tr["id"]
        max_cell_h = 84
        track_layers: list[int] = []
        for layer in layer_list:
            cell_epics = cells.get((tid, layer), [])
            if not cell_epics:
                continue
            track_layers.append(layer)
            if len(cell_epics) == 1:
                cell_h = card_layout[cell_epics[0]["id"]]["h"]
            else:
                row_heights = [
                    max(card_layout[ep["id"]]["h"] for ep in cell_epics[i:i + 2])
                    for i in range(0, len(cell_epics), 2)
                ]
                cell_h = sum(row_heights) + CARD_GAP_Y * (len(row_heights) - 1)
            max_cell_h = max(max_cell_h, cell_h)

        label_h = len(label_lines_map[tid]) * 18 + 20
        lane_h = max(max_cell_h + LANE_PAD_Y * 2, label_h + 24, 112)
        lane_y = y

        lane_rects.append({
            "lane": {"id": tid, "name": tr["name"], "kind": tr.get("kind", "track")},
            "x": grid_left,
            "y": lane_y,
            "w": grid_right - grid_left,
            "h": lane_h,
            "label_w": lane_label_w,
            "label_lines": label_lines_map[tid],
            "color": track_colors[tid],
        })

        span = tr.get("span")
        if tr.get("kind") == "merge" and span and len(span) == 2:
            l_start = int(span[0])
            first_l = min(track_layers) if track_layers else int(span[1]) + 1
            wait_end = min(int(span[1]), first_l - 1)
            if l_start <= wait_end and l_start in col_x and wait_end in col_x:
                bar_x = col_x[l_start] + LANE_PAD_X
                bar_right = col_x[wait_end] + col_widths[wait_end] - LANE_PAD_X
                rail_h = 24
                bar_y = lane_y + (lane_h - rail_h) // 2
                rail_w = max(80, bar_right - bar_x)
                nodes = [col_x[l] + col_widths[l] / 2.0 for l in range(l_start, wait_end + 1) if l in col_x]
                nodes = [n for n in nodes if bar_x + 6 <= n <= bar_x + rail_w - 6]
                merge_bars.append({
                    "lane_id": tid,
                    "x": bar_x,
                    "y": bar_y,
                    "w": rail_w,
                    "h": rail_h,
                    "cy": lane_y + lane_h / 2.0,
                    "nodes": nodes,
                    "color": track_colors[tid],
                    "label": tr.get("span_label") or "Wait for earlier tracks to finish",
                })

        for layer in layer_list:
            cell_epics = cells.get((tid, layer), [])
            if not cell_epics:
                continue
            if len(cell_epics) == 1:
                info = card_layout[cell_epics[0]["id"]]
                info["x"] = col_x[layer] + LANE_PAD_X
                info["y"] = lane_y + (lane_h - info["h"]) // 2
            else:
                x0 = col_x[layer] + LANE_PAD_X
                rows = [cell_epics[i:i + 2] for i in range(0, len(cell_epics), 2)]
                row_heights = [max(card_layout[ep["id"]]["h"] for ep in row) for row in rows]
                total_grid_h = sum(row_heights) + CARD_GAP_Y * (len(rows) - 1)
                cy = lane_y + (lane_h - total_grid_h) // 2
                for row, rh in zip(rows, row_heights):
                    for col_idx, ep in enumerate(row):
                        info = card_layout[ep["id"]]
                        info["x"] = x0 + col_idx * (info["w"] + CARD_GAP_X)
                        info["y"] = cy + (rh - info["h"]) // 2
                    cy += rh + CARD_GAP_Y

        y += lane_h + LANE_GAP

    grid_bottom = y - LANE_GAP
    total_h = grid_bottom + MARGIN_BOTTOM

    edge_paths = route_edges(edges, card_layout, lane_rects, header_y + HEADER_H + 6, grid_bottom)
    phase_headers = [
        {
            "phase": layer,
            "label": f"Layer {layer}",
            "x": col_x[layer],
            "y": header_y,
            "w": col_widths[layer],
            "h": HEADER_H,
            "guide_x": col_x[layer] + col_widths[layer] / 2.0,
        }
        for layer in layer_list
    ]

    return {
        "kind": "initiative-map",
        "width": total_w,
        "height": total_h,
        "title_block_h": title_block_h,
        "subtitle_lines": subtitle_lines(doc, total_w) if show_title else [],
        "header_y": header_y,
        "grid_top": header_y + HEADER_H + 6,
        "grid_bottom": grid_bottom,
        "phase_headers": phase_headers,
        "lanes": lane_rects,
        "merge_bars": merge_bars,
        "cards": [card_layout[ep["id"]] for ep in epics],
        "edges": edge_paths,
    }
