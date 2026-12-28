"""Tests for demo completion tracking (demos[].completed) on approved Epic Maps."""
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

from core.convert import load_map_file
from core.derive import derive_epic_schedule
from core.validate import check_map
from render.html import render_html
from render.layout import compute_epic_layout
from render.svg import _decision_tag_layout, _done_check_box, completion_palette, render_svg
from render.theme import BUILTIN_THEMES, contrast_ratio, resolve_theme

CLI = ROOT / "cli" / "map.py"


def _example() -> dict:
    return load_map_file(ROOT / "examples" / "webhook-delivery.json")


def _approved(doc: dict) -> dict:
    doc = copy.deepcopy(doc)
    doc["approval"]["state"] = "approved"
    for u in doc.get("upfront_decisions") or []:
        if u.get("status") != "answered":
            u["status"] = "answered"
            u.setdefault("answer", "Agreed")
    return doc


def _view(doc: dict) -> dict:
    res = check_map(doc)
    assert res["ok"], res["errors"]
    return res["view"]


def _checks(svg: str) -> list[str]:
    return re.findall(r'<g class="demo-done-check".*?</g>', svg)


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), *args], capture_output=True, text=True)


class TestCompletionValidation(unittest.TestCase):
    def test_completed_true_on_approved_map_is_valid(self):
        doc = _approved(_example())
        doc["demos"][0]["completed"] = True
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("completed" in w for w in res["warnings"]))

    def test_completed_on_proposed_map_warns_but_passes(self):
        doc = _example()
        doc["approval"]["state"] = "proposed"
        doc["demos"][0]["completed"] = True
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any("marked completed" in w and "approved" in w for w in res["warnings"]))

    def test_completed_must_be_boolean(self):
        doc = _approved(_example())
        doc["demos"][0]["completed"] = "yes"
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("completed must be true or false" in e for e in res["errors"]))

    def test_completed_false_is_valid_anywhere(self):
        doc = _example()
        doc["demos"][0]["completed"] = False
        res = check_map(doc)
        self.assertTrue(res["ok"], res["errors"])
        self.assertFalse(any("marked completed" in w for w in res["warnings"]))

    def test_status_fields_still_accepted(self):
        doc = _approved(_example())
        doc["demos"][0].update({"status": "Shipped", "status_tone": "success", "completed": True})
        self.assertTrue(check_map(doc)["ok"])
        self.assertIn("Shipped", render_html(_view(doc)))

    def test_schema_allows_completed(self):
        schema = json.loads((ROOT / "schemas" / "epic-map-v3.schema.json").read_text())
        props = schema["properties"]["demos"]["items"]["properties"]
        self.assertEqual(props["completed"]["type"], "boolean")
        try:
            import jsonschema
        except ImportError:
            return
        doc = _approved(_example())
        doc["demos"][0]["completed"] = True
        jsonschema.Draft202012Validator(schema).validate(doc)

    def test_derive_preserves_completed(self):
        doc = _approved(_example())
        doc["demos"][0]["completed"] = True
        out = derive_epic_schedule(doc)
        self.assertIs(next(d for d in out["demos"] if d["id"] == doc["demos"][0]["id"])["completed"], True)


class TestCompletionRendering(unittest.TestCase):
    def test_checks_drawn_in_svg_and_html_for_completed_demos(self):
        doc = _approved(_example())
        ids = [d["id"] for d in doc["demos"]]
        doc["demos"][0]["completed"] = True
        doc["demos"][2]["completed"] = True
        view = _view(doc)
        for theme in BUILTIN_THEMES:
            svg = render_svg(view, theme=theme)
            checks = _checks(svg)
            self.assertEqual(len(checks), 2, theme)
            html = render_html(view, theme=theme)
            self.assertEqual(len(_checks(html)), 2, theme)
            self.assertIn("2/6 demos done", svg)
            self.assertIn("2/6 demos done", html)
        svg = render_svg(view)
        n0 = doc["demos"][0]["demo"]
        n2 = doc["demos"][2]["demo"]
        self.assertIn(f'aria-label="Demo {n0} completed"', svg)
        self.assertIn(f'aria-label="Demo {n2} completed"', svg)
        self.assertIn("Completed.", svg)
        self.assertEqual(len(ids), 6)

    def test_no_checks_when_not_approved(self):
        base = _example()
        base["approval"]["state"] = "proposed"
        plain_svg = render_svg(_view(base))
        plain_html = render_html(_view(base))
        marked = copy.deepcopy(base)
        marked["demos"][0]["completed"] = True
        self.assertEqual(render_svg(_view(marked)), plain_svg)
        self.assertNotIn("demo-done-check", render_html(_view(marked)))
        self.assertNotIn("demos done", plain_html)

    def test_approved_without_completed_renders_without_markers(self):
        doc = _approved(_example())
        svg = render_svg(_view(doc))
        self.assertNotIn("demo-done-check", svg)
        self.assertNotIn("completion-summary", svg)
        self.assertNotIn("done-pill", render_html(_view(doc)))

    def test_no_other_status_markers(self):
        doc = _approved(_example())
        doc["demos"][0]["completed"] = True
        svg = render_svg(_view(doc))
        for word in ("in-flight", "in flight", "In progress", "NEXT"):
            self.assertNotIn(word, svg)

    def test_completion_does_not_change_layout_or_classification(self):
        doc = _approved(_example())
        before = _view(doc)
        after_doc = copy.deepcopy(doc)
        for d in after_doc["demos"][:3]:
            d["completed"] = True
        after = _view(after_doc)
        theme = resolve_theme("default")["theme"]
        lb = compute_epic_layout(before, theme)
        la = compute_epic_layout(after, theme)
        geo = lambda L: [(c["demo"]["id"], c["x"], c["y"], c["w"], c["h"]) for c in L["cards"]]
        self.assertEqual(geo(lb), geo(la))
        self.assertEqual([e["d"] for e in lb["edges"]], [e["d"] for e in la["edges"]])
        self.assertEqual((lb["width"], lb["height"]), (la["width"], la["height"]))
        strip = lambda v: [(d["id"], d.get("execution")) for d in v["demos"]]
        self.assertEqual(strip(before), strip(after))

    def test_check_sits_inside_card_bottom_right_clear_of_header(self):
        doc = _approved(_example())
        for d in doc["demos"]:
            d["completed"] = True
        view = _view(doc)
        layout = compute_epic_layout(view, resolve_theme("default")["theme"])
        for card in layout["cards"]:
            x, y, dia = _done_check_box(card)
            self.assertGreaterEqual(x, card["x"])
            self.assertLessEqual(x + dia, card["x"] + card["w"])
            self.assertGreaterEqual(y, card["y"])
            self.assertLessEqual(y + dia, card["y"] + card["h"])
            # below the header row (pill ends at card top + 28) and below a one-line title
            self.assertGreater(y, card["y"] + 28)
            self.assertGreater(x, card["x"] + card["w"] / 2)
            for t in _decision_tag_layout(card):
                overlap = not (x + dia <= t["x"] or t["x"] + t["w"] <= x or y + dia <= t["y"] or t["y"] + 16 <= y)
                self.assertFalse(overlap)

    def test_theme_completion_colors_contrast(self):
        for theme in BUILTIN_THEMES:
            colors = resolve_theme(theme)["theme"]["colors"]
            self.assertIn("completion", colors, theme)
            pal = completion_palette(colors)
            self.assertEqual(pal["fill"], colors["completion"]["fill"])
            self.assertGreaterEqual(contrast_ratio(pal["ink"], pal["fill"]), 4.5, theme)
            self.assertGreaterEqual(contrast_ratio(pal["fill"], colors["boxFill"]), 3.0, theme)

    def test_custom_theme_without_completion_tokens_falls_back(self):
        pal = completion_palette({"background": "#ffffff"})
        self.assertTrue(pal["fill"].startswith("#"))
        dark = completion_palette({"background": "#0d1117"})
        self.assertNotEqual(pal["fill"], dark["fill"])

    def test_tray_shows_completed_badge(self):
        doc = _approved(_example())
        doc["demos"][0]["completed"] = True
        html = render_html(_view(doc))
        self.assertIn("doneHtml", html)
        self.assertIn("var completionActive = true;", html)
        self.assertIn('<span>Completed</span>', html)


class TestCompleteCli(unittest.TestCase):
    def _write(self, doc: dict, tmp: str) -> Path:
        p = Path(tmp) / "map.json"
        p.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        return p

    def test_complete_marks_by_id_and_number_without_changing_version_or_approval(self):
        doc = _approved(_example())
        doc["version"] = 4
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(doc, tmp)
            r = _run("complete", str(p), "--demo", doc["demos"][0]["id"], "--demo", str(doc["demos"][1]["demo"]))
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(p.read_text())
            self.assertIs(out["demos"][0]["completed"], True)
            self.assertIs(out["demos"][1]["completed"], True)
            self.assertEqual(out["version"], 4)
            self.assertEqual(out["approval"]["state"], "approved")
            self.assertIn("2/6 demos done", r.stdout)
            r = _run("complete", str(p), "--demo", doc["demos"][0]["id"], "--clear")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = json.loads(p.read_text())
            self.assertNotIn("completed", out["demos"][0])
            self.assertEqual(out["version"], 4)
            self.assertEqual(out["approval"]["state"], "approved")
            self.assertTrue(check_map(out)["ok"])

    def test_complete_refuses_proposed_map(self):
        doc = _example()
        doc["approval"]["state"] = "proposed"
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(doc, tmp)
            before = p.read_text()
            r = _run("complete", str(p), "--demo", "1")
            self.assertEqual(r.returncode, 1)
            self.assertIn("approved", r.stderr)
            self.assertEqual(p.read_text(), before)

    def test_clear_allowed_on_proposed_map(self):
        doc = _example()
        doc["approval"]["state"] = "proposed"
        doc["demos"][0]["completed"] = True
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(doc, tmp)
            r = _run("complete", str(p), "--demo", "1", "--undo")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("completed", json.loads(p.read_text())["demos"][0])

    def test_unknown_demo_fails(self):
        doc = _approved(_example())
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(doc, tmp)
            r = _run("complete", str(p), "--demo", "nope")
            self.assertEqual(r.returncode, 1)
            self.assertIn("no demo matches", r.stderr)

    def test_out_writes_elsewhere(self):
        doc = _approved(_example())
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write(doc, tmp)
            dest = Path(tmp) / "other.json"
            r = _run("complete", str(p), "--demo", "1", "--out", str(dest))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("completed", json.loads(p.read_text())["demos"][0])
            self.assertIs(json.loads(dest.read_text())["demos"][0]["completed"], True)


if __name__ == "__main__":
    unittest.main()
