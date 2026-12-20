"""Tests for the optional epic closure footer, layout invariants, smooth curve routing and breakdown warnings."""
from __future__ import annotations

import copy
import unittest
from pathlib import Path

from core.convert import load_map_file
from core.validate import check_epic_map
from render.layout import compute_epic_layout, compute_initiative_layout
from render.svg import render_svg
from render.theme import load_theme

ROOT = Path(__file__).resolve().parent.parent


def _closure():
    return {
        "title": "Epic closure: webhook delivery confirmed",
        "owner": "Release owner",
        "criteria": ["Signed deliveries reach a registered endpoint within seconds."],
        "check": {"driver": "harness-driven", "execution": "DETERMINISTIC", "surfaces": ["api"],
                  "summary": "Run the delivery harness and verify signatures and retries"},
        "confirm": {"driver": "human-driven", "execution": "INTERACTIVE", "surfaces": ["ui"],
                    "summary": "Replay one missed event from the CLI and confirm it arrives"},
    }


class TestClosure(unittest.TestCase):
    def setUp(self):
        self.doc = copy.deepcopy(load_map_file(ROOT / "examples" / "webhook-delivery.json"))

    def test_valid_closure_passes_and_renders_footer(self):
        self.doc["closure"] = _closure()
        res = check_epic_map(self.doc)
        self.assertTrue(res["ok"], res["errors"])
        layout = compute_epic_layout(self.doc, load_theme("default"))
        cl = layout["closure"]
        self.assertIsNotNone(cl)
        self.assertGreaterEqual(cl["y"], layout["grid_bottom"])
        svg = render_svg(self.doc, theme="default")
        self.assertIn('class="closure"', svg)
        self.assertIn("CHECK (DETERMINISTIC)", svg)
        self.assertIn("CONFIRM (INTERACTIVE)", svg)
        self.assertGreater(layout["height"], compute_epic_layout(load_map_file(ROOT / "examples" / "webhook-delivery.json"), load_theme("default"))["height"])

    def test_no_closure_means_no_footer(self):
        self.assertIsNone(compute_epic_layout(self.doc, load_theme("default"))["closure"])
        self.assertNotIn('class="closure"', render_svg(self.doc, theme="default"))

    def test_length_limits_enforced(self):
        for mutate, needle in (
            (lambda c: c.__setitem__("title", "T" * 141), "closure.title must be at most 140"),
            (lambda c: c.__setitem__("owner", "O" * 81), "closure.owner"),
            (lambda c: c.__setitem__("criteria", ["C" * 301]), "closure.criteria[0] must be 5 to 300"),
            (lambda c: c["check"].__setitem__("summary", "S" * 301), "closure.check.summary must be at most 300"),
        ):
            doc = copy.deepcopy(self.doc)
            doc["closure"] = _closure()
            mutate(doc["closure"])
            res = check_epic_map(doc)
            self.assertFalse(res["ok"])
            self.assertTrue(any(needle in e for e in res["errors"]), res["errors"])

    def test_limits_are_inclusive(self):
        self.doc["closure"] = _closure()
        self.doc["closure"]["title"] = "T" * 140
        self.doc["closure"]["criteria"] = ["C" * 300]
        self.assertTrue(check_epic_map(self.doc)["ok"], check_epic_map(self.doc)["errors"])

    def test_long_single_word_text_stays_inside_footer(self):
        self.doc["closure"] = _closure()
        self.doc["closure"]["title"] = "T" * 140
        self.doc["closure"]["criteria"] = ["C" * 300]
        layout = compute_epic_layout(self.doc, load_theme("default"))
        cl = layout["closure"]
        for line in cl["title_lines"] + [l for e in cl["entries"] for l in e["lines"]]:
            self.assertNotIn("…", line)
            self.assertLessEqual(len(line), 300)
        self.assertGreater(len(cl["title_lines"]), 1)

    def test_execution_kinds_and_unknown_fields(self):
        self.doc["closure"] = _closure()
        self.doc["closure"]["check"]["execution"] = "INTERACTIVE"
        self.assertFalse(check_epic_map(self.doc)["ok"])
        self.doc["closure"] = _closure()
        self.doc["closure"]["extra"] = 1
        self.assertFalse(check_epic_map(self.doc)["ok"])
        self.doc["closure"] = _closure()
        self.doc["closure"]["check"]["extra"] = 1
        self.assertFalse(check_epic_map(self.doc)["ok"])

    def test_closure_is_not_a_demo_and_edges_cannot_target_it(self):
        self.doc["closure"] = _closure()
        bad = copy.deepcopy(self.doc)
        bad["edges"].append({"from": "d6", "to": "closure", "label": "closes", "intent": "The last demo leads into closure."})
        self.assertFalse(check_epic_map(bad)["ok"])
        bad2 = copy.deepcopy(self.doc)
        bad2["demos"][0]["id"] = "closure"
        self.assertTrue(any("closure" in e for e in check_epic_map(bad2)["errors"]))


class TestLayoutKeptFromMain(unittest.TestCase):
    def test_post_merge_slice_centered_and_feeding_bands_end_before_it(self):
        for name, fn in (("webhook-delivery.json", compute_epic_layout), ("platform-modernization.json", compute_initiative_layout)):
            layout = fn(load_map_file(ROOT / "examples" / name), load_theme("default"))
            feed = [l for l in layout["lanes"] if l["lane"].get("kind") != "merge"]
            post = [l for l in layout["lanes"] if l["lane"].get("kind") == "merge"]
            self.assertTrue(post, name)
            for fl in feed:
                self.assertLessEqual(fl["x"] + fl["w"], post[0]["x"], name)
            feed_mid = (min(l["y"] for l in feed) + max(l["y"] + l["h"] for l in feed)) / 2.0
            post_mid = (min(l["y"] for l in post) + max(l["y"] + l["h"] for l in post)) / 2.0
            self.assertAlmostEqual(post_mid, feed_mid, delta=2.0, msg=name)


class TestSmoothCurveRouting(unittest.TestCase):
    def _layout(self, name):
        return compute_epic_layout(load_map_file(ROOT / "examples" / name), load_theme("default"))

    def test_dependency_lines_are_smooth_curves_without_corridor_runs(self):
        # Routing module is identical to main: smooth cubic curves, no straight corridor runs.
        for name, fn in (("webhook-delivery.json", compute_epic_layout), ("platform-modernization.json", compute_initiative_layout)):
            layout = fn(load_map_file(ROOT / "examples" / name), load_theme("default"))
            for e in layout["edges"]:
                if e["kind"] == "join-out":
                    continue
                self.assertIn(" C ", e["d"], (name, e["from"], e["to"]))
                if e["kind"] == "join-in" and " L " in e["d"]:
                    # Only the pre-existing gutter bypass may contain a straight segment.
                    self.assertEqual(e["d"].count(" L "), 1, (name, e["d"]))
        src = (ROOT / "render" / "routing.py").read_text()
        self.assertNotIn("corridor", src.lower())

    def test_curves_do_not_cross_cards(self):
        for name in ("webhook-delivery.json", "platform-modernization.json"):
            layout = self._layout(name) if name.startswith("webhook") else compute_initiative_layout(load_map_file(ROOT / "examples" / name), load_theme("default"))
            for e in layout["edges"]:
                srcs = set(e["from"].split())
                for x, y in e["points"]:
                    for c in layout["cards"]:
                        item = c.get("demo") or c.get("epic")
                        cid = item["id"]
                        if cid in srcs or cid == e["to"]:
                            continue
                        inside = c["x"] + 1 < x < c["x"] + c["w"] - 1 and c["y"] + 1 < y < c["y"] + c["h"] - 1
                        self.assertFalse(inside, (name, e["from"], e["to"], cid))

    def test_join_in_lines_still_end_at_their_join_dot(self):
        layout = self._layout("webhook-delivery.json")
        j = layout["join_nodes"][0]
        for e in layout["edges"]:
            if e["kind"] == "join-in":
                self.assertAlmostEqual(e["points"][-1][0], j["x"], delta=0.2)
                self.assertAlmostEqual(e["points"][-1][1], j["y"], delta=0.2)


if __name__ == "__main__":
    unittest.main()
