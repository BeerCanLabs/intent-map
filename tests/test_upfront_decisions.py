"""Regression tests for optional root-level upfront_decisions[] (decisions answered before map approval)."""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.convert import load_map_file, normalize_epic_map
from core.validate import check_map
from render.html import render_html
from render.layout import compute_epic_layout, upfront_counts, upfront_summary_text
from render.svg import render_svg
from render.theme import resolve_theme
from tests.test_human_steps import base_map  # noqa: E402

EXAMPLE = ROOT / "examples" / "webhook-delivery.json"
THEME = resolve_theme("default")["theme"]

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

OPEN = {
    "id": "agree-freeze-window",
    "question": "Which maintenance window should freeze ledger writes during the cutover?",
    "why_needed": "The window affects support staffing and must be agreed before approval.",
    "options": ["Saturday 01:00-03:00 UTC", "Sunday 02:00-04:00 UTC"],
    "owner": "Operations lead",
    "status": "open",
}
ANSWERED = {
    "id": "fallback-identity-policy",
    "question": "Which identity signs settlement exports if the scheduled identity is retired?",
    "options": ["Keep the scheduled identity", "Use the finance service identity"],
    "owner": "Finance lead",
    "status": "answered",
    "answer": "Use the finance service identity",
}


def with_upfront(items=None, state=None) -> dict:
    doc = base_map()
    doc["upfront_decisions"] = copy.deepcopy([OPEN, ANSWERED] if items is None else items)
    if state:
        doc["approval"]["state"] = state
    return doc


def schema_errors(doc: dict) -> list:
    schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
    return list(jsonschema.Draft202012Validator(schema).iter_errors(doc))


class TestUpfrontSchema(unittest.TestCase):
    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_valid_shapes(self):
        self.assertEqual(schema_errors(base_map()), [])
        self.assertEqual(schema_errors(with_upfront()), [])
        minimal = with_upfront([{"id": "scope-boundary", "question": "Which services are in scope for this cutover?"}])
        self.assertEqual(schema_errors(minimal), [])
        self.assertTrue(check_map(minimal)["ok"])

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_invalid_shapes(self):
        bad_status = copy.deepcopy(OPEN)
        bad_status["status"] = "pending"
        extra = copy.deepcopy(OPEN)
        extra["note"] = "unexpected"
        few = copy.deepcopy(OPEN)
        few["options"] = ["Only one choice"]
        many = copy.deepcopy(OPEN)
        many["options"] = [f"Choice {i}" for i in range(7)]
        short = {"id": "short-q", "question": "Too short"}
        missing = {"id": "no-question"}
        for item in (bad_status, extra, few, many, short, missing):
            self.assertTrue(schema_errors(with_upfront([item])), item)
            self.assertFalse(check_map(with_upfront([item]))["ok"], item)
        root_extra = base_map()
        root_extra["upfront"] = []
        self.assertTrue(schema_errors(root_extra))


class TestUpfrontValidator(unittest.TestCase):
    def test_valid_and_preserved(self):
        doc = with_upfront()
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["view"]["upfront_decisions"], doc["upfront_decisions"])
        out, tpl = normalize_epic_map(doc)
        self.assertEqual(tpl, "epic-map-v3")
        self.assertEqual(out["upfront_decisions"], doc["upfront_decisions"])
        html = render_html(doc)
        m = re.search(r'<script type="application/json" id="map-data">(.*?)</script>', html, re.S)
        self.assertIsNotNone(m)
        self.assertEqual(json.loads(m.group(1).replace("<\\/", "</"))["upfront_decisions"], doc["upfront_decisions"])

    def test_duplicate_id_rejected(self):
        dup = copy.deepcopy(OPEN)
        res = check_map(with_upfront([OPEN, dup]))
        self.assertFalse(res["ok"])
        self.assertTrue(any("listed twice" in e for e in res["errors"]), res["errors"])

    def test_not_a_list_rejected(self):
        doc = base_map()
        doc["upfront_decisions"] = {"id": "x"}
        self.assertFalse(check_map(doc)["ok"])

    def test_answered_without_answer_warns(self):
        item = copy.deepcopy(ANSWERED)
        item.pop("answer")
        res = check_map(with_upfront([item]))
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("marked answered but has no answer" in w for w in res["warnings"]), res["warnings"])

    def test_approved_with_open_decisions_is_an_error(self):
        res = check_map(with_upfront(state="approved"))
        self.assertFalse(res["ok"])
        self.assertIn(
            "Epic is marked approved while 1 upfront decision(s) remain open: every upfront decision must be answered before the map can be approved",
            res["errors"],
        )
        # omitted status counts as open
        no_status = copy.deepcopy(OPEN)
        no_status.pop("status")
        res = check_map(with_upfront([no_status], state="approved"))
        self.assertFalse(res["ok"])
        # proposed maps with open decisions warn but stay valid
        res = check_map(with_upfront())
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("1 upfront decision(s) remain open" in w for w in res["warnings"]), res["warnings"])
        # approved maps whose decisions are all answered pass
        res = check_map(with_upfront([ANSWERED], state="approved"))
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("remain open" in w for w in res["warnings"]), res["warnings"])

    def test_applies_to_and_code_validation(self):
        good = copy.deepcopy(ANSWERED)
        good["applies_to"] = ["d2"]
        good["code"] = "D7"
        self.assertTrue(check_map(with_upfront([good]))["ok"])
        bad = copy.deepcopy(ANSWERED)
        bad["applies_to"] = ["no-such-demo"]
        res = check_map(with_upfront([bad]))
        self.assertFalse(res["ok"])
        self.assertTrue(any("is not a known demo id" in e for e in res["errors"]), res["errors"])
        empty = copy.deepcopy(ANSWERED)
        empty["applies_to"] = []
        self.assertFalse(check_map(with_upfront([empty]))["ok"])
        bad_code = copy.deepcopy(ANSWERED)
        bad_code["code"] = "X1"
        self.assertFalse(check_map(with_upfront([bad_code]))["ok"])
        if jsonschema is not None:
            self.assertEqual(schema_errors(with_upfront([good])), [])
            self.assertTrue(schema_errors(with_upfront([empty])))
            self.assertTrue(schema_errors(with_upfront([bad_code])))


class TestUpfrontRendering(unittest.TestCase):
    def layout(self, doc):
        return compute_epic_layout(check_map(doc)["view"], THEME)

    def test_panel_above_phase_headers_and_shifts_grid(self):
        plain = self.layout(base_map())
        up = self.layout(with_upfront())
        self.assertIsNone(plain["upfront"])
        panel = up["upfront"]
        self.assertIsNotNone(panel)
        self.assertGreater(panel["y"], 48)
        self.assertLessEqual(panel["y"] + panel["h"], up["header_y"])
        shift = up["header_y"] - plain["header_y"]
        self.assertGreater(shift, panel["h"])
        for a, b in zip(plain["cards"], up["cards"]):
            self.assertAlmostEqual(b["y"] - a["y"], shift, delta=0.01)
            self.assertEqual(a["x"], b["x"])
        self.assertAlmostEqual(up["height"] - plain["height"], shift, delta=1.0)
        self.assertEqual([r["status"] for r in panel["rows"]], ["open", "answered"])
        self.assertEqual(panel["subtitle"], "Answer these before approving this map.")
        # rows do not overlap each other and stay inside the panel
        rows = panel["rows"]
        self.assertLessEqual(rows[0]["y"] + rows[0]["h"], rows[1]["y"] + 0.01)
        self.assertLessEqual(rows[-1]["y"] + rows[-1]["h"], panel["y"] + panel["h"] + 0.01)

    def test_svg_and_html_contents(self):
        doc = with_upfront()
        for out in (render_svg(doc), render_html(doc)):
            self.assertIn('id="upfront-decisions"', out)
            self.assertIn("Upfront Decisions", out)
            self.assertIn("Answer these before approving this map.", out)
            self.assertIn(">OPEN</text>", out)
            self.assertIn(">ANSWERED</text>", out)
            self.assertIn(">Use the finance service identity</text>", out)
            self.assertIn(">D1</text>", out)
            self.assertIn(">D2</text>", out)
            self.assertIn("APPLIES TO", out)
            self.assertIn("Saturday 01:00-03:00 UTC", out)
            self.assertIn("1 open upfront", out)
            self.assertLess(out.index('class="intent-block"'), out.index('id="upfront-decisions"'))
            self.assertLess(out.index('id="upfront-decisions"'), out.index("Phase 1"))
        self.assertIn('href="#upfront-decisions"', render_html(doc))

    def test_all_answered_state(self):
        second = copy.deepcopy(OPEN)
        second["status"] = "answered"
        second["answer"] = "Sunday 02:00-04:00 UTC"
        doc = with_upfront([second, ANSWERED])
        svg = render_svg(doc)
        self.assertIn("All upfront decisions answered.", svg)
        self.assertIn("2/2 upfront answered", svg)
        self.assertNotIn("open upfront", svg)
        self.assertEqual(self.layout(doc)["upfront"]["subtitle"], "All upfront decisions answered.")

    def test_header_pill_text(self):
        self.assertEqual(upfront_summary_text(1, 0), "1 open upfront")
        self.assertEqual(upfront_summary_text(2, 1), "2 open upfront")
        self.assertEqual(upfront_summary_text(0, 1), "1/1 upfront answered")
        self.assertEqual(upfront_counts(with_upfront()), (1, 1))
        self.assertEqual(upfront_counts(base_map()), (0, 0))

    def test_empty_list_and_absent_render_identically(self):
        empty = base_map()
        empty["upfront_decisions"] = []
        self.assertEqual(render_svg(empty), render_svg(base_map()))
        svg = render_svg(base_map())
        self.assertNotIn("upfront-decisions", svg)
        html = render_html(base_map())
        self.assertNotIn('id="upfront-decisions"', html)
        for out in (svg, html):
            self.assertNotIn("Upfront Decisions", out)

    def test_existing_example_svg_matches_baseline(self):
        svg = render_svg(load_map_file(EXAMPLE), theme="default")
        self.assertEqual(
            hashlib.sha256(svg.encode("utf-8")).hexdigest(),
            "b995659481e66f022429784ebc326d43bc23b11af4b13c35a762e311ad633fe7",
        )


if __name__ == "__main__":
    unittest.main()
