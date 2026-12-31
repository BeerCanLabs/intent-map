"""Front-loaded (ASAP) longest-chain phase/layer derivation and demo numbering."""
from __future__ import annotations

import json


def longest_chain_depths(ids: list[str], edges: list[dict]) -> dict[str, int]:
    """Compute front-loaded (ASAP) depth for each node: 1 + max(dep depth), or 1 if no deps.

    Raises ValueError if the dependency graph contains a cycle or references an unknown node.
    """
    id_set = set(ids)
    after: dict[str, list[str]] = {i: [] for i in ids}
    waiting = {i: 0 for i in ids}
    for edge in edges:
        src, dst = edge.get("from"), edge.get("to")
        if src not in id_set or dst not in id_set:
            raise ValueError(f"edge {src!r} -> {dst!r} references unknown node")
        if src == dst:
            raise ValueError(f"node {src!r} depends on itself")
        after[src].append(dst)
        waiting[dst] += 1

    # A walk without recursion, so a chain of any length works.
    depth = {i: 1 for i in ids}
    ready = [i for i in depth if not waiting[i]]
    for node in ready:  # grows while it is read
        for nxt in after[node]:
            depth[nxt] = max(depth[nxt], depth[node] + 1)
            waiting[nxt] -= 1
            if not waiting[nxt]:
                ready.append(nxt)
    if len(ready) != len(depth):
        raise ValueError("dependencies form a cycle")
    return depth


def derive_epic_schedule(data: dict) -> dict:
    """Return a copy of an epic map with front-loaded phases and phase-ordered demo numbers derived from edges."""
    out = json.loads(json.dumps(data))
    demos = out.get("demos") or []
    edges = out.get("edges") or []
    lanes = out.get("lanes") or []
    lane_order = {lane["id"]: idx for idx, lane in enumerate(lanes) if isinstance(lane, dict) and "id" in lane}

    old_members: dict[int, set[str]] = {}
    for d in demos:
        old_ph = d.get("phase")
        if isinstance(old_ph, int) and not isinstance(old_ph, bool):
            old_members.setdefault(old_ph, set()).add(d["id"])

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

    new_members: dict[int, set[str]] = {}
    demos_by_phase: dict[int, list[dict]] = {}
    for _, demo in indexed:
        ph = demo["phase"]
        new_members.setdefault(ph, set()).add(demo["id"])
        demos_by_phase.setdefault(ph, []).append(demo)

    max_phase = max(depths.values()) if depths else 0
    existing_working = {
        p["phase"]: p["working"]
        for p in (out.get("phases") or [])
        if isinstance(p, dict) and isinstance(p.get("phase"), int) and isinstance(p.get("working"), str)
    }

    def _phase_working(ph: int) -> str:
        if ph in existing_working and old_members.get(ph) == new_members.get(ph):
            return existing_working[ph]
        names = [d.get("name") or d["id"] for d in demos_by_phase.get(ph, [])]
        if not names:
            return f"All phase {ph} demonstrations can be shown and verified."
        joined = "; ".join(names)
        text = f"Phase {ph} delivers: {joined}."
        if len(text) <= 290:
            return text
        kept: list[str] = []
        for nm in names:
            candidate = f"Phase {ph} delivers {len(names)} demos including {'; '.join(kept + [nm])}."
            if len(candidate) > 290 and kept:
                break
            kept.append(nm)
        return f"Phase {ph} delivers {len(names)} demos including {'; '.join(kept)}."

    out["phases"] = [
        {
            "phase": ph,
            "working": _phase_working(ph),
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
    old_members: dict[int, set[str]] = {}
    for epic in epics:
        old_ly = epic.get("layer")
        if isinstance(old_ly, int) and not isinstance(old_ly, bool):
            old_members.setdefault(old_ly, set()).add(epic["id"])

    ids = [e["id"] for e in epics]
    depths = longest_chain_depths(ids, edges)
    new_members: dict[int, set[str]] = {}
    epics_by_layer: dict[int, list[dict]] = {}
    for epic in epics:
        ly = depths[epic["id"]]
        epic["layer"] = ly
        new_members.setdefault(ly, set()).add(epic["id"])
        epics_by_layer.setdefault(ly, []).append(epic)

    max_layer = max(depths.values()) if depths else 0
    existing = {
        l["layer"]: l["summary"]
        for l in (out.get("layers") or [])
        if isinstance(l, dict) and isinstance(l.get("layer"), int) and isinstance(l.get("summary"), str)
    }

    def _layer_summary(ly: int) -> str:
        if ly in existing and old_members.get(ly) == new_members.get(ly):
            return existing[ly]
        titles = [e.get("title") or e["id"] for e in epics_by_layer.get(ly, [])]
        if not titles:
            return f"Layer {ly} epics can run in parallel once earlier dependencies finish."
        text = f"Layer {ly}: {'; '.join(titles)}."
        if len(text) <= 290:
            return text
        kept: list[str] = []
        for ttl in titles:
            candidate = f"Layer {ly} covers {len(titles)} items including {'; '.join(kept + [ttl])}."
            if len(candidate) > 290 and kept:
                break
            kept.append(ttl)
        return f"Layer {ly} covers {len(titles)} items including {'; '.join(kept)}."

    out["layers"] = [
        {
            "layer": ly,
            "summary": _layer_summary(ly),
        }
        for ly in range(1, max_layer + 1)
    ]
    return out
