"""Regression tests for v0.4.0 layout order (Map -> Intent -> Decisions) and unified Decisions table."""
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
from render.layout import all_decisions_of, compute_epic_layout, decision_counts
from render.svg import render_svg
from render.theme import resolve_theme
from tests.test_human_steps import base_map

THEME = resolve_theme("default")["theme"]

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None


def mixed_decisions_map() -> dict:
    doc = base_map()
    doc["upfront_decisions"] = [
        {
            "id": "freeze-window",
            "question": "Which short freeze window should be used during the cutover?",
            "why_needed": "Must be settled before approving the plan.",
            "expected_input": "Operations calendar and active pull request schedule",
            "options": ["Saturday 01:00 UTC", "Sunday 02:00 UTC"],
            "owner": "Release lead",
            "status": "open",
            "applies_to": ["d2"],
        }
    ]
    d4 = next(d for d in doc["demos"] if d["id"] == "d4")
    d4["human_steps"] = [
        {
            "id": "choose-fallback-identity",
            "kind": "decision",
            "when": "if-needed",
            "summary": "Choose fallback service identity if the default token loses access",
            "reason": "Only triggered if the post-cutover access check fails",
            "expected_input": "Access verification report from Demo 2 and Demo 3",
            "owner": "Platform admin",
        }
    ]
    return doc


class TestDecisionsLayoutAndSchema(unittest.TestCase):
    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_schema_accepts_expected_input_and_depends_on(self):
        doc = mixed_decisions_map()
        d4 = next(d for d in doc["demos"] if d["id"] == "d4")
        d4["human_steps"][0]["depends_on"] = ["d2", "d3"]
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        errs = list(jsonschema.Draft202012Validator(schema).iter_errors(doc))
        self.assertEqual(errs, [])
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])

    def test_validator_rejects_invalid_expected_input_and_depends_on(self):
        doc = mixed_decisions_map()
        doc["upfront_decisions"][0]["expected_input"] = "x"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("expected_input" in e for e in res["errors"]))

        doc2 = mixed_decisions_map()
        d4 = next(d for d in doc2["demos"] if d["id"] == "d4")
        d4["human_steps"][0]["depends_on"] = []
        res2 = check_map(doc2)
        self.assertFalse(res2["ok"])
        self.assertTrue(any("depends_on" in e for e in res2["errors"]))

    def test_page_and_svg_order_map_intent_decisions_contract_human(self):
        doc = mixed_decisions_map()
        doc["shared_contract"] = [
            {
                "name": "Cutover endpoint",
                "kind": "endpoint",
                "value_or_signature": "POST /v1/cutover",
                "owner_slice": "s1",
                "consumers": ["s1", "s2"],
            }
        ]
        for label, out in (("svg", render_svg(doc)), ("html", render_html(doc))):
            self.assertNotIn("Upfront Decisions", out, label)
            self.assertIn("Decisions", out, label)
            p_map = out.index("Phase 1")
            p_intent = out.index('class="intent-block')
            p_dec = out.index('id="decisions"')
            p_contract = out.index(">Shared Contract<")
            p_human = out.index(">Human Gates &amp; Actions<")
            self.assertLess(p_map, p_intent, label)
            self.assertLess(p_intent, p_dec, label)
            self.assertLess(p_dec, p_contract, label)
            self.assertLess(p_contract, p_human, label)

    def test_unified_decisions_includes_upfront_and_inline_with_dependencies_and_inputs(self):
        doc = mixed_decisions_map()
        rows = all_decisions_of(doc)
        self.assertEqual(len(rows), 2)
        up, inl = rows[0], rows[1]
        self.assertEqual(up["scope"], "upfront")
        self.assertEqual(up["code"], "D1")
        self.assertEqual(up["dependencies_text"], "None (upfront)")
        self.assertEqual(up["expected_input"], "Operations calendar and active pull request schedule")

        self.assertEqual(inl["scope"], "inline")
        self.assertEqual(inl["code"], "")  # No D-number on inline decisions
        self.assertIn("Demo 4", inl["dependencies_text"])
        self.assertEqual(inl["expected_input"], "Access verification report from Demo 2 and Demo 3")

        self.assertEqual(decision_counts(doc), (1, 0, 1))
        for out in (render_svg(doc), render_html(doc)):
            self.assertIn("None (upfront)", out)
            self.assertIn("Operations calendar", out)
            self.assertIn("schedule", out)
            self.assertIn("Access verification report", out)
            self.assertIn("1 open decision · 1 inline", out)

    def test_inline_only_decision_still_renders_decisions_table(self):
        doc = mixed_decisions_map()
        del doc["upfront_decisions"]
        self.assertEqual(decision_counts(doc), (0, 0, 1))
        for out in (render_svg(doc), render_html(doc)):
            self.assertIn('id="decisions"', out)
            self.assertIn("1 inline decision", out)
            self.assertNotIn("Upfront Decisions", out)

    def test_approved_map_still_fails_validation_with_open_upfront_decision(self):
        doc = mixed_decisions_map()
        doc["approval"]["state"] = "approved"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("remain open" in e for e in res["errors"]))


if __name__ == "__main__":
    unittest.main()
