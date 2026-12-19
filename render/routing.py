"""Deterministic gutter-routed orthogonal edge routing.

Edges leave the right edge of the source card and enter the left edge of the
target card through spaced ports. Every segment runs through free space: the
vertical gutters between phase columns (and between side-by-side cards) or the
horizontal gutters between lane bands (and above/below cards inside a band), so
no edge ever passes behind a card that is not one of its endpoints.
"""
from __future__ import annotations

import heapq

CLEAR = 3.0          # minimum clearance kept from any non-endpoint card
PORT_INSET = 14.0    # keep ports away from card corners
CORNER_R = 7.0
TURN_COST = 40.0
STUB = 10.0


def _blocks_h(seg_y: float, x_a: float, x_b: float, boxes: list[tuple]) -> bool:
    lo, hi = min(x_a, x_b), max(x_a, x_b)
    for (bx, by, bw, bh) in boxes:
        if by - CLEAR < seg_y < by + bh + CLEAR and lo < bx + bw + CLEAR and hi > bx - CLEAR:
            return True
    return False


def _blocks_v(seg_x: float, y_a: float, y_b: float, boxes: list[tuple]) -> bool:
    lo, hi = min(y_a, y_b), max(y_a, y_b)
    for (bx, by, bw, bh) in boxes:
        if bx - CLEAR < seg_x < bx + bw + CLEAR and lo < by + bh + CLEAR and hi > by - CLEAR:
            return True
    return False


def _channels(cards: dict[str, dict], layout_lanes: list[dict], grid_top: float, grid_bottom: float) -> tuple[list[float], list[float]]:
    xs: set[float] = set()
    ys: set[float] = set()
    spans_x = sorted((c["x"], c["x"] + c["w"]) for c in cards.values())
    merged: list[list[float]] = []
    for a, b in spans_x:
        if merged and a <= merged[-1][1] + 0.5:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    for i in range(len(merged) - 1):
        xs.add(round((merged[i][1] + merged[i + 1][0]) / 2.0, 1))
    if merged:
        xs.add(round(merged[0][0] - 8.0, 1))
        xs.add(round(merged[-1][1] + 8.0, 1))

    lanes = sorted(layout_lanes, key=lambda l: l["y"])
    if lanes:
        ys.add(round((grid_top + lanes[0]["y"]) / 2.0, 1))
        for i in range(len(lanes) - 1):
            ys.add(round((lanes[i]["y"] + lanes[i]["h"] + lanes[i + 1]["y"]) / 2.0, 1))
        ys.add(round(grid_bottom + 10.0, 1))
    # Gutters inside a lane band: above the topmost card and below the bottommost card.
    for lane in lanes:
        inside = [c for c in cards.values() if lane["y"] <= c["y"] + c["h"] / 2.0 <= lane["y"] + lane["h"]]
        if not inside:
            ys.add(round(lane["y"] + lane["h"] / 2.0, 1))
            continue
        top = min(c["y"] for c in inside)
        bot = max(c["y"] + c["h"] for c in inside)
        if top - lane["y"] >= 2 * CLEAR + 2:
            ys.add(round((lane["y"] + top) / 2.0, 1))
        if lane["y"] + lane["h"] - bot >= 2 * CLEAR + 2:
            ys.add(round((bot + lane["y"] + lane["h"]) / 2.0, 1))
    return sorted(xs), sorted(ys)


def _simplify(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for p in points:
        if pts and abs(pts[-1][0] - p[0]) < 0.05 and abs(pts[-1][1] - p[1]) < 0.05:
            continue
        pts.append(p)
    out: list[tuple[float, float]] = []
    for p in pts:
        while len(out) >= 2:
            a, b = out[-2], out[-1]
            same_h = abs(a[1] - b[1]) < 0.05 and abs(b[1] - p[1]) < 0.05
            same_v = abs(a[0] - b[0]) < 0.05 and abs(b[0] - p[0]) < 0.05
            if same_h or same_v:
                out.pop()
            else:
                break
        out.append(p)
    return out


def rounded_path(points: list[tuple[float, float]], radius: float = CORNER_R) -> str:
    pts = _simplify(points)
    if len(pts) < 2:
        return ""
    d = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(1, len(pts) - 1):
        px, py = pts[i - 1]
        cx, cy = pts[i]
        nx, ny = pts[i + 1]
        in_len = abs(cx - px) + abs(cy - py)
        out_len = abs(nx - cx) + abs(ny - cy)
        r = min(radius, in_len / 2.0, out_len / 2.0)
        ix = cx - (1 if cx > px else -1) * r if abs(cy - py) < 0.05 else cx
        iy = cy - (1 if cy > py else -1) * r if abs(cx - px) < 0.05 else cy
        ox = cx + (1 if nx > cx else -1) * r if abs(ny - cy) < 0.05 else cx
        oy = cy + (1 if ny > cy else -1) * r if abs(nx - cx) < 0.05 else cy
        d.append(f"L {ix:.1f} {iy:.1f}")
        d.append(f"Q {cx:.1f} {cy:.1f} {ox:.1f} {oy:.1f}")
    d.append(f"L {pts[-1][0]:.1f} {pts[-1][1]:.1f}")
    return " ".join(d)


def _route(start: tuple[float, float], end: tuple[float, float], obstacles: list[tuple],
           vxs: list[float], hys: list[float]) -> list[tuple[float, float]]:
    sx, sy = start
    ex, ey = end
    xs = sorted(set(vxs) | {round(sx, 1), round(ex, 1)})
    ys = sorted(set(hys) | {round(sy, 1), round(ey, 1)})
    # state: (x index, y index, direction) direction 0 horiz, 1 vert, 2 start
    start_state = (xs.index(round(sx, 1)), ys.index(round(sy, 1)), 2)
    goal = (xs.index(round(ex, 1)), ys.index(round(ey, 1)))
    dist = {start_state: 0.0}
    prev: dict = {}
    pq = [(0.0, 0, start_state)]
    tie = 1
    best_goal = None
    while pq:
        cost, _, st = heapq.heappop(pq)
        if cost > dist.get(st, float("inf")) + 1e-9:
            continue
        i, j, dr = st
        if (i, j) == goal:
            best_goal = st
            break
        x, y = xs[i], ys[j]
        for ni, nj, nd in ((i - 1, j, 0), (i + 1, j, 0), (i, j - 1, 1), (i, j + 1, 1)):
            if not (0 <= ni < len(xs) and 0 <= nj < len(ys)):
                continue
            nx, ny = xs[ni], ys[nj]
            if nd == 0 and _blocks_h(y, x, nx, obstacles):
                continue
            if nd == 1 and _blocks_v(x, y, ny, obstacles):
                continue
            step = abs(nx - x) + abs(ny - y)
            ncost = cost + step + (TURN_COST if dr != 2 and dr != nd else 0.0)
            nst = (ni, nj, nd)
            if ncost < dist.get(nst, float("inf")) - 1e-9:
                dist[nst] = ncost
                prev[nst] = st
                heapq.heappush(pq, (ncost, tie, nst))
                tie += 1
    if best_goal is None:
        return [start, (ex, sy), end]
    chain = []
    st = best_goal
    while True:
        chain.append((xs[st[0]], ys[st[1]]))
        if st == start_state:
            break
        st = prev[st]
    chain.reverse()
    return _simplify(chain)


def _port_positions(card: dict, n: int) -> list[float]:
    top = card["y"] + PORT_INSET
    bot = card["y"] + card["h"] - PORT_INSET
    if n <= 1:
        return [card["y"] + card["h"] / 2.0]
    return [top + (bot - top) * k / (n - 1) for k in range(n)]


def route_edges(edges: list[dict], card_layout: dict[str, dict], lanes: list[dict],
                grid_top: float, grid_bottom: float) -> list[dict]:
    valid = [e for e in edges if e["from"] in card_layout and e["to"] in card_layout]
    incoming: dict[str, list[int]] = {}
    outgoing: dict[str, list[int]] = {}
    for idx, e in enumerate(valid):
        incoming.setdefault(e["to"], []).append(idx)
        outgoing.setdefault(e["from"], []).append(idx)

    def cy(cid: str) -> float:
        c = card_layout[cid]
        return c["y"] + c["h"] / 2.0

    in_port: dict[int, float] = {}
    for dst, idxs in incoming.items():
        order = sorted(idxs, key=lambda k: (cy(valid[k]["from"]), card_layout[valid[k]["from"]]["x"], k))
        ports = _port_positions(card_layout[dst], len(order))
        for k, eidx in enumerate(order):
            in_port[eidx] = ports[k]
    out_port: dict[int, float] = {}
    for src, idxs in outgoing.items():
        order = sorted(idxs, key=lambda k: (cy(valid[k]["to"]), card_layout[valid[k]["to"]]["x"], k))
        ports = _port_positions(card_layout[src], len(order))
        for k, eidx in enumerate(order):
            out_port[eidx] = ports[k]

    vxs, hys = _channels(card_layout, lanes, grid_top, grid_bottom)
    boxes = {cid: (c["x"], c["y"], c["w"], c["h"]) for cid, c in card_layout.items()}

    result = []
    for idx, e in enumerate(valid):
        src, dst = card_layout[e["from"]], card_layout[e["to"]]
        obstacles = [b for cid, b in boxes.items() if cid not in (e["from"], e["to"])]
        start = (src["x"] + src["w"], out_port[idx])
        end = (dst["x"], in_port[idx])
        if end[0] > start[0] + 4:
            # Short horizontal stubs force the edge to leave the source and enter the
            # target perpendicular to the card edge, so arrowheads point into the card.
            gap = end[0] - start[0]
            stub = min(STUB, gap / 3.0)
            s_stub = (start[0] + stub, start[1])
            e_stub = (end[0] - stub, end[1])
            mid = _route(s_stub, e_stub, obstacles, vxs, hys)
            pts = _simplify([start] + mid + [end])
        else:
            # Target is not to the right: leave the bottom, arrive at the top.
            s2 = (src["x"] + src["w"] / 2.0, src["y"] + src["h"])
            e2 = (dst["x"] + dst["w"] / 2.0, dst["y"])
            mid = (s2[1] + e2[1]) / 2.0
            pts = _simplify([s2, (s2[0], mid), (e2[0], mid), e2])
        result.append({
            "index": idx,
            "from": e["from"],
            "to": e["to"],
            "label": e.get("label", ""),
            "intent": e.get("intent", ""),
            "points": [[round(px, 1), round(py, 1)] for px, py in pts],
            "d": rounded_path(pts),
        })
    return result
