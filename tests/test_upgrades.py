"""Tests for the revision/visual/ADA upgrades: lane colors, wrapped subtitle, accessibility markup."""
from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.convert import load_map_file
from render.html import render_html
from render.svg import render_svg
from render.theme import BUILTIN_THEMES, check_theme, load_theme, resolve_theme


def _live():
    return load_map_file(ROOT / "examples" / "webhook-delivery.json")


class TestLaneColors(unittest.TestCase):
    def test_merge_color_never_in_slice_or_track_palettes(self):
        for name in BUILTIN_THEMES:
            lanes = resolve_theme(name)["theme"]["colors"]["lanes"]
            merge = lanes["merge"].lower()
            self.assertNotIn(merge, [c.lower() for c in lanes["slice"]], f"{name}: merge color reused by a slice")
            self.assertNotIn(merge, [c.lower() for c in lanes["track"]], f"{name}: merge color reused by a track")

    def test_default_palette_matches_spec(self):
        lanes = load_theme("default")["colors"]["lanes"]
        self.assertEqual(lanes["merge"].upper(), "#00BCA6")
        self.assertEqual([c.upper() for c in lanes["slice"][:4]], ["#1084FE", "#FF9800", "#8B5CF6", "#E11D48"])

    def test_theme_check_rejects_merge_collision(self):
        bad = copy.deepcopy(load_theme("default"))
        bad["colors"]["lanes"]["slice"].append(bad["colors"]["lanes"]["merge"])
        res = check_theme(bad)
        self.assertFalse(res["ok"])
        self.assertTrue(any("merge color" in e for e in res["errors"]))

    def test_webhook_map_slice3_purple_merge_teal(self):
        svg = render_svg(_live(), theme="default")
        bands = dict(re.findall(r'data-lane-id="([^"]+)">\s*<rect[^>]*fill="([^"]+)"', svg))
        self.assertEqual(bands.get("slice-3", "").upper(), "#8B5CF6")
        self.assertEqual(bands.get("merge-1", "").upper(), "#00BCA6")


class TestSubtitleWrap(unittest.TestCase):
    def _subs(self, svg):
        return re.findall(r'<text class="map-subtitle"[^>]*>([^<]*)</text>', svg)

    def test_long_outcome_renders_in_full_without_ellipsis(self):
        doc = _live()
        svg = render_svg(doc, theme="default")
        subs = self._subs(svg)
        outcome = doc["epic"]["outcome"] if doc.get("kind", "epic-map") == "epic-map" else doc["initiative"]["summary"]
        self.assertNotIn("…", "".join(subs))
        self.assertEqual(" ".join(s.strip() for s in subs).split(), outcome.split())

    def test_very_long_outcome_wraps_and_expands_header(self):
        doc = copy.deepcopy(_live())
        short = render_svg(doc, theme="default")
        long_outcome = " ".join(["A developer registers a webhook endpoint and sees every delivery attempt in the log"] * 6) + "."
        if doc.get("kind", "epic-map") == "epic-map":
            doc["epic"]["outcome"] = long_outcome
        else:
            doc["initiative"]["summary"] = long_outcome
        svg = render_svg(doc, theme="default")
        subs = self._subs(svg)
        self.assertGreaterEqual(len(subs), 3)
        self.assertNotIn("…", "".join(subs))
        self.assertEqual(" ".join(subs).split(), long_outcome.split())
        h_short = int(re.search(r'<svg[^>]*height="(\d+)"', short).group(1))
        h_long = int(re.search(r'<svg[^>]*height="(\d+)"', svg).group(1))
        self.assertGreater(h_long, h_short)

    def test_initiative_summary_not_truncated(self):
        doc = load_map_file(ROOT / "examples" / "platform-modernization.json")
        subs = self._subs(render_svg(doc, theme="default"))
        self.assertEqual(" ".join(subs).split(), doc["initiative"]["summary"].split())


class TestAccessibilityMarkup(unittest.TestCase):
    def setUp(self):
        self.epic_html = render_html(_live(), theme="default")
        self.init_html = render_html(load_map_file(ROOT / "examples" / "platform-modernization.json"), theme="default")
        self.svg = render_svg(_live(), theme="default")

    def test_heading_hierarchy(self):
        for html in (self.epic_html, self.init_html):
            self.assertEqual(html.count("<h1"), 1)
            static = re.sub(r"<script[\s\S]*?</script>", "", html)
            levels = [int(x) for x in re.findall(r"<h([1-6])[ >]", static)]
            js_levels = [int(x) for x in re.findall(r"<h([1-6])[ >]", html)]
            self.assertGreaterEqual(min(js_levels[1:]), 2)
            # static headings never skip a level
            for a, b in zip(levels, levels[1:]):
                self.assertLessEqual(b - a, 1, levels)
        self.assertIn("<h3>", self.epic_html)

    def test_landmarks_and_order(self):
        html = self.epic_html
        order = [html.index(s) for s in ("<main", "<h1", 'aria-label="Demo type legend"', "<svg ", 'id="detail-panel"', "shared-contract-title")]
        self.assertEqual(order, sorted(order))
        self.assertIn('role="note"', self.init_html)

    def test_svg_title_desc_and_roles(self):
        self.assertIn('role="img"', self.svg)
        self.assertIn('<title id="map-svg-title">', self.svg)
        self.assertIn('<desc id="map-svg-desc">', self.svg)
        self.assertIn('role="group"', self.epic_html)

    def test_card_buttons(self):
        html = self.epic_html
        cards = re.findall(r'<g class="map-card"[^>]*>', html)
        self.assertTrue(cards)
        for c in cards:
            for attr in ('role="button"', 'tabindex="0"', 'aria-expanded="false"', 'aria-controls="detail-panel"', 'aria-label="'):
                self.assertIn(attr, c)
        self.assertRegex(html, r'aria-label="Demo 1, Phase 1, [^"]+\. (Interactive|Deterministic) demo\. Press Enter to view details\."')
        ids = re.findall(r'data-card-id="([^"]+)"', html)
        self.assertEqual(ids, sorted(ids, key=lambda i: int(i[1:]) if i[1:].isdigit() else 0))

    def test_detail_panel_and_close(self):
        html = self.epic_html
        self.assertRegex(html, r'<section id="detail-panel"[^>]*role="region"[^>]*aria-live="polite"[^>]*aria-labelledby="detail-title"')
        self.assertIn('id="detail-title"', html)
        self.assertIn('aria-label="Close demo details"', html)
        self.assertIn('clearSelection(true)', html)
        self.assertIn('setAttribute("aria-expanded"', html)

    def test_table_caption_and_scopes(self):
        self.assertIn("<caption", self.epic_html)
        self.assertNotIn("<th>", self.epic_html)
        self.assertIn('<th scope="col">', self.epic_html)

    def test_focus_visible_and_reduced_motion(self):
        html = self.epic_html
        self.assertIn(":focus-visible", html)
        self.assertIn(".map-card:focus-visible .card-focus", html)
        self.assertIn('class="card-focus"', html)
        self.assertIn("prefers-reduced-motion: reduce", html)
        self.assertIn(":focus-visible", self.svg + html)


if __name__ == "__main__":
    unittest.main()
