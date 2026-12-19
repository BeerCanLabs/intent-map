"""Front-loaded (ASAP) longest-chain phase/layer derivation and demo numbering."""
from __future__ import annotations

import json


def longest_chain_depths(ids: list[str], edges: list[dict]) -> dict[str, int]:
    """Compute front-loaded (ASAP) depth for each node: 1 + max(dep depth), or 1 if no deps.

    Raises ValueError if the dependency graph contains a cycle or references an unknown node.
    """
    id_set = set(ids)
    deps: dict[str, list[str]] = {i: [] for i in ids}
    for edge in edges:
        src, dst = edge.get("from"), edge.get("to")
        if src not in id_set or dst not in id_set:
            raise ValueError(f"edge {src!r} -> {dst!r} references unknown node")
        if src == dst:
            raise ValueError(f"node {src!r} depends on itself")
        deps[dst].append(src)

    state: dict[str, str] = {}
    depth: dict[str, int] = {}

    def visit(node: str) -> int:
        if node in depth:
            return depth[node]
        if state.get(node) == "visiting":
            raise ValueError("dependencies form a cycle")
        state[node] = "visiting"
        found = 1
        for dep in deps[node]:
            found = max(found, visit(dep) + 1)
        state[node] = "done"
        depth[node] = found
        return found

    for node in ids:
        visit(node)
    return depth


def derive_epic_schedule(data: dict) -> dict:
    """Return a copy of an epic map with front-loaded phases and phase-ordered demo numbers derived from edges."""
    out = json.loads(json.dumps(data))
    demos = out.get("demos") or []
    edges = out.get("edges") or []
    lanes = out.get("lanes") or []
    lane_order = {lane["id"]: idx for idx, lane in enumerate(lanes) if isinstance(lane, dict) and "id" in lane}

    ids = [d["id"] for d in demos]
    depths = longest_chain_depths(ids, edges)
    for d in demos:
        d["phase"] = depths[d["id"]]

    indexed = list(enumerate(demos))
    indexed.sort(key=lambda pair: (
        pair[1]["phase"],
        lane_order.get(pair[1].get("lane_id", ""), 9999),
        pair[1].get("demo") if isinstance(pair[1].get("demo"), int) else 9999,
        pair[0],
    ))
    for num, (_, demo) in enumerate(indexed, start=1):
        demo["demo"] = num

    max_phase = max(depths.values()) if depths else 0
    existing_working = {
        p["phase"]: p["working"]
        for p in (out.get("phases") or [])
        if isinstance(p, dict) and isinstance(p.get("phase"), int) and isinstance(p.get("working"), str)
    }
    out["phases"] = [
        {
            "phase": ph,
            "working": existing_working.get(ph, f"All phase {ph} demonstrations can be shown and verified."),
        }
        for ph in range(1, max_phase + 1)
    ]

    for lane in lanes:
        if isinstance(lane, dict) and lane.get("kind") == "merge":
            lane_demos = [d for d in demos if d.get("lane_id") == lane.get("id")]
            if lane_demos:
                end_p = max(d["phase"] for d in lane_demos)
                span = lane.get("span")
                if not (isinstance(span, list) and len(span) == 2):
                    lane["span"] = [1, end_p]
                else:
                    lane["span"] = [min(span[0], 1), max(span[1], end_p)]
    return out


def derive_initiative_layers(data: dict) -> dict:
    """Return a copy of an initiative map with front-loaded dependency layers derived from edges."""
    out = json.loads(json.dumps(data))
    epics = out.get("epics") or []
    edges = out.get("edges") or []
    ids = [e["id"] for e in epics]
    depths = longest_chain_depths(ids, edges)
    for epic in epics:
        epic["layer"] = depths[epic["id"]]
    max_layer = max(depths.values()) if depths else 0
    existing = {
        l["layer"]: l["summary"]
        for l in (out.get("layers") or [])
        if isinstance(l, dict) and isinstance(l.get("layer"), int) and isinstance(l.get("summary"), str)
    }
    out["layers"] = [
        {
            "layer": ly,
            "summary": existing.get(ly, f"Layer {ly} epics can run in parallel once earlier dependencies finish."),
        }
        for ly in range(1, max_layer + 1)
    ]
    return out
