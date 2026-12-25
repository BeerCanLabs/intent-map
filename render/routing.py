"""Deterministic edge routing: smooth Bezier direct edges and straight, elbowed merge lines.

Every edge is built from smooth cubic segments (SVG 'C' commands) with clearly
separated ports — never collapsing multiple arrows onto a shared vertical spine.

Per-target merge points: a target card with exactly one incoming dependency
gets one direct smooth cubic Bezier arrow. A target card with two or more incoming
dependencies gets one small join node in the gutter just left of the card:
every dependency line (merge line) of that target ends at that single point, and
exactly one arrow runs from the join node to the target card.
Rendering rules for merge (join) lines, enforced by tests/test_join_routing_rules.py,
tests/test_merge_line_exits.py, tests/test_merge_line_overlap.py and
tests/test_multiphase_merge_routing.py:
  - A merge line exits straight east out of its source card when that horizontal run is
    clear, takes rounded elbows into a separated vertical channel in the local gutter just
    before that target's join dot, and curves into the dot.
  - Channels are ordered so lines stay parallel without bundling or crossing; no two share
    a vertical or run on top of each other.
  - Merge lines always move forward: they never run backward, left of their source card's
    right edge, including from Phase 2+ source cards to Phase 3+ merge targets.
  - Lines from the same source card stay separate, each with its own exit port and
    horizontal run. Source ports are ordered so merge lines never cross the direct arrows
    from the same card.
  - A merge line never enters another feeding slice's band (only its own source slice),
    never crosses any card (including its own source card and intermediate cards inside a
    multi-phase merge lane), never crosses the merge lane's label text, and keeps the
    tested clearance from unrelated cards.
  - In a multi-phase merge lane the join dot sits just left of its target card inside the
    lane rather than on the outer lane perimeter; lines may pass through empty lane margin
    to reach it without touching cards or labels.
These are rendering rules only. They do not decide which dependencies a map contains.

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


def _rect_lane_for_y(y: float, feed_rects: list[dict]) -> dict | None:
    """Feeding lane band whose vertical extent contains y, or None."""
    for r in feed_rects:
        if r["y"] <= y <= r["y"] + r["h"]:
            return r
    return None


JOIN_OFFSET = 26.0   # join node center sits this far left of the target card's left edge
JOIN_R = 6.0



def _horiz_cubic(x0: float, x1: float, y: float, steps: int = 16) -> tuple[str, list[tuple[float, float]]]:
    dx = x1 - x0
    c1x = x0 + dx / 3.0
    c2x = x0 + 2.0 * dx / 3.0
    d = f"C {c1x:.1f} {y:.1f}, {c2x:.1f} {y:.1f}, {x1:.1f} {y:.1f}"
    pts = [(x0 + dx * i / steps, y) for i in range(steps + 1)]
    return d, pts


def _vert_cubic(x: float, y0: float, y1: float, steps: int = 16) -> tuple[str, list[tuple[float, float]]]:
    dy = y1 - y0
    c1y = y0 + dy / 3.0
    c2y = y0 + 2.0 * dy / 3.0
    d = f"C {x:.1f} {c1y:.1f}, {x:.1f} {c2y:.1f}, {x:.1f} {y1:.1f}"
    pts = [(x, y0 + dy * i / steps) for i in range(steps + 1)]
    return d, pts


def _elbow_drop_path(
    x1: float,
    y1: float,
    step_x: float,
    yc: float,
    slot_x: float,
    x2: float,
    y2: float,
) -> tuple[str, list[tuple[float, float]]]:
    """Build a smooth cubic-only path: optional step to yc, straight horizontal run to slot_x,
    rounded 90-deg elbow, vertical channel at slot_x, and quarter-ellipse into (x2, y2)."""
    k = 0.552
    cmds: list[str] = [f"M {x1:.1f} {y1:.1f}"]
    samples: list[tuple[float, float]] = [(x1, y1)]

    if abs(yc - y1) > 0.5 and step_x > x1 + 1.0:
        d_step, s_step = _smooth_s_curve(x1, y1, step_x, yc, c1_frac=0.55, c2_frac=0.45)
        cmds.append(d_step[d_step.index("C "):])
        samples.extend(s_step[1:])
        hx0 = step_x
    else:
        hx0 = x1
        yc = y1

    dy = y2 - yc
    ady = abs(dy)
    if ady < 1.0:
        d_h, s_h = _horiz_cubic(hx0, x2, yc, steps=20)
        cmds.append(d_h)
        samples.extend(s_h[1:])
        return " ".join(cmds), samples

    s = 1.0 if dy >= 0.0 else -1.0
    dx_in = max(0.0, slot_x - hx0)
    dx_out = max(1.0, x2 - slot_x)
    r1 = min(14.0, dx_in * 0.45, ady * 0.35)
    r2 = min(ady - r1, max(12.0, min(ady * 0.48, dx_out * 0.85)))

    elbow_start_x = slot_x - r1
    if elbow_start_x - hx0 > 0.5:
        d_h, s_h = _horiz_cubic(hx0, elbow_start_x, yc, steps=20)
        cmds.append(d_h)
        samples.extend(s_h[1:])

    ya = yc + s * r1
    if r1 > 0.5:
        p0 = (elbow_start_x, yc)
        p1 = (elbow_start_x + r1 * k, yc)
        p2 = (slot_x, yc + s * r1 * (1.0 - k))
        p3 = (slot_x, ya)
        cmds.append(f"C {p1[0]:.1f} {p1[1]:.1f}, {p2[0]:.1f} {p2[1]:.1f}, {p3[0]:.1f} {p3[1]:.1f}")
        samples.extend(_sample_cubic(p0, p1, p2, p3, steps=10)[1:])
    else:
        ya = yc

    yb = y2 - s * r2
    if abs(yb - ya) > 0.5:
        d_v, s_v = _vert_cubic(slot_x, ya, yb, steps=max(8, int(abs(yb - ya) / 8.0) + 1))
        cmds.append(d_v)
        samples.extend(s_v[1:])
    else:
        yb = ya

    # Quarter-ellipse turn from vertical at (slot_x, yb) horizontally into (x2, y2)
    q0 = (slot_x, yb)
    q1 = (slot_x, yb + s * (y2 - yb) * s * k)
    q2 = (x2 - dx_out * (1.0 - k), y2)
    q3 = (x2, y2)
    cmds.append(f"C {q1[0]:.1f} {q1[1]:.1f}, {q2[0]:.1f} {q2[1]:.1f}, {q3[0]:.1f} {q3[1]:.1f}")
    samples.extend(_sample_cubic(q0, q1, q2, q3, steps=14)[1:])

    return " ".join(cmds), samples


def route_edges(
    edges: list[dict],
    card_layout: dict[str, dict],
    lanes: list[dict],
    grid_top: float,
    grid_bottom: float,
    join_offsets: dict[str, float] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Route dependency curves and per-target join nodes.

    Returns (edge_paths, join_nodes).
    """
    valid = [e for e in edges if e["from"] in card_layout and e["to"] in card_layout]

    def cy(cid: str) -> float:
        c = card_layout[cid]
        return c["y"] + c["h"] / 2.0

    def cx(cid: str) -> float:
        c = card_layout[cid]
        return c["x"] + c["w"] / 2.0

    sources_by_target: dict[str, list[str]] = {}
    for e in valid:
        lst = sources_by_target.setdefault(e["to"], [])
        if e["from"] not in lst:
            lst.append(e["from"])
    join_offsets = join_offsets or {}
    joined_targets = {t for t, srcs in sources_by_target.items() if len(srcs) >= 2}

    joins: dict[str, dict] = {}
    for t in joined_targets:
        dst = card_layout[t]
        joins[t] = {"target": t, "x": dst["x"] - join_offsets.get(t, JOIN_OFFSET), "y": cy(t), "r": JOIN_R,
                    "sources": list(sources_by_target[t])}

    boxes = {cid: (c["x"], c["y"], c["w"], c["h"]) for cid, c in card_layout.items()}
    gutters = _lane_gutters(lanes, card_layout, grid_top, grid_bottom)

    feed_rects = [r for r in lanes if r.get("lane", {}).get("kind") != "merge"]
    merge_rects = [r for r in lanes if r.get("lane", {}).get("kind") == "merge"]

    def _lane_for_card(cid: str) -> dict | None:
        x_c, y_c = cx(cid), cy(cid)
        for r in lanes:
            if r["x"] <= x_c <= r["x"] + r["w"] and r["y"] <= y_c <= r["y"] + r["h"]:
                return r
        return _rect_lane_for_y(y_c, feed_rects)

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

    # Local gutter left boundary for each joined target: right edge of the column
    # immediately preceding the target's join dot. Guarantees every source card in
    # an earlier phase has x1 <= gutter_left < slot_x < x2 (never routing backward).
    def _gutter_left_before(gx: float) -> float | None:
        prev_cards = [c["x"] + c["w"] for c in card_layout.values() if c["x"] + c["w"] < gx]
        prev_bands = [r["x"] + r["w"] for r in feed_rects if r["x"] + r["w"] < gx]
        cands_x = prev_cards + prev_bands
        return max(cands_x) if cands_x else None

    gutter_left_for: dict[str, float | None] = {}
    gutter_right_for: dict[str, float] = {}
    for t, j in joins.items():
        jx = j["x"]
        gutter_left_for[t] = _gutter_left_before(jx)
        gutter_right_for[t] = jx

    join_edges: list[tuple[str, str]] = []
    for e in valid:
        if e["to"] in joined_targets and (e["from"], e["to"]) not in join_edges:
            join_edges.append((e["from"], e["to"]))

    # Outgoing ports on each source card: ordered by destination height so merge lines
    # never cross direct arrows from the same card.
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

    # Non-horizontal direct edges leaving a source card that has multiple outgoing edges
    # (e.g., mixed direct + join-in or multiple direct edges into the same gutter) share
    # the gutter's elbow-drop routing so smooth S-curves never cross straight-run elbows.
    elbow_direct_edges: list[tuple[str, str]] = []
    for e in valid:
        src_id, dst_id = e["from"], e["to"]
        if dst_id in joined_targets or (src_id, dst_id) in elbow_direct_edges:
            continue
        if len(out_links.get(src_id, [])) < 2:
            continue
        y1 = out_port.get((src_id, "card:" + dst_id))
        y2 = in_port.get((dst_id, src_id))
        if y1 is None or y2 is None or abs(y2 - y1) < 1.0:
            continue
        dst_x = card_layout[dst_id]["x"]
        same_col_joins = [j["x"] for t, j in joins.items() if abs(card_layout[t]["x"] - dst_x) < 1.0]
        g_right = min(same_col_joins) if same_col_joins else dst_x
        g_left = _gutter_left_before(g_right)
        if g_left is None:
            continue
        gutter_left_for[dst_id] = g_left
        gutter_right_for[dst_id] = g_right
        elbow_direct_edges.append((src_id, dst_id))

    elbow_edges: list[tuple[str, str]] = list(join_edges) + list(elbow_direct_edges)

    def _edge_out_port(src_id: str, dst_id: str) -> float | None:
        key = ("join:" + dst_id) if dst_id in joined_targets else ("card:" + dst_id)
        return out_port.get((src_id, key))

    def _edge_target_xy(src_id: str, dst_id: str) -> tuple[float, float]:
        if dst_id in joined_targets:
            return joins[dst_id]["x"], joins[dst_id]["y"]
        return card_layout[dst_id]["x"], in_port[(dst_id, src_id)]

    def _edge_obstacles(src_id: str, dst_id: str, g_left: float) -> tuple[
        list[tuple[float, float, float, float]],
        list[tuple[float, float, float, float]],
        list[tuple[float, float, float, float]],
    ]:
        src_lane = _lane_for_card(src_id)
        card_obs = [b for cid, b in boxes.items() if cid not in (src_id, dst_id)]
        band_obs = [
            (r["x"], r["y"], r["w"], r["h"])
            for r in feed_rects
            if r is not src_lane
        ]
        merge_obs: list[tuple[float, float, float, float]] = []
        for mr in merge_rects:
            if mr is src_lane:
                continue
            if mr["x"] < g_left:
                ox0 = mr["x"] - 12.0
                ox1 = min(mr["x"] + mr["w"], g_left)
                if ox1 > ox0:
                    merge_obs.append((ox0, mr["y"], ox1 - ox0, mr["h"]))
        return card_obs, band_obs, merge_obs

    def _pts_clear(
        pts: list[tuple[float, float]],
        card_obs: list[tuple[float, float, float, float]],
        band_obs: list[tuple[float, float, float, float]],
        merge_obs: list[tuple[float, float, float, float]],
    ) -> bool:
        if _hits_any_box(pts, card_obs, pad=5.5):
            return False
        if _hits_any_box(pts, merge_obs, pad=5.5):
            return False
        if _hits_any_box(pts, band_obs, pad=1.5):
            return False
        return True

    def _horiz_clear(
        x_from: float,
        x_to: float,
        y: float,
        card_obs: list[tuple[float, float, float, float]],
        band_obs: list[tuple[float, float, float, float]],
        merge_obs: list[tuple[float, float, float, float]],
    ) -> bool:
        if x_to <= x_from:
            return True
        n = max(4, int((x_to - x_from) / 3.0))
        pts = [(x_from + (x_to - x_from) * t / n, y) for t in range(n + 1)]
        return _pts_clear(pts, card_obs, band_obs, merge_obs)

    def _step_x_for(src_id: str, y1: float, yc: float, g_left: float,
                    card_obs: list[tuple[float, float, float, float]],
                    merge_obs: list[tuple[float, float, float, float]]) -> float:
        sc = card_layout[src_id]
        x1 = sc["x"] + sc["w"]
        src_lane = _lane_for_card(src_id)
        # If there is another card in the same slice to the right of src, step inside the column gap.
        has_right_sibling = False
        if src_lane is not None:
            lt, lb = src_lane["y"], src_lane["y"] + src_lane["h"]
            for cid, c in card_layout.items():
                if cid != src_id and lt <= cy(cid) <= lb and c["x"] > x1:
                    has_right_sibling = True
                    break
        if has_right_sibling:
            return min(x1 + 12.0, g_left)
        y_lo, y_hi = min(y1, yc) - 6.0, max(y1, yc) + 6.0
        limit = g_left - 4.0
        for bx, by, bw, bh in card_obs + merge_obs:
            if bx > x1 and by <= y_hi and by + bh >= y_lo:
                limit = min(limit, bx - 10.0)
        return max(x1 + 8.0, min(x1 + 28.0, limit))

    def _candidate_heights(
        src_id: str,
        dst_id: str,
        y1: float,
        g_left: float,
        card_obs: list[tuple[float, float, float, float]],
        band_obs: list[tuple[float, float, float, float]],
        merge_obs: list[tuple[float, float, float, float]],
    ) -> list[float]:
        sc = card_layout[src_id]
        x1 = sc["x"] + sc["w"]
        src_lane = _lane_for_card(src_id)
        raw: list[float] = []
        if src_lane is not None:
            lt, lb = src_lane["y"], src_lane["y"] + src_lane["h"]
            c = lt + 6.0
            while c <= lb - 6.0:
                raw.append(round(c, 1))
                c += 2.0
        # Add clear gaps just above/below any intermediate merge-lane obstacle
        # and midpoints between that merge obstacle and neighboring feeding bands.
        for _ox, oy, _ow, oh in merge_obs:
            raw.extend([round(oy - 10.0, 1), round(oy + oh + 10.0, 1)])
            for _bx, by, _bw, bh in band_obs:
                if by > oy + oh and by - (oy + oh) >= 12.0:
                    raw.append(round((oy + oh + by) / 2.0, 1))
                if by + bh < oy and oy - (by + bh) >= 12.0:
                    raw.append(round((by + bh + oy) / 2.0, 1))
        valid_h: list[float] = []
        for h in sorted(set(raw)):
            if not (grid_top + 4.0 <= h <= grid_bottom - 4.0):
                continue
            sx = _step_x_for(src_id, y1, h, g_left, card_obs, merge_obs)
            _, s_step = _smooth_s_curve(x1, y1, sx, h, c1_frac=0.55, c2_frac=0.45)
            if not _pts_clear(s_step, card_obs, band_obs, merge_obs):
                continue
            if not _horiz_clear(sx, g_left, h, card_obs, band_obs, merge_obs):
                continue
            valid_h.append(h)
        return valid_h

    RUN_GAP = 8.0
    channel: dict[tuple[str, str], float] = {}
    step_x_map: dict[tuple[str, str], float] = {}
    straight_direct_join: set[tuple[str, str]] = set()
    pending: list[tuple[str, str]] = []

    for src, dst in elbow_edges:
        port_y = _edge_out_port(src, dst)
        g_left = gutter_left_for.get(dst)
        g_right = gutter_right_for.get(dst)
        if port_y is None or g_left is None or g_right is None:
            continue
        sc = card_layout[src]
        x1 = sc["x"] + sc["w"]
        x2, y2 = _edge_target_xy(src, dst)
        if x1 > g_left + 0.5 or g_right - g_left < 20.0:
            continue
        card_obs, band_obs, merge_obs = _edge_obstacles(src, dst, g_left)
        # Pure straight horizontal edge directly into join dot (e.g., Phase 2 merge card -> Phase 3 merge card)
        if dst in joined_targets and abs(y2 - port_y) < 1.0 and _horiz_clear(x1, x2, port_y, card_obs, band_obs, merge_obs):
            channel[(src, dst)] = port_y
            step_x_map[(src, dst)] = x1
            straight_direct_join.add((src, dst))
            continue
        if _horiz_clear(x1, g_left, port_y, card_obs, band_obs, merge_obs):
            channel[(src, dst)] = port_y
            step_x_map[(src, dst)] = x1
        else:
            pending.append((src, dst))

    def _x_ranges_overlap(sd1: tuple[str, str], sd2: tuple[str, str]) -> bool:
        a0 = card_layout[sd1[0]]["x"] + card_layout[sd1[0]]["w"]
        a1 = gutter_left_for.get(sd1[1]) or a0
        b0 = card_layout[sd2[0]]["x"] + card_layout[sd2[0]]["w"]
        b1 = gutter_left_for.get(sd2[1]) or b0
        return a0 < b1 and b0 < a1

    for src, dst in pending:
        port_y = _edge_out_port(src, dst)
        g_left = gutter_left_for[dst]
        assert port_y is not None and g_left is not None
        card_obs, band_obs, merge_obs = _edge_obstacles(src, dst, g_left)
        taken = [h for osd, h in channel.items() if _x_ranges_overlap(osd, (src, dst))]
        cands = _candidate_heights(src, dst, port_y, g_left, card_obs, band_obs, merge_obs)
        options = [h for h in cands if all(abs(h - t) >= RUN_GAP - 0.01 for t in taken)]
        if not options:
            options = cands
        if options:
            best = min(options, key=lambda h: (abs(h - port_y), h))
            channel[(src, dst)] = best
            step_x_map[(src, dst)] = _step_x_for(src, port_y, best, g_left, card_obs, merge_obs)

    # Keep straight runs whose horizontal spans overlap apart by RUN_GAP.
    placed: list[tuple[tuple[str, str], float]] = []
    for sd in sorted(channel, key=lambda sd: (channel[sd], sd)):
        h = channel[sd]
        if sd in straight_direct_join:
            placed.append((sd, h))
            continue
        clash = [t for osd, t in placed if _x_ranges_overlap(osd, sd) and abs(t - h) < RUN_GAP - 0.01]
        if clash and sd not in pending:
            g_left = gutter_left_for[sd[1]]
            port_y = _edge_out_port(sd[0], sd[1])
            assert g_left is not None and port_y is not None
            card_obs, band_obs, merge_obs = _edge_obstacles(sd[0], sd[1], g_left)
            taken = [t for osd, t in placed if _x_ranges_overlap(osd, sd)]
            cands = _candidate_heights(sd[0], sd[1], port_y, g_left, card_obs, band_obs, merge_obs)
            options = [c for c in cands if all(abs(c - t) >= RUN_GAP - 0.01 for t in taken)]
            if options:
                h = min(options, key=lambda c: (abs(c - channel[sd]), c))
                step_x_map[sd] = _step_x_for(sd[0], port_y, h, g_left, card_obs, merge_obs)
        channel[sd] = h
        placed.append((sd, h))

    # Per-gutter vertical channel assignment:
    # Group non-horizontal elbow edges (join-in and multi-exit direct) by their gutter
    # (gutter_left, gutter_right). Order by |yc - y2| ascending (closest to target turns
    # first / leftmost, farthest runs farthest east / rightmost) so nested elbows never cross.
    gutter_groups: dict[tuple[float, float], list[tuple[str, str]]] = {}
    for sd in elbow_edges:
        if sd not in channel or sd in straight_direct_join:
            continue
        g_left = gutter_left_for.get(sd[1])
        g_right = gutter_right_for.get(sd[1])
        if g_left is None or g_right is None:
            continue
        key = (round(g_left, 1), round(g_right, 1))
        gutter_groups.setdefault(key, []).append(sd)

    slot_x_map: dict[tuple[str, str], float] = {}
    for (g_left, gx2), group in gutter_groups.items():
        ordered = sorted(
            group,
            key=lambda sd: (abs(channel[sd] - _edge_target_xy(sd[0], sd[1])[1]), channel[sd], sd[0], sd[1]),
        )
        rank: dict[tuple[str, str], int] = {sd: i for i, sd in enumerate(ordered)}
        # Same-source re-deal: lines leaving the same card into the same gutter turn
        # so the one ending lower turns first when dropping and last when rising.
        by_source: dict[str, list[tuple[str, str]]] = {}
        for sd in ordered:
            by_source.setdefault(sd[0], []).append(sd)
        for src, sds in by_source.items():
            if len(sds) < 2:
                continue
            ranks = sorted(rank[sd] for sd in sds)
            going_down = sum(1 for sd in sds if _edge_target_xy(sd[0], sd[1])[1] >= channel[sd])
            if going_down * 2 >= len(sds):
                want = sorted(sds, key=lambda sd: (-_edge_target_xy(sd[0], sd[1])[1], -channel[sd], sd[1]))
            else:
                want = sorted(sds, key=lambda sd: (_edge_target_xy(sd[0], sd[1])[1], channel[sd], sd[1]))
            for sd, r_ in zip(want, ranks):
                rank[sd] = r_

        m = len(ordered)
        span = gx2 - g_left
        pad_l = 8.0 if span >= 30.0 else 4.0
        pad_r = 10.0 if span >= 30.0 else 4.0
        usable = max(2.0, (gx2 - pad_r) - (g_left + pad_l))
        for sd in ordered:
            slot_x_map[sd] = (g_left + pad_l) + usable * (rank[sd] + 0.5) / m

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
            sd = (src_id, dst_id)
            if sd in straight_direct_join:
                d_h, s_h = _horiz_cubic(x1, x2, y1, steps=20)
                d_str, samples = f"M {x1:.1f} {y1:.1f} {d_h}", s_h
            elif sd in channel and sd in slot_x_map:
                yc = channel[sd]
                sx = step_x_map.get(sd, x1)
                slot_x = slot_x_map[sd]
                d_str, samples = _elbow_drop_path(x1, y1, sx, yc, slot_x, x2, y2)
            else:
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
            sd = (src_id, dst_id)
            if sd in channel and sd in slot_x_map:
                yc = channel[sd]
                sx = step_x_map.get(sd, x1)
                slot_x = slot_x_map[sd]
                d_str, samples = _elbow_drop_path(x1, y1, sx, yc, slot_x, x2, y2)
            else:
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
