"""Rendering rules for merge (join) lines.

These rules constrain how a diagram is drawn. They do not judge the design: any map
that validates must render with these invariants holding.

Rules checked on every example map and on the in-repo fixtures:
  R1  A join-in line never enters a card other than its own endpoints.
  R2  A join-in line never enters a feeding slice band other than its source's slice.
  R3  Join-in lines keep at least CLEARANCE px from every card except their endpoints.
  R4  Two join-in lines never share a vertical x (no stacked spines).
  R5  A join-in line never crosses a direct arrow that leaves the same source card.
  R6  Output is deterministic: rendering the same map twice gives the same bytes.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from core.convert import load_map_file
from render.layout import compute_epic_layout, compute_initiative_layout
from render.svg import render_svg
from render.theme import load_theme

ROOT = Path(__file__).resolve().parent.parent
CLEARANCE = 5.0  # px a merge line keeps from any card it does not end at
MAPS = [
    ("webhook-delivery", ROOT / "examples" / "webhook-delivery.json", compute_epic_layout),
    ("platform-modernization", ROOT / "examples" / "platform-modernization.json", compute_initiative_layout),
]


def _layout(path: Path, fn) -> dict:
    return fn(load_map_file(path), load_theme("default"))


def _inside(px: float, py: float, box: dict, pad: float = 0.0) -> bool:
    return (box["x"] - pad < px < box["x"] + box["w"] + pad
            and box["y"] - pad < py < box["y"] + box["h"] + pad)


def _dist_to_box(px: float, py: float, box: dict) -> float:
    dx = max(box["x"] - px, 0.0, px - (box["x"] + box["w"]))
    dy = max(box["y"] - py, 0.0, py - (box["y"] + box["h"]))
    return (dx * dx + dy * dy) ** 0.5


def _seg_cross(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return (o1 * o2 < 0) and (o3 * o4 < 0)


def _card_id(card: dict) -> str:
    item = card.get("demo") or card.get("epic") or {}
    return item.get("id", "")


class TestJoinLineRules(unittest.TestCase):

    def test_r1_join_lines_do_not_enter_other_cards(self):
        for name, path, fn in MAPS:
            lay = _layout(path, fn)
            cards = {_card_id(c): c for c in lay["cards"]}
            for e in lay["edges"]:
                if e["kind"] != "join-in":
                    continue
                ends = set(e["from"].split()) | set(e["to"].split())
                for px, py in e["points"]:
                    for cid, c in cards.items():
                        if cid in ends:
                            continue
                        self.assertFalse(_inside(px, py, c, pad=-1.0),
                                         f"{name}: {e['from']}->{e['to']} enters {cid} at {(px, py)}")

    def test_r2_join_lines_stay_out_of_other_feeding_bands(self):
        for name, path, fn in MAPS:
            lay = _layout(path, fn)
            cards = {_card_id(c): c for c in lay["cards"]}
            feed = [r for r in lay["lanes"] if r["lane"].get("kind") != "merge"]
            for e in lay["edges"]:
                if e["kind"] != "join-in":
                    continue
                src = cards.get(e["from"].split()[0])
                if src is None:
                    continue
                src_lane = None
                for r in feed:
                    if r["y"] <= src["y"] + src["h"] / 2 <= r["y"] + r["h"]:
                        src_lane = r
                self.assertIsNotNone(src_lane, f"{name}: no feeding band for {e['from']}")
                for px, py in e["points"]:
                    for r in feed:
                        if r is src_lane:
                            continue
                        self.assertFalse(_inside(px, py, r, pad=-1.0),
                                         f"{name}: {e['from']}->{e['to']} enters slice "
                                         f"{r['lane']['id']} at {(px, py)}")

    def test_r3_join_lines_keep_clearance_from_unrelated_cards(self):
        for name, path, fn in MAPS:
            lay = _layout(path, fn)
            cards = {_card_id(c): c for c in lay["cards"]}
            for e in lay["edges"]:
                if e["kind"] != "join-in":
                    continue
                ends = set(e["from"].split()) | set(e["to"].split())
                for px, py in e["points"]:
                    for cid, c in cards.items():
                        if cid in ends:
                            continue
                        d = _dist_to_box(px, py, c)
                        self.assertGreaterEqual(d, CLEARANCE,
                                                f"{name}: {e['from']}->{e['to']} within {d:.1f}px of {cid}")

    def test_r4_no_two_join_lines_share_a_vertical(self):
        for name, path, fn in MAPS:
            lay = _layout(path, fn)
            spans = []
            for e in lay["edges"]:
                if e["kind"] != "join-in":
                    continue
                pts = e["points"]
                for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                    if abs(x2 - x1) < 0.2 and abs(y2 - y1) > 4.0:
                        spans.append((round(x1, 1), min(y1, y2), max(y1, y2), e["from"], e["to"]))
            for i, a in enumerate(spans):
                for b in spans[i + 1:]:
                    if abs(a[0] - b[0]) < 0.5 and a[1] < b[2] and b[1] < a[2]:
                        self.fail(f"{name}: {a[3]}->{a[4]} and {b[3]}->{b[4]} share a vertical at x={a[0]}")

    def test_r5_join_lines_do_not_cross_direct_arrows_from_same_source(self):
        for name, path, fn in MAPS:
            lay = _layout(path, fn)
            by_src: dict[str, list[dict]] = {}
            for e in lay["edges"]:
                if e["kind"] in ("join-in", "direct"):
                    by_src.setdefault(e["from"], []).append(e)
            for src, edges in by_src.items():
                joins = [e for e in edges if e["kind"] == "join-in"]
                directs = [e for e in edges if e["kind"] == "direct"]
                for j in joins:
                    for d in directs:
                        for (a, b) in zip(j["points"], j["points"][1:]):
                            for (c, dd) in zip(d["points"], d["points"][1:]):
                                self.assertFalse(_seg_cross(a, b, c, dd),
                                                 f"{name}: join {j['to']} crosses direct {d['to']} from {src}")

    def test_r6_rendering_is_deterministic(self):
        for name, path, fn in MAPS:
            doc = load_map_file(path)
            self.assertEqual(render_svg(doc, theme="default"), render_svg(doc, theme="default"), name)


if __name__ == "__main__":
    unittest.main()
