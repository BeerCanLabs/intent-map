"""Tests for Intent Map v0.10.1: opening and closing the detail tray keeps the map in place."""
from __future__ import annotations

import unittest
from pathlib import Path

from core.convert import load_map_file
from core.validate import check_map
from render.html import render_html
from render.live import make_live

ROOT = Path(__file__).resolve().parent.parent
MAPS = ("examples/webhook-delivery.json", "examples/platform-modernization.json")


def _rules(page: str) -> list[tuple[str, str]]:
    style = page.split("<style>", 1)[1].split("</style>", 1)[0]
    rules = []
    while "}" in style:
        body, _, style = style.partition("}")
        if "{" in body:
            selector, _, declarations = body.rpartition("{")
            rules.append((selector.strip(), declarations.strip()))
    return rules


class TrayStabilityTests(unittest.TestCase):
    def test_tray_overlays_without_changing_page_layout(self):
        for name in MAPS:
            res = check_map(load_map_file(ROOT / name))
            self.assertTrue(res["ok"], res["errors"])
            normal = render_html(res["view"])
            for label, page in (("normal", normal), ("live", make_live(normal))):
                with self.subTest(map=name, render=label):
                    rules = _rules(page)
                    shifting = [sel for sel, _ in rules if "tray-open" in sel]
                    self.assertEqual(shifting, [])
                    shell = [body for sel, body in rules if sel == ".page-shell"]
                    self.assertEqual(len(shell), 1)
                    self.assertIn("max-width: 1440px;", shell[0])
                    self.assertIn("margin: 0 auto;", shell[0])
                    panel = [body for sel, body in rules if sel == ".detail-panel"]
                    self.assertEqual(len(panel), 1)
                    self.assertIn("position: fixed;", panel[0])
                    select = page.split("function selectCard(cardEl)", 1)[1].split("document.getElementById(", 1)[0]
                    clear = page.split("function clearSelection(returnFocus)", 1)[1]
                    clear = clear.split("function renderEpicDetail", 1)[0]
                    for js in (select, clear):
                        self.assertNotIn("scrollTo", js)
                        self.assertNotIn("scrollIntoView", js)
                        self.assertNotIn(".style.", js)


if __name__ == "__main__":
    unittest.main()
