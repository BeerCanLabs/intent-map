"""Merge lines must stay separately traceable.

When one card feeds two or more merge points, each of its merge lines gets its own
horizontal run inside the source slice and its own exit port. No two merge lines may
run on top of each other for more than a few px, except where lines that feed the
same merge point converge into that merge point.

The check uses the example maps plus a small fictional variant of the webhook example
in which every feeding demo also feeds a second end-to-end demo, so several cards each
feed two merge points.
"""
from __future__ import annotations

import copy
import math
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

NEAR = 2.0          # px: two lines closer than this are drawn on top of each other
MAX_SHARED = 20.0   # px: longest stretch two merge lines may run together
JOIN_ZONE = 40.0    # px: around a shared merge point, lines feeding it converge on purpose


def _fan_out_map() -> dict:
    """Webhook example plus a second end-to-end demo fed by the same three demos."""
    doc = copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))
    end = next(d for d in doc["demos"] if d["id"] == "d6")
    second = copy.deepcopy(end)
    second["id"] = "d7"
    second["demo"] = 7
    second["name"] = "Verify replay from the delivery log"
    doc["demos"].append(second)
    feeding = sorted({e["from"] for e in doc["edges"] if e["to"] == "d6"})
    for src in feeding:
        doc["edges"].append({"from": src, "to": "d7", "label": "Second check",
                             "intent": "The second verification step uses the behavior this demo proves."})
    return doc


def _dist_to_segment(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _samples(points, step: float = 1.0):
    out = []
    for a, b in zip(points, points[1:]):
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(seg / step))
        for i in range(n):
            out.append((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, seg / n))
    return out


def _shared_length(e1: dict, e2: dict) -> float:
    """Length of e1 drawn within NEAR px of e2, outside the convergence zone of a shared merge point."""
    zone = []
    if e1["to"] == e2["to"]:
        zone.append(e1["points"][-1])
    segments = list(zip(e2["points"], e2["points"][1:]))
    total = 0.0
    for x, y, w in _samples(e1["points"]):
        if any(math.hypot(x - z[0], y - z[1]) < JOIN_ZONE for z in zone):
            continue
        if min(_dist_to_segment((x, y), a, b) for a, b in segments) < NEAR:
            total += w
    return total


def _horizontal_runs(points):
    """Horizontal stretches of a line, with consecutive flat samples joined into one run."""
    runs: list[list[float]] = []
    open_run = False
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if abs(y2 - y1) < 0.2 and abs(x2 - x1) > 0.05:
            lo, hi = min(x1, x2), max(x1, x2)
            if open_run and abs(runs[-1][0] - y1) < 0.2 and lo <= runs[-1][2] + 0.5:
                runs[-1][1] = min(runs[-1][1], lo)
                runs[-1][2] = max(runs[-1][2], hi)
            else:
                runs.append([y1, lo, hi])
            open_run = True
        else:
            open_run = False
    return [tuple(r) for r in runs if r[2] - r[1] > 0.5]


class TestMergeLinesStaySeparate(unittest.TestCase):

    def _layouts(self):
        theme = load_theme("default")
        out = [(name, fn(load_map_file(path), theme)) for name, path, fn in MAPS]
        out.append(("webhook-delivery with two end-to-end demos", compute_epic_layout(_fan_out_map(), theme)))
        return out

    def test_fixture_has_cards_that_feed_two_merge_points(self):
        lay = compute_epic_layout(_fan_out_map(), load_theme("default"))
        joins = [e for e in lay["edges"] if e["kind"] == "join-in"]
        targets_by_source: dict[str, set] = {}
        for e in joins:
            targets_by_source.setdefault(e["from"], set()).add(e["to"])
        self.assertTrue(any(len(t) >= 2 for t in targets_by_source.values()),
                        "fixture should have a card feeding two merge points")

    def test_no_two_merge_lines_run_on_top_of_each_other(self):
        for name, lay in self._layouts():
            joins = [e for e in lay["edges"] if e["kind"] == "join-in"]
            for i in range(len(joins)):
                for k in range(i + 1, len(joins)):
                    a, b = joins[i], joins[k]
                    shared = max(_shared_length(a, b), _shared_length(b, a))
                    self.assertLessEqual(
                        shared, MAX_SHARED,
                        f"{name}: {a['from']}->{a['to']} and {b['from']}->{b['to']} "
                        f"run together for {shared:.0f}px")

    def test_no_two_merge_lines_share_a_horizontal_run(self):
        for name, lay in self._layouts():
            joins = [e for e in lay["edges"] if e["kind"] == "join-in"]
            for i in range(len(joins)):
                for k in range(i + 1, len(joins)):
                    a, b = joins[i], joins[k]
                    for ya, xa1, xa2 in _horizontal_runs(a["points"]):
                        for yb, xb1, xb2 in _horizontal_runs(b["points"]):
                            if abs(ya - yb) >= NEAR:
                                continue
                            overlap = min(xa2, xb2) - max(xa1, xb1)
                            self.assertLessEqual(
                                overlap, MAX_SHARED,
                                f"{name}: {a['from']}->{a['to']} and {b['from']}->{b['to']} "
                                f"share a horizontal run of {overlap:.0f}px at y={ya:.0f}")

    def test_merge_lines_from_one_card_leave_from_separate_ports(self):
        for name, lay in self._layouts():
            starts: dict[str, list] = {}
            for e in lay["edges"]:
                if e["kind"] == "join-in":
                    starts.setdefault(e["from"], []).append((e["to"], e["points"][0]))
            for src, lst in starts.items():
                for i in range(len(lst)):
                    for k in range(i + 1, len(lst)):
                        gap = abs(lst[i][1][1] - lst[k][1][1])
                        self.assertGreaterEqual(
                            gap, 6.0,
                            f"{name}: merge lines from {src} to {lst[i][0]} and {lst[k][0]} "
                            f"leave the card {gap:.1f}px apart")


if __name__ == "__main__":
    unittest.main()
