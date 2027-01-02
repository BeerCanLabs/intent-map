"""Tests for Intent Map v0.13.0 (epic-map-v4): per-demo outputs, output_home, plain-outcome test_cases, and linked green checks."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.convert import load_map_file, v3_to_v4
from core.outputs import DEFAULT_OUTPUT_HOME, OUTPUT_KINDS, is_placeholder_location, output_home_of, resolve_output_link
from core.validate import check_map
from render.html import render_html
from render.svg import render_svg

try:
    import jsonschema
except ImportError:  # pragma: no cover
    jsonschema = None

WEBHOOK = ROOT / "examples" / "webhook-delivery.json"
REFUNDS = ROOT / "examples" / "order-refunds-progress.json"
HANDOFF = ROOT / "examples" / "complete-handoff.json"
LEGACY = ROOT / "tests" / "fixtures" / "legacy-classification.json"
SCHEMA_V4 = ROOT / "schemas" / "epic-map-v4.schema.json"


def _doc(path: Path = WEBHOOK) -> dict:
    return copy.deepcopy(load_map_file(path))


class OutputsAndTestCasesValidationTest(unittest.TestCase):
    def test_v4_requires_output_on_every_demo(self):
        doc = _doc(WEBHOOK)
        del doc["demos"][0]["output"]
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("needs an output object" in e for e in res["errors"]), res["errors"])

    def test_v3_without_output_warns_but_stays_valid(self):
        doc = _doc(LEGACY)
        self.assertEqual(doc["template"], "epic-map-v3")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("epic-map-v3 compatibility" in w for w in res["warnings"]), res["warnings"])

    def test_all_five_output_kinds_accepted_and_unknown_rejected(self):
        for kind in OUTPUT_KINDS:
            with self.subTest(kind=kind):
                doc = _doc(WEBHOOK)
                doc["demos"][0]["output"]["kind"] = kind
                res = check_map(doc)
                self.assertTrue(res["ok"], res["errors"])
        bad = _doc(WEBHOOK)
        bad["demos"][0]["output"]["kind"] = "slide-deck"
        res = check_map(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("output.kind" in e for e in res["errors"]), res["errors"])

    def test_placeholder_location_allowed_until_done_and_unsafe_always_rejected(self):
        for ph in ("TBD", "TBD — docs/spike.md", "<link when done>", "[pending]"):
            self.assertTrue(is_placeholder_location(ph), ph)
            doc = _doc(WEBHOOK)
            doc["demos"][0]["output"]["location"] = ph
            res = check_map(doc)
            self.assertTrue(res["ok"], (ph, res["errors"]))

        for unsafe in ("javascript:alert(1)", "data:text/html,hi", "http://example.com/a", "file:///etc/passwd", "//evil.example/x"):
            doc = _doc(WEBHOOK)
            doc["demos"][0]["output"]["location"] = unsafe
            res = check_map(doc)
            self.assertFalse(res["ok"], unsafe)
            self.assertTrue(any("not a safe link" in e for e in res["errors"]), (unsafe, res["errors"]))

    def test_completed_demo_with_placeholder_location_warns(self):
        doc = _doc(REFUNDS)
        doc["demos"][2].pop("progress", None)
        doc["demos"][2]["completed"] = True
        doc["demos"][2]["output"]["location"] = "TBD"
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("still a placeholder" in w for w in res["warnings"]), res["warnings"])

    def test_done_test_rejects_placeholders_and_short_text(self):
        for bad_dt in ("TBD", "short"):
            doc = _doc(WEBHOOK)
            doc["demos"][0]["output"]["done_test"] = bad_dt
            res = check_map(doc)
            self.assertFalse(res["ok"], bad_dt)

    def test_output_home_resolution_and_fallback(self):
        doc = _doc(REFUNDS)
        # Code output is not prefixed by output_home
        self.assertEqual(resolve_output_link(doc, doc["demos"][0]), "https://example.com/shop/refunds/pull/101")
        # Non-code output resolves under explicit output_home
        self.assertEqual(resolve_output_link(doc, doc["demos"][1]), "docs/refunds/staging-ledger-reversal-walkthrough.md")
        # Placeholder returns None
        self.assertIsNone(resolve_output_link(doc, doc["demos"][2]))
        # Without output_home, bare non-code filename falls back to DEFAULT_OUTPUT_HOME
        doc.pop("output_home", None)
        self.assertEqual(output_home_of(doc), DEFAULT_OUTPUT_HOME)
        self.assertEqual(resolve_output_link(doc, doc["demos"][1]), "docs/outputs/staging-ledger-reversal-walkthrough.md")
        # Explicit relative path with directory stays as-is when output_home is omitted
        doc["demos"][1]["output"]["location"] = "reports/q1/ledger.md"
        self.assertEqual(resolve_output_link(doc, doc["demos"][1]), "reports/q1/ledger.md")
        # Code relative path stays as-is
        doc["demos"][0]["output"]["location"] = "src/refunds/rules.py"
        self.assertEqual(resolve_output_link(doc, doc["demos"][0]), "src/refunds/rules.py")

    def test_unsafe_output_home_rejected(self):
        doc = _doc(WEBHOOK)
        doc["output_home"] = "javascript:alert(1)"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("output_home" in e for e in res["errors"]), res["errors"])

    def test_plain_outcome_test_cases_forbid_kind_field(self):
        doc = _doc(WEBHOOK)
        doc["demos"][0]["test_cases"] = [{"given": "a valid event arrives", "expect": "a 200 delivery attempt is recorded", "kind": "unit"}]
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("do not include a 'kind' field" in e for e in res["errors"]), res["errors"])

    @unittest.skipIf(jsonschema is None, "jsonschema not installed")
    def test_v4_schema_validates_examples_and_rejects_missing_output_or_test_case_kind(self):
        schema = json.loads(SCHEMA_V4.read_text(encoding="utf-8"))
        v = jsonschema.Draft202012Validator(schema)
        for path in (WEBHOOK, REFUNDS, HANDOFF):
            v.validate(load_map_file(path))
        no_out = _doc(WEBHOOK)
        del no_out["demos"][0]["output"]
        self.assertFalse(v.is_valid(no_out))
        with_kind = _doc(WEBHOOK)
        with_kind["demos"][0]["test_cases"][0]["kind"] = "e2e"
        self.assertFalse(v.is_valid(with_kind))


class OutputsRenderingAndCliTest(unittest.TestCase):
    def test_completed_green_check_links_to_output_in_svg_and_html(self):
        doc = _doc(REFUNDS)
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        svg = render_svg(res["view"])
        html = render_html(res["view"])
        for markup in (svg, html):
            self.assertIn(
                'class="demo-done-check-link" href="https://example.com/shop/refunds/pull/101"',
                markup,
            )
            self.assertIn(
                'class="demo-done-check-link" href="docs/refunds/staging-ledger-reversal-walkthrough.md"',
                markup,
            )
        # Determinism check
        self.assertEqual(render_svg(res["view"]), svg)
        self.assertEqual(render_html(res["view"]), html)
        # Detail tray includes output and test cases markup
        self.assertIn("output-block", html)
        self.assertIn("test-cases-block", html)
        self.assertIn("done-pill-link", html)

    def test_completed_demo_with_placeholder_location_is_not_a_link(self):
        doc = _doc(REFUNDS)
        doc["demos"][0]["output"]["location"] = "TBD"
        svg = render_svg(check_map(doc)["view"])
        self.assertNotIn("https://example.com/shop/refunds/pull/101", svg)
        # d1 check is unlinked role="img", d2 check is still linked
        self.assertIn('role="img" aria-label="Demo 1 completed', svg)
        self.assertIn('href="docs/refunds/staging-ledger-reversal-walkthrough.md"', svg)

    def test_v3_to_v4_convert_and_complete_output_location_cli(self):
        v3 = _doc(LEGACY)
        v4 = v3_to_v4(v3)
        self.assertEqual(v4["template"], "epic-map-v4")
        res = check_map(v4)
        self.assertTrue(res["ok"], res["errors"])

        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "v3.json"
            dst = Path(td) / "v4.json"
            src.write_text(json.dumps(v3), encoding="utf-8")
            p = subprocess.run(
                [sys.executable, str(ROOT / "cli" / "map.py"), "convert", str(src), "--to", "v4", "--out", str(dst)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(dst.read_text())["template"], "epic-map-v4")

            mpath = Path(td) / "refunds.json"
            mpath.write_text(REFUNDS.read_text(encoding="utf-8"), encoding="utf-8")
            p2 = subprocess.run(
                [
                    sys.executable, str(ROOT / "cli" / "map.py"), "complete", str(mpath),
                    "--demo", "d3", "--output-location", "prorated-tax-cases.csv",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            updated = json.loads(mpath.read_text())
            d3 = next(d for d in updated["demos"] if d["id"] == "d3")
            self.assertTrue(d3["completed"])
            self.assertEqual(d3["output"]["location"], "prorated-tax-cases.csv")
            self.assertEqual(resolve_output_link(updated, d3), "docs/refunds/prorated-tax-cases.csv")


if __name__ == "__main__":
    unittest.main()
