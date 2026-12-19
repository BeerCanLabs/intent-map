"""Unit tests for theme validation, deterministic SVG/HTML rendering, and CLI."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.convert import load_map_file
from render.html import render_html
from render.svg import render_svg
from render.theme import BUILTIN_THEMES, check_theme, contrast_ratio, load_theme, resolve_theme


class TestThemeAndContrast(unittest.TestCase):
    def test_builtin_themes_pass_wcag(self):
        for name in BUILTIN_THEMES:
            res = resolve_theme(name)
            self.assertTrue(res["ok"], f"{name}: {res['errors']}")
            th = res["theme"]
            for kind in ("INTERACTIVE", "DETERMINISTIC"):
                b = th["colors"]["badges"][kind]
                self.assertGreaterEqual(contrast_ratio(b["ink"], b["fill"]), 4.5)
                self.assertGreaterEqual(contrast_ratio(b["selectedInk"], b["selectedFill"]), 4.5)

    def test_low_contrast_theme_rejected(self):
        bad = copy.deepcopy(load_theme("default"))
        bad["colors"]["badges"]["INTERACTIVE"]["ink"] = "#FEF08A"
        bad["colors"]["badges"]["INTERACTIVE"]["fill"] = "#FEF9C3"
        res = check_theme(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("contrast" in e for e in res["errors"]))


class TestDeterministicRender(unittest.TestCase):
    def test_svg_byte_identical(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        s1 = render_svg(doc, theme="default")
        s2 = render_svg(doc, theme="default")
        self.assertEqual(s1, s2)
        self.assertIn("Phase 1", s1)
        self.assertIn("INTERACTIVE", s1)
        self.assertIn("DETERMINISTIC", s1)

    def test_html_byte_identical_and_self_contained(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        h1 = render_html(doc, theme="default")
        h2 = render_html(doc, theme="default")
        self.assertEqual(h1, h2)
        self.assertNotIn("https://cdn", h1)
        self.assertIn("id=\"map-data\"", h1)
        self.assertIn("Shared Contract", h1)
        self.assertIn(".map-card.is-selected .card-pill .pill-bg", h1)

    def test_no_pills_and_no_title_flags(self):
        doc = load_map_file(ROOT / "examples" / "webhook-delivery.json")
        svg = render_svg(doc, theme="default", show_pills=False, show_title=False)
        self.assertNotIn('class="pill ', svg)
        self.assertNotIn('class="map-title"', svg)
        self.assertNotIn('class="map-subtitle"', svg)

    def test_initiative_map_html_banner(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        html = render_html(doc, theme="default")
        self.assertIn("Informational only. No approval gate.", html)
        self.assertIn("Layer 1", html)
        self.assertIn("Layer 3", html)


class TestCLI(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(ROOT / "cli" / "map.py"), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_validate_and_check_theme(self):
        r1 = self._run_cli("validate", str(ROOT / "examples" / "webhook-delivery.json"))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = self._run_cli("validate", str(ROOT / "examples" / "platform-modernization.json"))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        r3 = self._run_cli("check-theme", "default")
        self.assertEqual(r3.returncode, 0, r3.stderr)

    def test_cli_classify(self):
        r = self._run_cli("classify", "--file", str(ROOT / "examples" / "webhook-delivery.json"), "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = json.loads(r.stdout)
        by_id = {x["id"]: x["execution"] for x in rows}
        self.assertEqual(by_id["d4"], "DETERMINISTIC")
        self.assertEqual(by_id["d1"], "DETERMINISTIC")

    def test_cli_derive_and_convert_and_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_der = Path(tmp) / "derived.json"
            r_der = self._run_cli("derive", str(ROOT / "examples" / "webhook-delivery.json"), "--out", str(out_der))
            self.assertEqual(r_der.returncode, 0, r_der.stderr)
            self.assertTrue(out_der.exists())

            out_conv = Path(tmp) / "conv.json"
            r_conv = self._run_cli("convert", str(ROOT / "examples" / "webhook-delivery.json"), "--out", str(out_conv))
            self.assertEqual(r_conv.returncode, 0, r_conv.stderr)
            self.assertEqual(json.loads(out_conv.read_text())["template"], "epic-map-v3")

            out_html = Path(tmp) / "map.html"
            r_ren = self._run_cli(
                "render", str(ROOT / "examples" / "webhook-delivery.json"),
                "--format", "html", "--theme", "default", "--out", str(out_html),
            )
            self.assertEqual(r_ren.returncode, 0, r_ren.stderr)
            self.assertIn("<!DOCTYPE html>", out_html.read_text(encoding="utf-8"))

            out_svg = Path(tmp) / "map.svg"
            r_svg = self._run_cli(
                "render", str(ROOT / "examples" / "webhook-delivery.json"),
                "--format", "svg", "--theme", "paper", "--out", str(out_svg),
            )
            self.assertEqual(r_svg.returncode, 0, r_svg.stderr)
            self.assertIn("<svg ", out_svg.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
