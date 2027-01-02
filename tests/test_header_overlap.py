"""Tests for Intent Map v0.10.2: the map title and header pills never overlap."""
from __future__ import annotations

import copy
import itertools
import json
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from core.validate import check_map
from render.header import header_layout, header_pills
from render.html import render_html
from render.layout import map_heading
from render.live import make_live
from render.svg import render_svg

ROOT = Path(__file__).resolve().parent.parent
NS = "{http://www.w3.org/2000/svg}"
LONG = "Library branch pickup notices and reservation handover for members"
EXTREME = ("Library pickup notices for every regional branch " * 6) + "WM" * 90 + " <end> & final"


def _load(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def narrow_epic(single: bool = False) -> dict:
    d = _load("complete-handoff.json")
    for k in ("handoff", "defined_terms", "edge_cases", "cold_read", "shared_contract"):
        d.pop(k, None)
    d["approval"] = {"required": True, "state": "proposed"}
    d["epic"]["title"] = LONG
    first, second = d["demos"][0], d["demos"][2]
    second["lane_id"] = first["lane_id"]
    second["demo"] = 2
    second["human_steps"] = [{
        "id": "hs-approval", "kind": "approval", "when": "before",
        "summary": "Approve the reservation handover", "reason": "Branch staff must confirm readiness.",
        "owner": "Library services lead",
    }]
    d["lanes"] = d["lanes"][:1]
    d["demos"] = [first, second]
    d["edges"] = d["edges"][:1]
    for dec in d["upfront_decisions"]:
        dec["applies_to"] = [first["id"]]
    if single:
        first["human_steps"] = second.pop("human_steps")
        d["demos"] = [first]
        d["edges"] = []
        d["phases"] = d["phases"][:1]
        for dec in d["upfront_decisions"]:
            dec["applies_to"] = [first["id"]]
    return d


def _set_title(d: dict, title: str) -> dict:
    d = copy.deepcopy(d)
    key = "initiative" if d.get("kind") == "initiative-map" else "epic"
    d[key]["title"] = title
    return d


def _view(d: dict) -> dict:
    res = check_map(d)
    if not res["ok"]:
        raise AssertionError(res["errors"])
    return res["view"]


def _render_view(d: dict, title: str) -> dict:
    """A valid render view; over-limit titles must be rejected by the validator.

    The renderer is still tested directly with an over-limit title, because it must
    wrap and escape huge or hostile text defensively.
    """
    changed = _set_title(d, title)
    if len(title) <= 140:
        return _view(changed)
    res = check_map(changed)
    key = "initiative" if changed.get("kind") == "initiative-map" else "epic"
    expected = f"{key}.title must be at most 140 characters, got {len(title)}"
    if res["ok"] or expected not in res["errors"]:
        raise AssertionError(f"expected rejection with {expected!r}, got {res['errors']}")
    v = copy.deepcopy(_view(d))
    v[key]["title"] = title
    return v


def _svg(markup: str) -> ET.Element:
    start = markup.index("<svg")
    end = markup.index("</svg>", start) + len("</svg>")
    return ET.fromstring(markup[start:end])


def _header(svg: ET.Element) -> tuple[list[str], list, list[tuple[float, ...]], float, float]:
    """Return title lines, title bottom, pill rectangles, phase top, and canvas width."""
    from render.header import title_text_w

    width = float(svg.attrib["viewBox"].split()[2])
    lines: list[str] = []
    title_boxes = []
    pills = []
    phase_top = None
    for child in svg:
        cls = child.attrib.get("class", "").split()
        if "column-guides" in cls:
            break
        if "map-title" in cls:
            spans = list(child.findall(NS + "tspan"))
            for el in spans or [child]:
                text = "".join(el.itertext())
                x = float(el.attrib["x"])
                y = float(el.attrib["y"])
                lines.append(text)
                title_boxes.append((x, y - 17, x + title_text_w(text), y + 4))
        elif child.tag != NS + "rect" and child.tag != NS + "defs":
            rect = child.find(".//" + NS + "rect")
            if rect is not None:
                x, y = float(rect.attrib["x"]), float(rect.attrib["y"])
                pills.append((x, y, x + float(rect.attrib["width"]), y + float(rect.attrib["height"])))
    for child in svg:
        if child.attrib.get("class") == "phase-headers":
            phase_top = min(float(r.attrib["y"]) for r in child.findall(NS + "rect"))
    return lines, title_boxes, pills, float(phase_top), width


def _overlap(a, b) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.1 and min(a[3], b[3]) - max(a[1], b[1]) > 0.1


class HeaderOverlapTests(unittest.TestCase):
    def assert_clean(self, markup: str, view: dict, show_pills: bool = True, show_title: bool = True):
        lines, titles, pills, phase_top, width = _header(_svg(markup))
        if show_title:
            expected = map_heading(view)[0]
            self.assertEqual("".join("".join(lines).split()), "".join(expected.split()))
        else:
            self.assertEqual(lines, [])
        if not show_pills or view.get("kind") == "initiative-map":
            self.assertEqual(pills, [])
        else:
            self.assertEqual(len(pills), len(header_pills(view, True)))
        for t in titles:
            self.assertGreaterEqual(t[0], 0)
            self.assertGreaterEqual(t[1], 0)
            self.assertLessEqual(t[2], width + 0.1)
            self.assertLess(t[3], phase_top)
        for i, p in enumerate(pills):
            self.assertGreaterEqual(p[0], 0)
            self.assertLessEqual(p[2], width + 0.1)
            self.assertLess(p[3], phase_top)
            for t in titles:
                self.assertFalse(_overlap(t, p), (t, p))
            for q in pills[i + 1:]:
                self.assertFalse(_overlap(p, q), (p, q))
        return lines, pills

    def test_narrow_long_title_moves_pills_below_and_grows_header(self):
        d = narrow_epic()
        v = _view(d)
        short = _view(_set_title(d, "Library Holds"))
        for markup in (render_svg(v), render_html(v), make_live(render_html(v))):
            lines, pills = self.assert_clean(markup, v)
            self.assertEqual(lines, [LONG])
            self.assertTrue(all(p[1] > 38 for p in pills))
        a, b = _header(ET.fromstring(render_svg(v))), _header(ET.fromstring(render_svg(short)))
        self.assertGreater(a[3], b[3])
        self.assertTrue(all(p[1] == 20 for p in b[2]))

    def test_fitting_title_keeps_single_row(self):
        v = _view(_set_title(_load("order-refunds-progress.json"), "Refunds"))
        svg = render_svg(v)
        self.assertIn('<text class="map-title" x="24" y="34"', svg)
        title = next(e for e in ET.fromstring(svg) if e.attrib.get("class") == "map-title")
        self.assertEqual(list(title), [])
        self.assertTrue(all(p[1] == 20 for p in _header(ET.fromstring(svg))[2]))

    def test_matrix_of_maps_titles_and_flags(self):
        bases = {
            "narrow": narrow_epic(),
            "single": narrow_epic(single=True),
            "wide": _load("order-refunds-progress.json"),
            "initiative": _load("platform-modernization.json"),
        }
        for (name, base), title in itertools.product(bases.items(), ("Holds", LONG, EXTREME)):
            v = _render_view(base, title)
            for pills, show_title in itertools.product((True, False), repeat=2):
                with self.subTest(map=name, title=title[:30], pills=pills, show_title=show_title):
                    svg = render_svg(v, show_pills=pills, show_title=show_title)
                    self.assertEqual(svg, render_svg(v, show_pills=pills, show_title=show_title))
                    self.assert_clean(svg, v, pills, show_title)
                    html = render_html(v, show_pills=pills, show_title=show_title)
                    self.assert_clean(html, v, pills, show_title)
                    self.assert_clean(make_live(html), v, pills, show_title)

    def test_extreme_title_wraps_and_is_escaped(self):
        self.assertEqual(len(EXTREME), 488)
        v = _render_view(narrow_epic(), EXTREME)
        svg = render_svg(v)
        lines, _ = self.assert_clean(svg, v)
        self.assertGreater(len(lines), 3)
        self.assertNotIn("<end>", svg)
        self.assertIn("&lt;end&gt; &amp; final", svg)
        html = render_html(v)
        self.assertNotIn("<end>", html)
        self.assertIn("&lt;end&gt; &amp; final", html)

    def test_validator_rejects_every_title_over_140_characters(self):
        d = narrow_epic()
        for length in (141, 150, 488, 5000):
            title = ("Notify members " + "W" * length)[:length]
            for marked in (False, True):
                with self.subTest(length=length, marked=marked):
                    changed = _set_title(d, title)
                    if marked:
                        changed["handoff"] = "v1"
                    res = check_map(changed)
                    self.assertFalse(res["ok"])
                    self.assertIn(f"epic.title must be at most 140 characters, got {length}", res["errors"])
        res = check_map(_set_title(d, ("Notify members " + "W" * 140)[:140]))
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(any(w.startswith("epic.title is 140 characters") for w in res["warnings"]), res["warnings"])

    def test_all_pill_combinations_across_widths(self):
        plain = narrow_epic()
        plain["upfront_decisions"] = []
        for d in plain["demos"]:
            d.pop("human_steps", None)
        decisions = narrow_epic()
        for d in decisions["demos"]:
            d.pop("human_steps", None)
        stops = narrow_epic()
        stops["upfront_decisions"] = []
        progress = _load("order-refunds-progress.json")
        completed_only = copy.deepcopy(progress)
        for d in completed_only["demos"]:
            d.pop("progress", None)

        for base in (plain, decisions, stops, narrow_epic(), progress, completed_only):
            for title in ("Holds", LONG, EXTREME):
                v = _render_view(base, title)
                for width, show_pills, show_title in itertools.product(
                    (380, 462, 804, 1195, 2400), (True, False), (True, False)
                ):
                    if not show_pills and not show_title:
                        self.assertEqual(header_layout(v, width, False, False)["height"], 0)
                        continue
                    h = header_layout(v, width, show_pills, show_title)
                    self.assertEqual(h, header_layout(v, width, show_pills, show_title))
                    if h["stacked"]:
                        self.assertEqual(
                            "".join("".join(h["lines"]).split()) if show_title else "",
                            "".join(map_heading(v)[0].split()) if show_title else "",
                        )
                        for p, expected in zip(h["pills"], header_pills(v, show_pills)):
                            self.assertEqual(p["key"], expected["key"])
                            self.assertGreaterEqual(p["x"], 24)
                            self.assertLessEqual(p["x"] + expected["width"] * p["scale"], width - 24 + 0.1)
                            self.assertLess(p["y"] + 18, 16 + h["height"])

    def test_measured_pill_widths_match_rendered_pills(self):
        for name in ("webhook-delivery.json", "order-refunds-progress.json"):
            base = _load(name)
            # Render the original one-row header with a short title.
            short = _view(_set_title(base, "Holds"))
            original = _header(ET.fromstring(render_svg(short)))[2]
            measured = header_pills(short, True)
            long = _render_view(base, EXTREME)
            _, stacked = self.assert_clean(render_svg(long), long)
            expected = sorted(round(p["width"], 1) for p in measured)
            self.assertEqual(sorted(round(p[2] - p[0], 1) for p in stacked), expected)
            head = header_layout(short, _header(ET.fromstring(render_svg(short)))[4], True, True)
            if not head["stacked"]:
                original_span = max(p[2] for p in original) - min(p[0] for p in original)
                measured_span = sum(p["width"] for p in measured) + sum(p["gap"] for p in measured[:-1])
                self.assertAlmostEqual(original_span, measured_span, places=1)

    def test_no_title_wraps_pills_that_exceed_a_narrow_map(self):
        d = narrow_epic(single=True)
        d["demos"][0]["human_steps"].append({
            "id": "hs-fallback", "kind": "manual-action", "when": "if-needed",
            "summary": "Contact the member directly", "reason": "Fallback if no notice arrives.",
            "owner": "Library services lead",
        })
        v = _view(d)
        _, pills = self.assert_clean(render_svg(v, show_title=False), v, True, False)
        self.assertGreater(len({p[1] for p in pills}), 1)


if __name__ == "__main__":
    unittest.main()
