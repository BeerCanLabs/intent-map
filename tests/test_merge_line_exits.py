"""Merge lines leave their exit port straight.

A merge line should run straight east, horizontally, at the height of its own exit port
whenever that straight path to the slice's right edge is clear of cards and stays inside
the slice. It may only change height when something blocks the straight path.

Checked on the example maps and on a fictional variant of the webhook example in which
every feeding demo also feeds a second end-to-end demo, so several cards each send two
merge lines.
"""
from __future__ import annotations

import copy
import unittest
from pathlib import Path

from core.convert import load_map_file
from render.layout import compute_epic_layout, compute_initiative_layout
from render.theme import load_theme

ROOT = Path(__file__).resolve().parent.parent
MAPS = [
    ("webhook-delivery", ROOT / "examples" / "webhook-delivery.json", compute_epic_layout),
    ("platform-modernization", ROOT / "examples" / "platform-modernization.json", compute_initiative_layout),
]
TOL = 1.5        # px: a line within this of its port height still counts as straight
CARD_PAD = 3.0   # px: clearance a straight run keeps from other cards
LINE_GAP = 6.0   # px: two merge lines closer than this along a shared stretch count as overlapping


def _fan_out_map() -> dict:
    doc = copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))
    end = next(d for d in doc["demos"] if d["id"] == "d6")
    second = copy.deepcopy(end)
    second["id"] = "d7"
    second["demo"] = 7
    second["name"] = "Verify replay from the delivery log"
    doc["demos"].append(second)
    for src in sorted({e["from"] for e in doc["edges"] if e["to"] == "d6"}):
        doc["edges"].append({"from": src, "to": "d7", "label": "Second check",
                             "intent": "The second verification step uses the behavior this demo proves."})
    return doc


def _card_id(card: dict) -> str:
    item = card.get("demo") or card.get("epic") or {}
    return item.get("id", "")


def _slice_of(lay: dict, card: dict):
    mid = card["y"] + card["h"] / 2
    for r in lay["lanes"]:
        if r["lane"].get("kind") != "merge" and r["y"] <= mid <= r["y"] + r["h"]:
            return r
    return None


def _straight_path_clear(lay: dict, cards: dict, edge: dict) -> bool:
    """True when a horizontal run at the exit port's height reaches the slice's right edge
    without touching another card, leaving the slice, or running along another merge line."""
    src = cards[edge["from"]]
    lane = _slice_of(lay, src)
    if lane is None:
        return False
    x0 = edge["points"][0][0]
    y0 = edge["points"][0][1]
    feed_right = max(r["x"] + r["w"] for r in lay["lanes"] if r["lane"].get("kind") != "merge")
    if not (lane["y"] + CARD_PAD < y0 < lane["y"] + lane["h"] - CARD_PAD):
        return False
    for cid, c in cards.items():
        if cid == edge["from"]:
            continue
        if c["x"] + c["w"] <= x0 or c["x"] >= feed_right:
            continue
        if c["y"] - CARD_PAD <= y0 <= c["y"] + c["h"] + CARD_PAD:
            return False
    for other in lay["edges"]:
        if other["kind"] != "join-in" or other is edge:
            continue
        close = 0
        for px, py in other["points"]:
            if x0 <= px <= feed_right and abs(py - y0) < LINE_GAP:
                close += 1
        if close >= 3:
            return False
    return True


def _height_change_inside_slice(lay: dict, cards: dict, edge: dict) -> float:
    """Largest vertical departure from the exit port height before the line leaves its slice."""
    src = cards[edge["from"]]
    feed_right = max(r["x"] + r["w"] for r in lay["lanes"] if r["lane"].get("kind") != "merge")
    y0 = edge["points"][0][1]
    worst = 0.0
    for px, py in edge["points"]:
        if px > feed_right:
            break
        worst = max(worst, abs(py - y0))
    return worst


class TestMergeLineExits(unittest.TestCase):

    def _layouts(self):
        theme = load_theme("default")
        out = [(name, fn(load_map_file(path), theme)) for name, path, fn in MAPS]
        out.append(("webhook-delivery with two end-to-end demos", compute_epic_layout(_fan_out_map(), theme)))
        return out

    def test_merge_lines_do_not_change_height_without_an_obstacle(self):
        for name, lay in self._layouts():
            cards = {_card_id(c): c for c in lay["cards"]}
            for e in lay["edges"]:
                if e["kind"] != "join-in":
                    continue
                change = _height_change_inside_slice(lay, cards, e)
                if change <= TOL:
                    continue
                self.assertFalse(
                    _straight_path_clear(lay, cards, e),
                    f"{name}: merge line {e['from']}->{e['to']} leaves its port at "
                    f"y={e['points'][0][1]:.0f} and changes height by {change:.0f}px inside its slice, "
                    f"although the straight path east is clear")

    def test_merge_lines_from_one_card_leave_from_separate_ports(self):
        for name, lay in self._layouts():
            starts: dict[str, list] = {}
            for e in lay["edges"]:
                if e["kind"] == "join-in":
                    starts.setdefault(e["from"], []).append(e["points"][0][1])
            for src, ys in starts.items():
                ys = sorted(ys)
                for a, b in zip(ys, ys[1:]):
                    self.assertGreaterEqual(b - a, LINE_GAP,
                                            f"{name}: two merge lines leave {src} only {b - a:.1f}px apart")


if __name__ == "__main__":
    unittest.main()
