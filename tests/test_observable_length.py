"""Tests for Intent Map v0.10.0: short "What you should expect" text (demos[].observable)."""
from __future__ import annotations

import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cli.map import main as cli_main
from core.validate import OBSERVABLE_ERROR_CHARS, OBSERVABLE_WARN_CHARS, check_map
from render.html import render_html
from render.svg import render_svg

ROOT = Path(__file__).resolve().parent.parent
MARKED = ROOT / "examples" / "complete-handoff.json"
UNMARKED = ROOT / "examples" / "webhook-delivery.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _with_observable(path: Path, n: int, pad: str = "") -> dict:
    doc = _load(path)
    base = "The person sees the confirmation screen with the order number and the delivery date "
    text = (base * 40)[:n]
    doc["demos"][0]["observable"] = pad + text + pad
    return doc


def _length_warnings(res: dict) -> list[str]:
    return [w for w in res.get("warnings") or [] if "observable is" in w and "characters" in w]


def _length_errors(res: dict) -> list[str]:
    return [e for e in res["errors"] if "observable is" in e and "characters" in e]


class ObservableLengthTests(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(OBSERVABLE_WARN_CHARS, 250)
        self.assertEqual(OBSERVABLE_ERROR_CHARS, 1000)

    def test_examples_stay_under_threshold(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
            res = check_map(_load(path))
            self.assertTrue(res["ok"], path.name)
            self.assertEqual(_length_warnings(res), [], path.name)

    def test_250_is_fine_251_warns(self):
        for path in (MARKED, UNMARKED):
            res = check_map(_with_observable(path, 250))
            self.assertTrue(res["ok"])
            self.assertEqual(_length_warnings(res), [])
            res = check_map(_with_observable(path, 251))
            self.assertTrue(res["ok"])
            warns = _length_warnings(res)
            self.assertEqual(len(warns), 1)
            self.assertIn("demo d1", warns[0])
            self.assertIn("251 characters", warns[0])
            self.assertIn("one plain sentence", warns[0])
            self.assertIn("acceptance_criteria", warns[0])

    def test_surrounding_whitespace_does_not_count(self):
        res = check_map(_with_observable(MARKED, 250, pad="   "))
        self.assertEqual(_length_warnings(res), [])

    def test_marked_map_refused_past_1000(self):
        res = check_map(_with_observable(MARKED, 1000))
        self.assertTrue(res["ok"])
        self.assertEqual(len(_length_warnings(res)), 1)
        res = check_map(_with_observable(MARKED, 1001))
        self.assertFalse(res["ok"])
        errs = _length_errors(res)
        self.assertEqual(len(errs), 1)
        self.assertIn("1001 characters", errs[0])
        self.assertIn('handoff: "v1"', errs[0])

    def test_existing_map_only_warns_past_1000(self):
        doc = _with_observable(UNMARKED, 1500)
        self.assertNotEqual(doc.get("handoff"), "v1")
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        warns = _length_warnings(res)
        self.assertEqual(len(warns), 1)
        self.assertIn("warning only", warns[0])

    def test_short_observable_still_an_error(self):
        doc = _load(MARKED)
        doc["demos"][0]["observable"] = "short"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("observable walkthrough" in e for e in res["errors"]))

    def test_cli_reports_warning_and_error(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            warn_path = Path(td) / "warn.json"
            warn_path.write_text(json.dumps(_with_observable(MARKED, 400)), encoding="utf-8")
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = cli_main(["validate", str(warn_path)])
            self.assertEqual(code, 0)
            self.assertIn("WARNING: demo d1 observable is 400 characters", err.getvalue())

            bad_path = Path(td) / "bad.json"
            bad_path.write_text(json.dumps(_with_observable(MARKED, 1200)), encoding="utf-8")
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                code = cli_main(["validate", str(bad_path)])
            self.assertEqual(code, 1)
            self.assertIn("observable is 1200 characters", err.getvalue())

    def test_length_does_not_change_rendering(self):
        hashes = json.loads((ROOT / "tests" / "fixtures" / "v070-render-hashes.json").read_text())
        for key, want in hashes.items():
            f, theme, fmt = key.split("|")
            view = check_map(_load(ROOT / f))["view"]
            out = render_html(view, theme=theme) if fmt == "html" else render_svg(view, theme=theme)
            self.assertEqual(hashlib.sha256(out.encode("utf-8")).hexdigest(), want, key)

    def test_schema_describes_rule(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        desc = schema["properties"]["demos"]["items"]["properties"]["observable"].get("description", "")
        self.assertIn("one plain sentence", desc)
        self.assertIn("250", desc)
        self.assertIn("1000", desc)


if __name__ == "__main__":
    unittest.main()
