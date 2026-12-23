"""Regression tests for multi-phase merge routing, slice band width, and HTML JSON round-trip.

Uses a purely synthetic 5-slice + 1-merge-lane fixture matching a dense multi-phase layout:
  - Slices 1-3 and 5 hold Phase 1 demos.
  - Slice 4 holds 1 Phase 1 demo fanning out to 4 Phase 2 demos.
  - The merge lane (rendered as SLICE 6) holds 1 Phase 2 demo (fed by 3 Phase 1 demos)
    and 1 Phase 3 demo (fed by 12 demos across all 5 slices, including all 4 Slice 4
    Phase 2 demos plus the Phase 2 merge demo).
"""
from __future__ import annotations

import json
import math
import re
import unittest
from pathlib import Path

from core.convert import load_map_file
from core.validate import check_epic_map
from render.html import render_html
from render.layout import MERGE_HEADER_H, approx_text_w, compute_epic_layout
from render.theme import load_theme

ROOT = Path(__file__).resolve().parent.parent


def _action(aid: str, summary: str, *, execution: str = "INTERACTIVE", driver: str = "human-driven", surfaces: list[str] | None = None, intervention: str = "human-eyes") -> dict:
    return {
        "id": aid,
        "summary": summary,
        "execution": execution,
        "driver": driver,
        "surfaces": surfaces if surfaces is not None else ["ui"],
        "intervention": intervention,
    }


def _demo(did: str, num: int, lane: str, phase: int, name: str, *, det: bool = False) -> dict:
    act = (
        _action(f"{did}-act", f"Run automated check for {name}", execution="DETERMINISTIC", driver="harness-driven", surfaces=["api"], intervention="none")
        if det
        else _action(f"{did}-act", f"Open screen and confirm {name}")
    )
    return {
        "id": did,
        "demo": num,
        "lane_id": lane,
        "phase": phase,
        "name": name,
        "demo_line": f"Demonstrate that {name.lower()} works as specified.",
        "value_statement": f"Proves {name.lower()} works reliably for operators.",
        "observable": f"Trigger the flow and observe that {name.lower()} succeeds clearly.",
        "actions": [act],
        "acceptance_criteria": [f"{name} passes verification."],
    }


def _synthetic_multiphase_doc() -> dict:
    lanes = [
        {"id": "slice-1", "name": "Slice 1: Core API", "kind": "slice"},
        {"id": "slice-2", "name": "Slice 2: Messaging", "kind": "slice"},
        {"id": "slice-3", "name": "Slice 3: Error Handling", "kind": "slice"},
        {"id": "slice-4", "name": "Slice 4: Guided Views", "kind": "slice"},
        {"id": "slice-5", "name": "Slice 5: Visual Theme", "kind": "slice"},
        {"id": "merge-1", "name": "End-to-End Signoff", "kind": "merge", "span": [2, 3]},
    ]
    demos = [
        _demo("d1", 1, "slice-1", 1, "Status endpoint reports live state"),
        _demo("d2", 2, "slice-1", 1, "Destructive actions ask confirmation"),
        _demo("d3", 3, "slice-1", 1, "Run view reports exact output"),
        _demo("d4", 4, "slice-2", 1, "Navigation grouped by task"),
        _demo("d5", 5, "slice-2", 1, "No raw codes in responses", det=True),
        _demo("d6", 6, "slice-3", 1, "Errors format as full sentences", det=True),
        _demo("d7", 7, "slice-3", 1, "Empty states show guidance"),
        _demo("d8", 8, "slice-3", 1, "Sign-in failures stay clear"),
        _demo("d9", 9, "slice-4", 1, "Approved navigation map"),
        _demo("d14", 10, "slice-5", 1, "Shared palette applied to views"),
        _demo("d15", 11, "slice-5", 1, "Setup screen uses shared palette"),
        _demo("d10", 12, "slice-4", 2, "Single getting-started view"),
        _demo("d11", 13, "slice-4", 2, "Welcome banner matches role"),
        _demo("d12", 14, "slice-4", 2, "Primary action opens workspace"),
        _demo("d13", 15, "slice-4", 2, "Access controls in one panel"),
        _demo("d16", 16, "merge-1", 2, "Automated quality guard in CI", det=True),
        _demo("d17", 17, "merge-1", 3, "Operator completes full workflow"),
    ]
    edges = [
        # Slice 4 Phase 1 -> Phase 2 fan-out
        {"from": "d9", "to": "d10", "label": "Layout", "intent": "Uses approved navigation map."},
        {"from": "d9", "to": "d11", "label": "Layout", "intent": "Uses approved navigation map."},
        {"from": "d9", "to": "d12", "label": "Layout", "intent": "Uses approved navigation map."},
        {"from": "d9", "to": "d13", "label": "Layout", "intent": "Uses approved navigation map."},
        # Phase 1 -> Phase 2 merge demo d16
        {"from": "d1", "to": "d16", "label": "Checked", "intent": "Included in CI guard."},
        {"from": "d5", "to": "d16", "label": "Checked", "intent": "Included in CI guard."},
        {"from": "d6", "to": "d16", "label": "Checked", "intent": "Included in CI guard."},
        # Phase 1 & Phase 2 -> Phase 3 merge demo d17 (12 incoming edges)
        *[
            {"from": src, "to": "d17", "label": "Feeds", "intent": "Verified in end-to-end run."}
            for src in ("d2", "d3", "d4", "d7", "d8", "d16", "d10", "d11", "d12", "d13", "d14", "d15")
        ],
    ]
    return {
        "template": "epic-map-v3",
        "version": 1,
        "kind": "epic-map",
        "epic": {
            "id": "operator-workspace",
            "number": 42,
            "title": "Self-service operator workspace",
            "outcome": "An operator can configure and run a workflow end to end using clear screens.",
        },
        "phases": [
            {"phase": 1, "working": "Core slices demonstrate independent capabilities."},
            {"phase": 2, "working": "Guided views and CI guard verify quality."},
            {"phase": 3, "working": "Operator completes the full workflow end to end."},
        ],
        "lanes": lanes,
        "shared_contract": [
            {
                "name": "ErrorFormatter",
                "kind": "function",
                "value_or_signature": "formatError(err) -> {message, nextStep}",
                "owner_slice": "slice-3",
                "consumers": ["slice-1", "slice-4"],
            }
        ],
        "demos": demos,
        "edges": edges,
        "approval": {"required": True, "state": "proposed"},
    }


def _seg_intersects_box(a: tuple[float, float], b: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    """True if line segment a->b passes through the interior of box (bx, by, bw, bh)."""
    bx, by, bw, bh = box
    x0, y0 = a
    x1, y1 = b
    steps = max(4, int(math.hypot(x1 - x0, y1 - y0) / 2.0))
    for i in range(1, steps):
        t = i / steps
        px = x0 + (x1 - x0) * t
        py = y0 + (y1 - y0) * t
        if bx < px < bx + bw and by < py < by + bh:
            return True
    return False


def _dist_to_box(px: float, py: float, box: tuple[float, float, float, float]) -> float:
    bx, by, bw, bh = box
    dx = max(bx - px, 0.0, px - (bx + bw))
    dy = max(by - py, 0.0, py - (by + bh))
    return math.hypot(dx, dy)


def _extract_script_json(html: str, script_id: str) -> dict:
    m = re.search(
        rf'<script[^>]+id="{re.escape(script_id)}"[^>]*>(.*?)</script>',
        html,
        re.DOTALL,
    )
    if not m:
        raise AssertionError(f"Script id={script_id!r} not found in rendered HTML")
    return json.loads(m.group(1).replace(r"<\/", "</"))


class TestMultiphaseMergeRouting(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = _synthetic_multiphase_doc()
        self.theme = load_theme("default")
        self.layout = compute_epic_layout(self.doc, self.theme)
        self.cards = {c["demo"]["id"]: c for c in self.layout["cards"]}

    def test_synthetic_fixture_validates(self) -> None:
        res = check_epic_map(self.doc)
        self.assertTrue(res["ok"], f"Fixture failed validation: {res['errors']}")

    def test_no_merge_line_routes_backward(self) -> None:
        for e in self.layout["edges"]:
            if e["kind"] != "join-in":
                continue
            src = self.cards[e["from"]]
            src_right = src["x"] + src["w"]
            pts = e["points"]
            for px, _py in pts:
                self.assertGreaterEqual(
                    px, src_right - 0.5,
                    f"{e['from']}->{e['to']} went backward to x={px} < src_right={src_right}",
                )
            for (x0, _), (x1, _) in zip(pts, pts[1:]):
                self.assertGreaterEqual(
                    x1, x0 - 0.5,
                    f"{e['from']}->{e['to']} moved left from x={x0} to x={x1}",
                )

    def test_no_merge_line_intersects_any_card_including_own_source(self) -> None:
        for e in self.layout["edges"]:
            if e["kind"] != "join-in":
                continue
            pts = e["points"]
            for cid, c in self.cards.items():
                box = (c["x"], c["y"], c["w"], c["h"])
                for a, b in zip(pts, pts[1:]):
                    self.assertFalse(
                        _seg_intersects_box(a, b, box),
                        f"{e['from']}->{e['to']} intersects card {cid} between {a} and {b}",
                    )
                if cid not in (e["from"], e["to"]):
                    for px, py in pts:
                        d = _dist_to_box(px, py, box)
                        self.assertGreaterEqual(
                            d, 5.0,
                            f"{e['from']}->{e['to']} within {d:.1f}px of non-endpoint card {cid} at {(px, py)}",
                        )

    def test_no_merge_line_intersects_merge_lane_label(self) -> None:
        disp = self.layout.get("lane_labels") or {}
        top_lanes = [r for r in self.layout["lanes"] if r.get("header_layout") == "top"]
        self.assertTrue(top_lanes, "Expected a top-header merge lane")
        for r in top_lanes:
            lid = r["lane"]["id"]
            title_txt = disp[lid]["title"] if lid in disp else " ".join(r["label_lines"])
            label_w = 64.0 + approx_text_w(title_txt, font_size=12.5, bold=True)
            label_box = (r["x"] + 12.0, r["y"] + 2.0, label_w, MERGE_HEADER_H - 4.0)
            for e in self.layout["edges"]:
                if e["kind"] != "join-in":
                    continue
                pts = e["points"]
                for a, b in zip(pts, pts[1:]):
                    self.assertFalse(
                        _seg_intersects_box(a, b, label_box),
                        f"{e['from']}->{e['to']} intersects merge lane label box {label_box} between {a} and {b}",
                    )

    def test_feeding_slice_band_encloses_phase2_cards(self) -> None:
        slice4 = next(r for r in self.layout["lanes"] if r["lane"]["id"] == "slice-4")
        for cid in ("d9", "d10", "d11", "d12", "d13"):
            c = self.cards[cid]
            self.assertGreaterEqual(c["x"], slice4["x"] + 10, f"{cid} extends left of slice-4 band")
            self.assertLessEqual(
                c["x"] + c["w"], slice4["x"] + slice4["w"] - 10,
                f"{cid} right edge {c['x'] + c['w']} exceeds slice-4 band right {slice4['x'] + slice4['w']}",
            )
            self.assertGreaterEqual(c["y"], slice4["y"] + 10, f"{cid} extends above slice-4 band")
            self.assertLessEqual(
                c["y"] + c["h"], slice4["y"] + slice4["h"] - 10,
                f"{cid} extends below slice-4 band",
            )

    def test_embedded_html_json_round_trips_through_validator(self) -> None:
        for label, doc in (
            ("synthetic-multiphase", self.doc),
            ("webhook-delivery", load_map_file(ROOT / "examples" / "webhook-delivery.json")),
        ):
            html = render_html(doc)
            embedded = _extract_script_json(html, "map-data")
            derived = _extract_script_json(html, "map-derived")

            res = check_epic_map(embedded)
            self.assertTrue(res["ok"], f"{label}: embedded map-data failed validation: {res['errors']}")
            self.assertEqual(res["errors"], [], label)

            for d in embedded["demos"]:
                self.assertNotIn("execution", d, f"{label}: demo {d['id']} leaked derived field 'execution'")
                self.assertNotIn("execution_reasons", d, f"{label}: demo {d['id']} leaked derived field 'execution_reasons'")
                self.assertIn(d["id"], derived, f"{label}: derived metadata missing demo {d['id']}")
                self.assertIn(derived[d["id"]]["execution"], ("INTERACTIVE", "DETERMINISTIC"), label)
                self.assertIsInstance(derived[d["id"]]["execution_reasons"], list, label)



    def test_merge_lines_stay_separated_in_gutters(self) -> None:
        join_edges = [e for e in self.layout["edges"] if e["kind"] == "join-in"]
        # Check no two join-in lines share a vertical segment at the same x with overlapping y
        spans = []
        for e in join_edges:
            pts = e["points"]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if abs(x1 - x0) < 0.2 and abs(y1 - y0) > 4.0:
                    spans.append((round(x0, 1), min(y0, y1), max(y0, y1), e["from"], e["to"]))
        for i, a in enumerate(spans):
            for b in spans[i + 1:]:
                if abs(a[0] - b[0]) < 0.5 and a[1] < b[2] and b[1] < a[2]:
                    self.fail(f"{a[3]}->{a[4]} and {b[3]}->{b[4]} share a vertical at x={a[0]}")

        # Check no two join-in lines overlap for more than 20px outside a shared join zone
        for i, e1 in enumerate(join_edges):
            for e2 in join_edges[i + 1:]:
                zone = [e1["points"][-1]] if e1["to"] == e2["to"] else []
                segs2 = list(zip(e2["points"], e2["points"][1:]))
                shared = 0.0
                for a, b in zip(e1["points"], e1["points"][1:]):
                    seg = math.hypot(b[0] - a[0], b[1] - a[1])
                    n = max(1, int(seg))
                    for k in range(n):
                        px = a[0] + (b[0] - a[0]) * k / n
                        py = a[1] + (b[1] - a[1]) * k / n
                        if any(math.hypot(px - z[0], py - z[1]) < 40.0 for z in zone):
                            continue
                        best = min(
                            math.hypot(
                                px - (c[0] + max(0.0, min(1.0, ((px - c[0]) * (d[0] - c[0]) + (py - c[1]) * (d[1] - c[1])) / max(1e-9, (d[0] - c[0]) ** 2 + (d[1] - c[1]) ** 2))) * (d[0] - c[0])),
                                py - (c[1] + max(0.0, min(1.0, ((px - c[0]) * (d[0] - c[0]) + (py - c[1]) * (d[1] - c[1])) / max(1e-9, (d[0] - c[0]) ** 2 + (d[1] - c[1]) ** 2))) * (d[1] - c[1])),
                            )
                            for c, d in segs2
                        )
                        if best < 2.0:
                            shared += seg / n
                self.assertLessEqual(
                    shared, 20.0,
                    f"{e1['from']}->{e1['to']} and {e2['from']}->{e2['to']} overlap for {shared:.1f}px",
                )

if __name__ == "__main__":
    unittest.main()
