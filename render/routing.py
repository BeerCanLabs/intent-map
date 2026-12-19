"""Smooth, curved, individually traceable cubic Bezier edge routing.

Every edge renders as a smooth cubic Bezier curve (SVG 'C' commands) with
clearly separated ports and distinct arcs — never collapsing multiple arrows
onto a shared vertical spine, and never passing behind a non-endpoint card.

For Merge Choke Points, feeding edges curve symmetrically from above and below
into distinct arrival nodes on the vertical convergence gate bar, and exit
curves fan cleanly from the right face of the gate bar into the post-merge
starting demos.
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


def route_edges(
    edges: list[dict],
    card_layout: dict[str, dict],
    lanes: list[dict],
    grid_top: float,
    grid_bottom: float,
    merge_gates: list[dict] | None = None,
) -> list[dict]:
    """Route all regular edges plus Merge Choke Point incoming/outgoing curves."""
    valid = [e for e in edges if e["from"] in card_layout and e["to"] in card_layout]
    gates = merge_gates or []
    gate_by_merge_lane = {g["lane_id"]: g for g in gates}

    # Map each card to its lane_id (works for both epic demos and initiative epics)
    card_lane: dict[str, str] = {}
    for cid, c in card_layout.items():
        if "demo" in c:
            card_lane[cid] = c["demo"]["lane_id"]
        elif "epic" in c:
            card_lane[cid] = c["epic"]["track_id"]

    # Partition edges:
    # - merge_in_edges: src not in merge lane, dst in a merge lane that has a choke-point gate
    # - regular_edges: everything else (within-slice, within-merge, or non-gate maps)
    regular_edges: list[tuple[int, dict]] = []
    gate_feeds: dict[str, list[dict]] = {g["lane_id"]: [] for g in gates}
    for idx, e in enumerate(valid):
        dst_lane = card_lane.get(e["to"], "")
        src_lane = card_lane.get(e["from"], "")
        if dst_lane in gate_by_merge_lane and src_lane != dst_lane:
            gate_feeds[dst_lane].append(e)
        else:
            regular_edges.append((idx, e))

    def cy(cid: str) -> float:
        c = card_layout[cid]
        return c["y"] + c["h"] / 2.0

    boxes = {cid: (c["x"], c["y"], c["w"], c["h"]) for cid, c in card_layout.items()}
    gutters = _lane_gutters(lanes, card_layout, grid_top, grid_bottom)

    result: list[dict] = []

    # 1. Route regular edges with spaced ports & smooth cubic Beziers
    incoming: dict[str, list[int]] = {}
    outgoing: dict[str, list[int]] = {}
    for r_i, (_orig_idx, e) in enumerate(regular_edges):
        incoming.setdefault(e["to"], []).append(r_i)
        outgoing.setdefault(e["from"], []).append(r_i)

    in_port: dict[int, float] = {}
    for dst, idxs in incoming.items():
        order = sorted(idxs, key=lambda k: (cy(regular_edges[k][1]["from"]), card_layout[regular_edges[k][1]["from"]]["x"], k))
        ports = _port_positions(card_layout[dst], len(order))
        for k, r_i in enumerate(order):
            in_port[r_i] = ports[k]

    out_port: dict[int, float] = {}
    for src, idxs in outgoing.items():
        order = sorted(idxs, key=lambda k: (cy(regular_edges[k][1]["to"]), card_layout[regular_edges[k][1]["to"]]["x"], k))
        ports = _port_positions(card_layout[src], len(order))
        for k, r_i in enumerate(order):
            out_port[r_i] = ports[k]

    for r_i, (orig_idx, e) in enumerate(regular_edges):
        src, dst = card_layout[e["from"]], card_layout[e["to"]]
        obstacles = [b for cid, b in boxes.items() if cid not in (e["from"], e["to"])]
        x1, y1 = src["x"] + src["w"], out_port[r_i]
        x2, y2 = dst["x"], in_port[r_i]
        if x2 > x1 + 4.0:
            # Slightly vary curvature per fan-out index so curves stay visually distinct
            c_shift = ((r_i % 3) - 1) * 0.04
            d_str, samples = _route_one_curve(
                x1, y1, x2, y2, obstacles, gutters,
                c1_frac=0.48 + c_shift, c2_frac=0.48 - c_shift, spread_idx=r_i,
            )
        else:
            # Fallback for non-rightward target
            s2x, s2y = src["x"] + src["w"] / 2.0, src["y"] + src["h"]
            e2x, e2y = dst["x"] + dst["w"] / 2.0, dst["y"]
            mid_y = (s2y + e2y) / 2.0
            d_str = f"M {s2x:.1f} {s2y:.1f} C {s2x:.1f} {mid_y:.1f}, {e2x:.1f} {mid_y:.1f}, {e2x:.1f} {e2y:.1f}"
            samples = _sample_cubic((s2x, s2y), (s2x, mid_y), (e2x, mid_y), (e2x, e2y))
        result.append({
            "index": orig_idx,
            "from": e["from"],
            "to": e["to"],
            "kind": "regular",
            "label": e.get("label", ""),
            "intent": e.get("intent", ""),
            "points": [[round(px, 1), round(py, 1)] for px, py in samples],
            "d": d_str,
        })

    # 2. Route Merge Choke Point incoming & outgoing curves
    for gate in gates:
        mlid = gate["lane_id"]
        feeds = gate_feeds.get(mlid) or []
        if not feeds:
            continue

        gate_x = gate["x"]
        gate_left = gate_x - gate["w"] / 2.0
        gate_right = gate_x + gate["w"] / 2.0

        # Deduplicate incoming curves by unique feeding card src, collecting all merge targets it feeds
        targets_by_src: dict[str, list[str]] = {}
        sources_by_dst: dict[str, list[str]] = {}
        for e in feeds:
            targets_by_src.setdefault(e["from"], [])
            if e["to"] not in targets_by_src[e["from"]]:
                targets_by_src[e["from"]].append(e["to"])
            sources_by_dst.setdefault(e["to"], [])
            if e["from"] not in sources_by_dst[e["to"]]:
                sources_by_dst[e["to"]].append(e["from"])

        # Order incoming sources top-to-bottom by (cy, -x) so curves funnel symmetrically without crossing
        ordered_srcs = sorted(targets_by_src.keys(), key=lambda cid: (cy(cid), -card_layout[cid]["x"], cid))
        ordered_dsts = sorted(sources_by_dst.keys(), key=lambda cid: (cy(cid), card_layout[cid]["x"], cid))

        # Compute arrival y-coordinates on the vertical gate bar (centered around gate["cy"])
        n_in = len(ordered_srcs)
        min_bar_span = max(gate["min_h"], (n_in - 1) * 18.0 + 24.0)
        # Keep the gate bar compact & centered around the post-merge lane midpoint,
        # spanning at least across the post-merge starting cards
        dst_ys = [cy(d) for d in ordered_dsts]
        ideal_top = min(gate["cy"] - min_bar_span / 2.0, min(dst_ys) - 16.0)
        ideal_bot = max(gate["cy"] + min_bar_span / 2.0, max(dst_ys) + 16.0)
        # Clamp within canvas top/bottom
        bar_top = max(grid_top + 28.0, ideal_top)
        bar_bot = max(bar_top + 48.0, ideal_bot)

        if n_in == 1:
            in_ys = [(bar_top + bar_bot) / 2.0]
        else:
            pad = 12.0
            span = max(16.0, (bar_bot - bar_top) - 2.0 * pad)
            in_ys = [bar_top + pad + span * k / (n_in - 1) for k in range(n_in)]

        gate["y"] = round(bar_top, 1)
        gate["h"] = round(bar_bot - bar_top, 1)
        gate["in_nodes"] = []
        gate["out_nodes"] = []

        # Incoming curves: each feeding card -> its own distinct node on left face of gate bar
        for idx_s, src_id in enumerate(ordered_srcs):
            src = card_layout[src_id]
            x1 = src["x"] + src["w"]
            # If this source also has regular outgoing edges, offset slightly so they don't overlap
            y1 = cy(src_id)
            if src_id in outgoing:
                y1 = min(src["y"] + src["h"] - PORT_INSET, y1 + 8.0)
            x2 = gate_left
            y2 = in_ys[idx_s]
            obstacles = [b for cid, b in boxes.items() if cid != src_id]
            # Vary curvature gently so curves from different phases remain individually traceable
            dx = max(20.0, x2 - x1)
            c1f = 0.52 if dx > 200 else 0.48
            c2f = 0.38 if dx > 200 else 0.48
            d_str, samples = _route_one_curve(
                x1, y1, x2, y2, obstacles, gutters,
                c1_frac=c1f, c2_frac=c2f, spread_idx=idx_s,
            )
            gate["in_nodes"].append({"x": round(x2, 1), "y": round(y2, 1), "from": src_id})
            result.append({
                "index": 10000 + idx_s,
                "from": src_id,
                "to": " ".join(targets_by_src[src_id]),
                "kind": "merge-in",
                "gate_lane": mlid,
                "label": "",
                "intent": "",
                "points": [[round(px, 1), round(py, 1)] for px, py in samples],
                "d": d_str,
            })

        # Outgoing curves: right face of gate bar -> each post-merge starting card
        for idx_d, dst_id in enumerate(ordered_dsts):
            dst = card_layout[dst_id]
            x1 = gate_right
            y2 = cy(dst_id)
            y1 = max(bar_top + 10.0, min(bar_bot - 10.0, y2))
            x2 = dst["x"]
            obstacles = [b for cid, b in boxes.items() if cid != dst_id]
            d_str, samples = _route_one_curve(
                x1, y1, x2, y2, obstacles, gutters,
                c1_frac=0.45, c2_frac=0.45, spread_idx=idx_d,
            )
            gate["out_nodes"].append({"x": round(x1, 1), "y": round(y1, 1), "to": dst_id})
            result.append({
                "index": 20000 + idx_d,
                "from": " ".join(sources_by_dst[dst_id]),
                "to": dst_id,
                "kind": "merge-out",
                "gate_lane": mlid,
                "label": "",
                "intent": "",
                "points": [[round(px, 1), round(py, 1)] for px, py in samples],
                "d": d_str,
            })

    return result
