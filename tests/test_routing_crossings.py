"""Regression tests for mixed direct + join-in and multi-exit edge crossings."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.validate import check_map
from render.layout import compute_epic_layout
from render.theme import resolve_theme

THEME = resolve_theme("default")["theme"]


def _seg_intersect(p1, p2, p3, p4) -> bool:
    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1 = cross(p3, p4, p1)
    d2 = cross(p3, p4, p2)
    d3 = cross(p1, p2, p3)
    d4 = cross(p1, p2, p4)
    return (
        ((d1 > 1e-6 and d2 < -1e-6) or (d1 < -1e-6 and d2 > 1e-6))
        and ((d3 > 1e-6 and d4 < -1e-6) or (d3 < -1e-6 and d4 > 1e-6))
    )


def _find_crossings(edges: list[dict]) -> list[tuple]:
    crossings = []
    for i in range(len(edges)):
        for j in range(i + 1, len(edges)):
            e1, e2 = edges[i], edges[j]
            if e1["kind"] == "join-out" or e2["kind"] == "join-out":
                continue
            pts1, pts2 = e1["points"], e2["points"]
            end1 = len(pts1) - (2 if e1["to"] == e2["to"] else 0)
            end2 = len(pts2) - (2 if e1["to"] == e2["to"] else 0)
            hit = False
            for a in range(end1 - 1):
                for b in range(end2 - 1):
                    if _seg_intersect(pts1[a], pts1[a + 1], pts2[b], pts2[b + 1]):
                        crossings.append((e1["from"], e1["to"], e1["kind"], e2["from"], e2["to"], e2["kind"]))
                        hit = True
                        break
                if hit:
                    break
    return crossings


def _demo(did: str, num: int, lane: str, phase: int, name: str) -> dict:
    return {
        "id": did,
        "demo": num,
        "name": name,
        "lane_id": lane,
        "phase": phase,
        "value_statement": f"Delivers {name.lower()} cleanly for downstream slices.",
        "demo_line": f"Run {name.lower()} check and inspect result.",
        "observable": f"Output confirms {name.lower()} completed.",
        "sample_output": {"heading": "Output", "body": "ok"},
        "actions": [
            {
                "id": f"check-{did}",
                "summary": f"Assert {name.lower()} returns expected status",
                "driver": "harness-driven",
                "surfaces": ["api"],
                "execution": "DETERMINISTIC",
                "intervention": "none",
                "ambiguous": False,
                "human_eyes": False,
            }
        ],
    }


def _make_doc(lanes: list[dict], demos: list[dict], edges: list[dict]) -> dict:
    max_p = max(d["phase"] for d in demos)
    return {
        "kind": "epic-map",
        "template": "epic-map-v3",
        "version": 3,
        "epic": {
            "id": "routing-test",
            "title": "Routing Regression Fixture",
            "outcome": "Every dependency edge routes cleanly without crossing sibling edges from the same card.",
        },
        "approval": {"required": True, "state": "proposed"},
        "lanes": lanes,
        "phases": [{"phase": p, "working": f"Phase {p} deliverables verified."} for p in range(1, max_p + 1)],
        "demos": demos,
        "edges": [{"label": f"{e['from']} to {e['to']}", "intent": f"Passes output from {e['from']} to {e['to']}.", **e} for e in edges],
        "closure": {
            "title": "Routing verified",
            "criteria": ["All edges reach their targets with zero crossings."],
            "check": {"summary": "Run geometric crossing check", "driver": "harness-driven", "surfaces": ["api"], "execution": "DETERMINISTIC"},
            "confirm": {"summary": "Review rendered diagram", "driver": "human-driven", "surfaces": ["ui"], "execution": "INTERACTIVE"},
        },
    }


class TestRoutingCrossings(unittest.TestCase):
    def test_mixed_direct_and_join_in_from_same_source_never_cross(self):
        """Models Demo 7 -> Demo 8 (direct, upper) + Demo 7 -> Demo 9 (join-in, lower)."""
        lanes = [
            {"id": "slice-1", "kind": "slice", "name": "Primary Cutover"},
            {"id": "slice-2", "kind": "slice", "name": "Updater Migration"},
            {"id": "slice-3", "kind": "slice", "name": "Downstream Prep"},
            {"id": "merge-1", "kind": "merge", "name": "Cutover and Verification", "span": [4, 5]},
        ]
        demos = [
            _demo("d1", 1, "slice-1", 1, "Inventory settings"),
            _demo("d2", 2, "slice-2", 1, "Prepare reference PR"),
            _demo("d3", 3, "slice-3", 1, "Inventory downstream refs"),
            _demo("d4", 4, "slice-1", 2, "Transfer primary state"),
            _demo("d5", 5, "slice-2", 2, "Migrate updater workflow"),
            _demo("d6", 6, "slice-3", 2, "Prepare downstream PRs"),
            _demo("d7", 7, "slice-1", 3, "Restore access and settings"),
            _demo("d8", 8, "merge-1", 4, "Cut over domain and DNS"),
            _demo("d9", 9, "merge-1", 4, "Merge reference update PR"),
            _demo("d10", 10, "merge-1", 5, "Verify end to end"),
        ]
        edges = [
            {"from": "d1", "to": "d4"},
            {"from": "d4", "to": "d7"},
            {"from": "d2", "to": "d5"},
            {"from": "d3", "to": "d6"},
            {"from": "d7", "to": "d8"},  # direct (upper card in Phase 4)
            {"from": "d7", "to": "d9"},  # join-in (lower card in Phase 4)
            {"from": "d5", "to": "d9"},  # join-in
            {"from": "d6", "to": "d9"},  # join-in
            {"from": "d8", "to": "d10"},
            {"from": "d9", "to": "d10"},
        ]
        doc = _make_doc(lanes, demos, edges)
        checked = check_map(doc)
        self.assertTrue(checked["ok"], checked["errors"])
        layout = compute_epic_layout(checked["view"], THEME)
        by_pair = {(e["from"], e["to"]): e for e in layout["edges"]}
        self.assertEqual(by_pair[("d7", "d8")]["kind"], "direct")
        self.assertEqual(by_pair[("d7", "d9")]["kind"], "join-in")
        self.assertEqual(_find_crossings(layout["edges"]), [])

    def test_two_direct_edges_from_same_source_never_cross(self):
        lanes = [
            {"id": "slice-1", "kind": "slice", "name": "Source Slice"},
            {"id": "merge-1", "kind": "merge", "name": "Downstream Consumers", "span": [2, 2]},
        ]
        demos = [
            _demo("d1", 1, "slice-1", 1, "Produce shared artifact"),
            _demo("d2", 2, "merge-1", 2, "Consume in service A"),
            _demo("d3", 3, "merge-1", 2, "Consume in service B"),
        ]
        edges = [
            {"from": "d1", "to": "d2"},
            {"from": "d1", "to": "d3"},
        ]
        doc = _make_doc(lanes, demos, edges)
        checked = check_map(doc)
        self.assertTrue(checked["ok"], checked["errors"])
        layout = compute_epic_layout(checked["view"], THEME)
        self.assertEqual(_find_crossings(layout["edges"]), [])

    def test_rising_mixed_direct_and_join_in_never_cross(self):
        """Bottom source card feeding both a higher join-in and a higher direct target."""
        lanes = [
            {"id": "slice-1", "kind": "slice", "name": "Upper Feed"},
            {"id": "slice-2", "kind": "slice", "name": "Middle Feed"},
            {"id": "slice-3", "kind": "slice", "name": "Lower Source"},
            {"id": "merge-1", "kind": "merge", "name": "Converged Outputs", "span": [2, 2]},
        ]
        demos = [
            _demo("d1", 1, "slice-1", 1, "Upper seed"),
            _demo("d2", 2, "slice-2", 1, "Middle seed"),
            _demo("d3", 3, "slice-3", 1, "Lower seed"),
            _demo("d4", 4, "merge-1", 2, "Upper joined target"),
            _demo("d5", 5, "merge-1", 2, "Lower direct target"),
        ]
        edges = [
            {"from": "d1", "to": "d4"},
            {"from": "d2", "to": "d4"},
            {"from": "d3", "to": "d4"},  # join-in rising
            {"from": "d3", "to": "d5"},  # direct rising
        ]
        doc = _make_doc(lanes, demos, edges)
        checked = check_map(doc)
        self.assertTrue(checked["ok"], checked["errors"])
        layout = compute_epic_layout(checked["view"], THEME)
        self.assertEqual(_find_crossings(layout["edges"]), [])


if __name__ == "__main__":
    unittest.main()
