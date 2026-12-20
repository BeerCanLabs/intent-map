"""Smooth, curved, individually traceable cubic Bezier edge routing.

Every edge renders as a smooth cubic Bezier curve (SVG 'C' commands) with
clearly separated ports and distinct arcs — never collapsing multiple arrows
onto a shared vertical spine, and never passing behind a non-endpoint card.

Per-target merge points: a target card with exactly one incoming dependency
gets one direct curved arrow. A target card with two or more incoming
dependencies gets one small join node in the gutter just left of the card:
every dependency line of that target curves into that single point, and exactly
one arrow runs from the join node to the target card.
"""
from __future__ import annotations

PORT_INSET = 14.0
CLEAR = 6.0


def _port_positions(card: dict, n: int) -> list[float]:
    top = card["y"] + PORT_INSET
    bot = card["y"] + card["h"] - PORT_INSET
    if n <= 1 or bot <= top:
        return [card["y"] + card["h"] / 2.0]
    return [top + (bot - top) * k / (n - 1) for k in range(n)]


def _eval_cubic(p0: tuple[float, float], p1: tuple[float, float],
                p2: tuple[float, float], p3: tuple[float, float], t: float) -> tuple[float, float]:
    mt = 1.0 - t
    mt2 = mt * mt
    t2 = t * t
    x = mt2 * mt * p0[0] + 3.0 * mt2 * t * p1[0] + 3.0 * mt * t2 * p2[0] + t2 * t * p3[0]
    y = mt2 * mt * p0[1] + 3.0 * mt2 * t * p1[1] + 3.0 * mt * t2 * p2[1] + t2 * t * p3[1]
    return (x, y)


def _sample_cubic(p0: tuple[float, float], p1: tuple[float, float],
                  p2: tuple[float, float], p3: tuple[float, float], steps: int = 24) -> list[tuple[float, float]]:
    return [_eval_cubic(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]


def _hits_any_box(samples: list[tuple[float, float]], boxes: list[tuple[float, float, float, float]], pad: float = 3.0) -> list[tuple[float, float, float, float]]:
    hits: list[tuple[float, float, float, float]] = []
    for box in boxes:
        bx, by, bw, bh = box
        for sx, sy in samples:
            if bx - pad < sx < bx + bw + pad and by - pad < sy < by + bh + pad:
                hits.append(box)
                break
    return hits


def _smooth_s_curve(x1: float, y1: float, x2: float, y2: float, *,
                    c1_frac: float = 0.48, c2_frac: float = 0.48) -> tuple[str, list[tuple[float, float]]]:
    dx = max(12.0, x2 - x1)
    cx1 = x1 + dx * c1_frac
    cx2 = x2 - dx * c2_frac
    p0, p1, p2, p3 = (x1, y1), (cx1, y1), (cx2, y2), (x2, y2)
    d = f"M {x1:.1f} {y1:.1f} C {cx1:.1f} {y1:.1f}, {cx2:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
    return d, _sample_cubic(p0, p1, p2, p3, steps=24)


def _gutter_bypass_curve(
    x1: float, y1: float, x2: float, y2: float,
    obstacles: list[tuple[float, float, float, float]],
    lane_gutters: list[float],
    spread_idx: int = 0,
) -> tuple[str, list[tuple[float, float]]]:
    """Route a smooth multi-segment cubic Bezier through a clear horizontal gutter around blocking cards."""
    # Find candidate horizontal gutter y values that don't intersect obstacles between x1+8 and x2-8
    lo_x, hi_x = min(x1, x2) + 8.0, max(x1, x2) - 8.0
    blocking = [
        b for b in obstacles
        if b[0] < hi_x and b[0] + b[2] > lo_x
    ]
    candidates: list[float] = []
    # Include card-adjacent gutters and lane gutters
    for g in lane_gutters:
        candidates.append(g)
    for (bx, by, bw, bh) in blocking:
        candidates.append(by - 10.0)
        candidates.append(by + bh + 10.0)

    def _clear_at(gy: float) -> bool:
        for (bx, by, bw, bh) in blocking:
            if by - 4.0 < gy < by + bh + 4.0:
                return False
        return True

    mid_y = (y1 + y2) / 2.0
    clear_ys = sorted({round(g, 1) for g in candidates if _clear_at(g)}, key=lambda g: abs(g - mid_y))
    if clear_ys:
        gy = clear_ys[0]
        # Slight vertical spread if multiple curves share the same bypass gutter
        offset = ((spread_idx % 3) - 1) * 3.5
        if _clear_at(gy + offset):
            gy = gy + offset
    else:
        gy = (min(b[1] for b in blocking) - 14.0) if blocking else mid_y

    dx = max(24.0, x2 - x1)
    # Enter gutter near x1 + lead, leave gutter near x2 - trail
    lead = min(56.0, dx * 0.24)
    trail = min(64.0, dx * 0.26)
    mx1 = x1 + lead
    mx2 = x2 - trail
    if mx2 <= mx1 + 8.0:
        mx1 = (x1 + x2) / 2.0 - 4.0
        mx2 = (x1 + x2) / 2.0 + 4.0

    # Segment 1: (x1, y1) -> (mx1, gy)
    c1a = (x1 + (mx1 - x1) * 0.55, y1)
    c1b = (mx1 - (mx1 - x1) * 0.35, gy)
    # Segment 2: (mx1, gy) -> (mx2, gy) gentle horizontal glide
    # Segment 3: (mx2, gy) -> (x2, y2)
    c3a = (mx2 + (x2 - mx2) * 0.35, gy)
    c3b = (x2 - (x2 - mx2) * 0.55, y2)

    d = (
        f"M {x1:.1f} {y1:.1f} "
        f"C {c1a[0]:.1f} {c1a[1]:.1f}, {c1b[0]:.1f} {c1b[1]:.1f}, {mx1:.1f} {gy:.1f} "
        f"L {mx2:.1f} {gy:.1f} "
        f"C {c3a[0]:.1f} {c3a[1]:.1f}, {c3b[0]:.1f} {c3b[1]:.1f}, {x2:.1f} {y2:.1f}"
    )
    pts = (
        _sample_cubic((x1, y1), c1a, c1b, (mx1, gy), steps=12)
        + [(mx2, gy)]
        + _sample_cubic((mx2, gy), c3a, c3b, (x2, y2), steps=12)
    )
    return d, pts


def _lane_gutters(lanes: list[dict], cards: dict[str, dict], grid_top: float, grid_bottom: float) -> list[float]:
    ys: set[float] = set()
    ordered = sorted(lanes, key=lambda l: l["y"])
    if ordered:
        ys.add(round((grid_top + ordered[0]["y"]) / 2.0, 1))
        for i in range(len(ordered) - 1):
            ys.add(round((ordered[i]["y"] + ordered[i]["h"] + ordered[i + 1]["y"]) / 2.0, 1))
        ys.add(round(grid_bottom + 10.0, 1))
    for ln in ordered:
        inside = [c for c in cards.values() if ln["y"] <= c["y"] + c["h"] / 2.0 <= ln["y"] + ln["h"]]
        if inside:
            top = min(c["y"] for c in inside)
            bot = max(c["y"] + c["h"] for c in inside)
            if top - ln["y"] >= 10:
                ys.add(round((ln["y"] + top) / 2.0, 1))
            if ln["y"] + ln["h"] - bot >= 10:
                ys.add(round((bot + ln["y"] + ln["h"]) / 2.0, 1))
            # Also add horizontal gaps between vertically stacked cards in this lane
            by_y = sorted(inside, key=lambda c: c["y"])
            for a, b in zip(by_y, by_y[1:]):
                gap = b["y"] - (a["y"] + a["h"])
                if gap >= 8:
                    ys.add(round((a["y"] + a["h"] + b["y"]) / 2.0, 1))
    return sorted(ys)


def _route_one_curve(
    x1: float, y1: float, x2: float, y2: float,
    obstacles: list[tuple[float, float, float, float]],
    gutters: list[float],
    *,
    c1_frac: float = 0.48,
    c2_frac: float = 0.48,
    spread_idx: int = 0,
) -> tuple[str, list[tuple[float, float]]]:
    d, samples = _smooth_s_curve(x1, y1, x2, y2, c1_frac=c1_frac, c2_frac=c2_frac)
    if not _hits_any_box(samples, obstacles, pad=2.5):
        return d, samples
    return _gutter_bypass_curve(x1, y1, x2, y2, obstacles, gutters, spread_idx=spread_idx)


JOIN_OFFSET = 26.0   # join node center sits this far left of the target card's left edge
JOIN_R = 6.0


def route_edges(
    edges: list[dict],
    card_layout: dict[str, dict],
    lanes: list[dict],
    grid_top: float,
    grid_bottom: float,
) -> tuple[list[dict], list[dict]]:
    """Route dependency curves and per-target join nodes.

    Returns (edge_paths, join_nodes).
    """
    valid = [e for e in edges if e["from"] in card_layout and e["to"] in card_layout]

    def cy(cid: str) -> float:
        c = card_layout[cid]
        return c["y"] + c["h"] / 2.0

    sources_by_target: dict[str, list[str]] = {}
    for e in valid:
        lst = sources_by_target.setdefault(e["to"], [])
        if e["from"] not in lst:
            lst.append(e["from"])
    joined_targets = {t for t, srcs in sources_by_target.items() if len(srcs) >= 2}

    joins: dict[str, dict] = {}
    for t in joined_targets:
        dst = card_layout[t]
        joins[t] = {"target": t, "x": dst["x"] - JOIN_OFFSET, "y": cy(t), "r": JOIN_R,
                    "sources": list(sources_by_target[t])}

    boxes = {cid: (c["x"], c["y"], c["w"], c["h"]) for cid, c in card_layout.items()}
    gutters = _lane_gutters(lanes, card_layout, grid_top, grid_bottom)

    # Outgoing ports on each source card: one per distinct destination point
    # (a direct target, or the join node of a multi-input target).
    out_links: dict[str, list[tuple[str, float]]] = {}
    for e in valid:
        src = e["from"]
        key = ("join:" + e["to"]) if e["to"] in joined_targets else ("card:" + e["to"])
        yv = joins[e["to"]]["y"] if e["to"] in joined_targets else cy(e["to"])
        lst = out_links.setdefault(src, [])
        if key not in [k for k, _ in lst]:
            lst.append((key, yv))
    out_port: dict[tuple[str, str], float] = {}
    for src, lst in out_links.items():
        order = sorted(lst, key=lambda kv: (kv[1], kv[0]))
        ports = _port_positions(card_layout[src], len(order))
        for k, (key, _y) in enumerate(order):
            out_port[(src, key)] = ports[k]

    # Incoming ports for direct single-dependency arrows
    direct_in: dict[str, list[str]] = {}
    for e in valid:
        if e["to"] not in joined_targets:
            direct_in.setdefault(e["to"], [])
            if e["from"] not in direct_in[e["to"]]:
                direct_in[e["to"]].append(e["from"])
    in_port: dict[tuple[str, str], float] = {}
    for dst, srcs in direct_in.items():
        order = sorted(srcs, key=lambda s: (cy(s), card_layout[s]["x"], s))
        ports = _port_positions(card_layout[dst], len(order))
        for k, s in enumerate(order):
            in_port[(dst, s)] = ports[k]

    result: list[dict] = []
    seen: set[tuple[str, str]] = set()
    idx = 0
    for e in valid:
        src_id, dst_id = e["from"], e["to"]
        if (src_id, dst_id) in seen:
            continue
        seen.add((src_id, dst_id))
        src = card_layout[src_id]
        obstacles = [b for cid, b in boxes.items() if cid not in (src_id, dst_id)]
        if dst_id in joined_targets:
            j = joins[dst_id]
            x1 = src["x"] + src["w"]
            y1 = out_port[(src_id, "join:" + dst_id)]
            x2, y2 = j["x"], j["y"]
            c_shift = ((idx % 3) - 1) * 0.04
            d_str, samples = _route_one_curve(x1, y1, x2, y2, obstacles, gutters,
                                              c1_frac=0.50 + c_shift, c2_frac=0.42 - c_shift, spread_idx=idx)
            result.append({
                "index": idx, "from": src_id, "to": dst_id, "kind": "join-in",
                "label": e.get("label", ""), "intent": e.get("intent", ""),
                "points": [[round(px, 1), round(py, 1)] for px, py in samples], "d": d_str,
            })
        else:
            x1 = src["x"] + src["w"]
            y1 = out_port[(src_id, "card:" + dst_id)]
            dst = card_layout[dst_id]
            x2 = dst["x"]
            y2 = in_port[(dst_id, src_id)]
            c_shift = ((idx % 3) - 1) * 0.04
            d_str, samples = _route_one_curve(x1, y1, x2, y2, obstacles, gutters,
                                              c1_frac=0.48 + c_shift, c2_frac=0.48 - c_shift, spread_idx=idx)
            result.append({
                "index": idx, "from": src_id, "to": dst_id, "kind": "direct",
                "label": e.get("label", ""), "intent": e.get("intent", ""),
                "points": [[round(px, 1), round(py, 1)] for px, py in samples], "d": d_str,
            })
        idx += 1

    join_nodes: list[dict] = []
    for t in sorted(joined_targets, key=lambda t: (joins[t]["x"], joins[t]["y"])):
        j = joins[t]
        srcs = sorted(j["sources"], key=lambda s: (cy(s), card_layout[s]["x"], s))
        j["sources"] = srcs
        x1, y1 = j["x"] + JOIN_R - 1.0, j["y"]
        x2 = card_layout[t]["x"]
        d_str = f"M {x1:.1f} {y1:.1f} L {x2:.1f} {y1:.1f}"
        result.append({
            "index": 5000 + len(join_nodes), "from": " ".join(srcs), "to": t, "kind": "join-out",
            "label": "", "intent": "",
            "points": [[round(x1, 1), round(y1, 1)], [round(x2, 1), round(y1, 1)]], "d": d_str,
        })
        join_nodes.append({"target": t, "sources": srcs, "x": round(j["x"], 1), "y": round(j["y"], 1), "r": JOIN_R})
    return result, join_nodes
