"""Tests for Intent Map v0.11.1: decision chips stay inside cards and clear of status badges."""
from __future__ import annotations

import copy
import itertools
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from core.validate import check_map
from render.html import render_html
from render.layout import CARD_MIN_W, DONE_CHECK_D, DONE_CHECK_INSET, DTAG_H, approx_text_w, compute_epic_layout, dtag_width
from render.live import make_live
from render.svg import _decision_tag_layout, _done_check_box, render_svg
from render.theme import resolve_theme

ROOT = Path(__file__).resolve().parent.parent
THEME = resolve_theme("default")["theme"]
STATES = ("done", "in_progress", "waiting", "none")


def load(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def tagged(count: int = 7, state: str = "done", opened: bool = False) -> dict:
    d = load("order-refunds-progress.json")
    template = copy.deepcopy(d["upfront_decisions"][0])
    numbers = [2, 6, 7, 9, 11, 12, 13] if count == 7 else list(range(1, count + 1))
    d["upfront_decisions"] = []
    for n in numbers:
        u = copy.deepcopy(template)
        u.update(id=f"library-{n}", code=f"D{n}", question=f"Library pickup rule {n}?",
                 status="answered", answer="Notify members.", applies_to=["d1", "d3", "d4"])
        d["upfront_decisions"].append(u)
    for dm in d["demos"]:
        for key in ("completed", "sign_off", "progress"):
            dm.pop(key, None)
        if dm["id"] not in ("d1", "d3", "d4"):
            continue
        if state == "done":
            dm["completed"] = True
        elif state == "in_progress":
            dm["progress"] = {"state": "in_progress", "since": "2026-12-26"}
        elif state == "waiting":
            dm["progress"] = {"state": "waiting", "waiting_on": "Library services", "reason": "Confirm pickup hours."}
    if state == "none":
        d["demos"][-1]["completed"] = True
    if opened:
        d["approval"] = {"required": True, "state": "proposed"}
        last = d["upfront_decisions"][-1]
        last["status"] = "open"
        last.pop("answer", None)
    return d


def card_group(markup: str) -> str:
    start = markup.index('<g class="cards">')
    pos = start
    while True:
        pos = markup.index("</g>", pos + 1) + len("</g>")
        chunk = markup[start:pos]
        if markup[pos:pos + 1] != "\n":
            continue
        try:
            ET.fromstring(chunk)
            return chunk
        except ET.ParseError:
            continue


def rect(el: ET.Element) -> tuple[float, float, float, float]:
    a = el.attrib
    x, y = float(a["x"]), float(a["y"])
    return x, y, x + float(a["width"]), y + float(a["height"])


def overlaps(a, b) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.05 and min(a[3], b[3]) - max(a[1], b[1]) > 0.05


def classes(el: ET.Element) -> list[str]:
    return el.attrib.get("class", "").split()


def card_tags(root: ET.Element):
    group = root
    current = None
    result = []
    for child in group:
        if "map-card" in classes(child):
            current = (child, [], [])
            result.append(current)
        elif current is not None:
            current[1].extend(e for e in child.iter() if "decision-tag" in classes(e))
            current[2].extend(e for e in child.iter() if "demo-done-check-bg" in classes(e) or "demo-progress-bg" in classes(e))
    return result
class DecisionChipOverflowTests(unittest.TestCase):
    def check_markup(self, markup: str, expected: int | None, state: str | None = None):
        group = ET.fromstring(card_group(markup))
        for card, tags, ext_statuses in card_tags(group):
            bg = next(e for e in card if "card-bg" in classes(e))
            cb = rect(bg)
            boxes = []
            statuses = []
            others = []
            for e in ext_statuses:
                x, y, r = (float(e.attrib[k]) for k in ("cx", "cy", "r"))
                statuses.append((x - r, y - r, x + r, y + r))
            for e in card.iter():
                cls = classes(e)
                if "demo-done-check-bg" in cls or "demo-progress-bg" in cls:
                    x, y, r = (float(e.attrib[k]) for k in ("cx", "cy", "r"))
                    statuses.append((x - r, y - r, x + r, y + r))
                elif "pill-bg" in cls:
                    others.append(rect(e))
                elif "card-coord" in cls or "card-title" in cls:
                    x, y = float(e.attrib["x"]), float(e.attrib["y"])
                    w = approx_text_w(e.text or "", 12.5, bold=True)
                    others.append((x, y - 10, x + w, y + 2))
            for t in tags:
                box = rect(next(e for e in t if "decision-tag-bg" in classes(e)))
                self.assertGreaterEqual(box[0], cb[0])
                self.assertGreaterEqual(box[1], cb[1])
                self.assertLessEqual(box[2], cb[2])
                self.assertLessEqual(box[3], cb[3])
                for other in statuses + others + boxes:
                    self.assertFalse(overlaps(box, other), (card.attrib["data-card-id"], box, other))
                boxes.append(box)
            if expected is not None and card.attrib["data-card-id"] in ("d1", "d3", "d4"):
                more = [t for t in tags if "decision-tag-more" in classes(t)]
                if more:
                    self.assertEqual(len(more), 1)
                    hidden = int("".join(more[0].itertext()).split("+")[-1])
                    self.assertEqual(len(tags) - 1 + hidden, expected)
                    reserved = (
                        cb[2] - DONE_CHECK_INSET - DONE_CHECK_D,
                        cb[3] - DONE_CHECK_INSET - DONE_CHECK_D,
                        cb[2] - DONE_CHECK_INSET,
                        cb[3] - DONE_CHECK_INSET,
                    )
                    for box in boxes:
                        self.assertLessEqual(box[2], reserved[0] - 4 + 0.11)
                else:
                    self.assertEqual(len(tags), expected)
                if state is not None:
                    self.assertEqual(len(statuses), 0 if state == "none" else 1)

    def render_all(self, d: dict, pills: bool):
        h = render_html(d, show_pills=pills)
        return (("svg", render_svg(d, show_pills=pills)), ("html", h), ("live", make_live(h)))

    def test_seven_to_thirteen_decisions_every_status_and_mode(self):
        for count, state in itertools.product(range(7, 14), STATES):
            d = tagged(count, state)
            self.assertTrue(check_map(d)["ok"], check_map(d)["errors"])
            for pills in (True, False):
                for mode, markup in self.render_all(d, pills):
                    with self.subTest(count=count, state=state, pills=pills, mode=mode):
                        self.check_markup(markup, count, state)
                        self.assertIn("decision-tag-more", markup)

    def test_narrowest_cards_and_wide_open_codes(self):
        self.assertEqual(CARD_MIN_W, 224)
        for count in (1, 2, 3, 4, 5, 6, 7, 13, 30):
            d = tagged(count, "done")
            for i, u in enumerate(d["upfront_decisions"]):
                u["code"] = f"D{900 + i}"
            layout = compute_epic_layout(d, THEME)
            for card in layout["cards"]:
                card = dict(card, w=CARD_MIN_W)
                tags = _decision_tag_layout(card)
                for t in tags:
                    self.assertGreaterEqual(t["x"], card["x"])
                    self.assertLessEqual(t["x"] + t["w"], card["x"] + card["w"])
                    self.assertLessEqual(t["y"] + DTAG_H, card["y"] + card["h"])
                if any(t.get("more") for t in tags):
                    sx, sy, sd = _done_check_box(card)
                    self.assertEqual(sx, card["x"] + card["w"] - DONE_CHECK_INSET - sd)
                    self.assertLessEqual(tags[-1]["x"] + tags[-1]["w"], sx - 4)

        d = tagged(13, opened=True)
        self.assertTrue(check_map(d)["ok"], check_map(d)["errors"])
        svg = render_svg(d)
        root = ET.fromstring(card_group(svg))
        more = [e for e in root.iter() if "decision-tag-more" in classes(e)]
        self.assertEqual(len(more), 3)
        for e in more:
            self.assertIn("D13?", e.attrib["aria-label"])
            self.assertIn("1 open", e.attrib["aria-label"])
        self.check_markup(svg, 13)

    def test_overflow_is_deterministic_and_independent_of_status(self):
        reference = None
        for state in STATES:
            d = tagged(13, state)
            layout = compute_epic_layout(d, THEME)
            c = next(c for c in layout["cards"] if c["demo"]["id"] == "d1")
            tags = [(t["label"], round(t["x"] - c["x"], 2), round(t["y"] - c["y"], 2)) for t in _decision_tag_layout(c)]
            if reference is None:
                reference = tags
            self.assertEqual(tags, reference)
            # Six chips fit on a standard card; the overflow chip takes the sixth place.
        self.assertEqual([t[0] for t in reference], ["D1", "D2", "D3", "D4", "D5", "+8"])

    def test_layout_and_routing_do_not_grow(self):
        d = tagged(13)
        layout = compute_epic_layout(d, THEME)
        six = compute_epic_layout(tagged(6), THEME)
        geom = lambda l: [(c["x"], c["y"], c["w"], c["h"]) for c in l["cards"]]
        self.assertEqual(geom(layout), geom(six))
        self.assertEqual(layout["edges"], six["edges"])
        for pills in (True, False):
            self.assertEqual(render_svg(d, show_pills=pills), render_svg(copy.deepcopy(d), show_pills=pills))

    def test_fitting_chips_keep_original_positions(self):
        d = tagged(6)
        layout = compute_epic_layout(d, THEME)
        c = next(c for c in layout["cards"] if c["demo"]["id"] == "d1")
        expected = []
        x = c["x"] + 12
        for t in c["dtags"]:
            w = dtag_width(t["label"])
            expected.append((t["label"], x, c["y"] + c["h"] - 8 - DTAG_H, w))
            x += w + 4
        self.assertEqual([(t["label"], t["x"], t["y"], t["w"]) for t in _decision_tag_layout(c)], expected)
        for _, markup in self.render_all(d, True):
            self.assertNotIn("decision-tag-more", markup)
            self.assertNotIn("detail-decisions", markup)
        one = compute_epic_layout(tagged(1), THEME)
        c1 = next(c for c in one["cards"] if c["demo"]["id"] == "d1")
        self.assertEqual(_decision_tag_layout(c1)[0]["y"], c1["y"] + 10 + (18 - DTAG_H) / 2.0)

    def test_html_and_live_include_full_list_in_detail_tray(self):
        d = tagged(13)
        for pills in (True, False):
            h = render_html(d, show_pills=pills)
            for markup in (h, make_live(h)):
                self.assertIn("detail-decisions", markup)
                self.assertIn('data-decision-demo="d1"', markup)
                data_line = next(line for line in markup.splitlines() if 'id="map-data"' in line)
                for i in range(1, 14):
                    self.assertIn(f"Library pickup rule {i}?", data_line)

    def test_initiative_maps_are_unchanged_and_have_no_decision_chips(self):
        d = load("platform-modernization.json")
        for pills in (True, False):
            for mode, markup in self.render_all(d, pills):
                with self.subTest(pills=pills, mode=mode):
                    self.assertNotIn("decision-tag", card_group(markup))
                    self.assertNotIn("detail-decisions", markup)
                    self.check_markup(markup, None)


if __name__ == "__main__":
    unittest.main()
