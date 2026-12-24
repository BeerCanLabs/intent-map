"""Tests for D-number tags on demo cards and acceptance human steps (including skippable acceptance)."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.validate import check_map
from render.html import render_html
from render.layout import compute_epic_layout, human_step_counts, skipped_acceptance_count, stoppage_summary_text
from render.svg import render_svg
from render.theme import resolve_theme
from tests.test_human_steps import base_map

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

THEME = resolve_theme("default")["theme"]


def demo(doc, did):
    return next(d for d in doc["demos"] if d["id"] == did)


def tagged_map():
    doc = base_map()
    doc["upfront_decisions"] = [
        {"id": "freeze", "question": "Which maintenance window should freeze writes during the cutover?",
         "status": "answered", "answer": "Sunday 02:00 UTC", "applies_to": ["d2"]},
        {"id": "fallback", "question": "Which identity signs exports if the scheduled identity is retired?",
         "status": "open", "applies_to": ["d4", "d6"]},
    ]
    return doc


class TestDecisionTags(unittest.TestCase):
    def test_numbering_and_tags(self):
        doc = tagged_map()
        layout = compute_epic_layout(check_map(doc)["view"], THEME)
        self.assertEqual([r["code"] for r in layout["upfront"]["rows"]], ["D1", "D2"])
        cards = {c["demo"]["id"]: c for c in layout["cards"]}
        self.assertEqual([(t["label"], t["status"]) for t in cards["d2"]["dtags"]], [("D1", "answered")])
        self.assertEqual([(t["label"], t["status"]) for t in cards["d4"]["dtags"]], [("D2?", "open")])
        self.assertIn("dtags", cards["d6"])
        self.assertNotIn("dtags", cards["d1"])
        # tags never create stop gates
        self.assertEqual(layout["stop_gates"], [])
        svg = render_svg(doc)
        self.assertIn('class="decision-tag decision-tag-answered" data-upfront-code="D1"', svg)
        self.assertEqual(svg.count('class="decision-tag decision-tag-open"'), 2)
        self.assertNotIn("stop-gate human-marker", svg)
        html = render_html(doc)
        self.assertIn('href="#upfront-D1"', html)
        self.assertIn('id="upfront-D2"', html)
        self.assertIn("Applies to" if "Applies to" in html else "APPLIES TO", html)
        self.assertIn('data-demo-id="d4"', html)

    def test_explicit_code_override(self):
        doc = tagged_map()
        doc["upfront_decisions"][0]["code"] = "D9"
        svg = render_svg(doc)
        self.assertIn('data-upfront-code="D9"', svg)

    def test_tags_stay_inside_card_and_clear_of_pill(self):
        from render.svg import _decision_tag_layout, _pill_width
        layout = compute_epic_layout(check_map(tagged_map())["view"], THEME)
        for c in layout["cards"]:
            for t in _decision_tag_layout(c):
                self.assertGreaterEqual(t["x"], c["x"])
                self.assertLessEqual(t["x"] + t["w"], c["x"] + c["w"] - 10 - _pill_width("DETERMINISTIC") + 0.01)
                self.assertGreaterEqual(t["y"], c["y"])
                self.assertLessEqual(t["y"] + 16, c["y"] + c["h"])


def acceptance_map(skippable=None, risk=None, did="d6", when="before"):
    doc = base_map()
    step = {"id": "acc-1", "kind": "acceptance", "when": when,
            "summary": "Stakeholder accepts the end-to-end verification results before closing"}
    if skippable is not None:
        step["skippable"] = skippable
    if risk is not None:
        step["risk_acknowledged"] = risk
    demo(doc, did)["human_steps"] = [step]
    return doc


class TestAcceptance(unittest.TestCase):
    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_schema_accepts_acceptance_and_legacy_kinds(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        v = jsonschema.Draft202012Validator(schema)
        self.assertEqual(list(v.iter_errors(acceptance_map())), [])
        self.assertEqual(list(v.iter_errors(acceptance_map(True, "Risk accepted by the stakeholder."))), [])
        kinds = schema["properties"]["demos"]["items"]["properties"]["human_steps"]["items"]["properties"]["kind"]["enum"]
        self.assertEqual(kinds, ["approval", "decision", "manual-action", "acceptance"])

    def test_default_acceptance_is_stop_gate(self):
        doc = acceptance_map()
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        layout = compute_epic_layout(res["view"], THEME)
        self.assertEqual([g["label"] for g in layout["stop_gates"]], ["ACCEPTANCE"])
        self.assertEqual(human_step_counts(doc), (1, 0))
        self.assertIn(">ACCEPTANCE</text>", render_svg(doc))

    def test_skippable_acceptance_draws_no_gate_but_shows_in_table(self):
        doc = acceptance_map(True, "The stakeholder accepts that issues are caught by the later review.")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        layout = compute_epic_layout(res["view"], THEME)
        self.assertEqual(layout["stop_gates"], [])
        self.assertEqual(layout["if_needed_markers"], [])
        self.assertEqual(human_step_counts(doc), (0, 0))
        self.assertEqual(skipped_acceptance_count(doc), 1)
        for out in (render_svg(doc), render_html(doc)):
            self.assertIn("Skipped \u00b7 risk acknowledged", out)
            self.assertIn("Risk acknowledged:", out)
            self.assertIn("1 skipped risk", out)
            self.assertNotIn("stop-gate human-marker", out)
        # same geometry as a map without the skipped step
        plain = compute_epic_layout(base_map(), THEME)
        self.assertEqual(plain["width"], layout["width"])

    def test_skippable_acceptance_requires_risk(self):
        res = check_map(acceptance_map(True))
        self.assertFalse(res["ok"])
        self.assertTrue(any("must record risk_acknowledged" in e for e in res["errors"]), res["errors"])

    def test_skippable_on_other_kind_warns(self):
        doc = base_map()
        demo(doc, "d6")["human_steps"] = [{"id": "m-1", "kind": "manual-action", "when": "before", "skippable": True,
                                          "summary": "Install the delivery app from the admin console"}]
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("skippable only applies to acceptance" in w for w in res["warnings"]), res["warnings"])
        layout = compute_epic_layout(res["view"], THEME)
        self.assertEqual([g["label"] for g in layout["stop_gates"]], ["MANUAL"])

    def test_skipped_summary_text(self):
        self.assertEqual(stoppage_summary_text(2, 1, 1), "2 hard stops \u00b7 1 if needed \u00b7 1 skipped risk")
        self.assertEqual(stoppage_summary_text(0, 0, 2), "2 skipped risks")
        self.assertEqual(stoppage_summary_text(1, 0), "1 hard stop")


if __name__ == "__main__":
    unittest.main()
