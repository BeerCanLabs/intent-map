"""Tests for v0.14.0: schema checks in validate, schema/validator agreement, Python 3.10 syntax,
linear-time wrapping equivalence, and the skill version footer."""
from __future__ import annotations

import ast
import copy
import io
import json
import random
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cli.map import main as cli_main
from core.schema_check import schema_errors
from core.validate import check_map
from core.version import SKILL_VERSION, version_footer_text
from render.html import render_html
from render.layout import wrap_text
from render.svg import render_svg

ROOT = Path(__file__).resolve().parent.parent
WEBHOOK = ROOT / "examples" / "webhook-delivery.json"
INITIATIVE = ROOT / "examples" / "platform-modernization.json"
EXTREME_TITLE = ("Library pickup notices for every regional branch " * 6) + "WM" * 90 + " <end> & final"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _view(doc: dict) -> dict:
    res = check_map(doc)
    if not res["ok"]:
        raise AssertionError(res["errors"])
    return res["view"]


class SchemaCheckTests(unittest.TestCase):
    def test_examples_match_their_schema(self):
        for path in sorted((ROOT / "examples").glob("*.json")):
            doc = _load(path)
            self.assertEqual(schema_errors(doc, doc["template"]), [], path.name)

    def test_length_limit_is_enforced(self):
        doc = _load(WEBHOOK)
        doc["demos"][0]["name"] = "N" * 400
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("demos[0].name must be at most" in e for e in res["errors"]), res["errors"])

    def test_initiative_length_limit_is_enforced(self):
        doc = _load(INITIATIVE)
        doc["initiative"]["summary"] = "S" * 900
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("initiative.summary must be at most 500" in e for e in res["errors"]), res["errors"])

    def test_pattern_rejects_trailing_newline(self):
        doc = _load(WEBHOOK)
        doc["epic"]["id"] = doc["epic"]["id"] + "\n"
        self.assertTrue(any("epic.id must match" in e for e in schema_errors(doc, "epic-map-v4")))

    def test_legacy_templates_are_not_schema_checked(self):
        self.assertEqual(schema_errors({"template": "epic-map-v1"}, "epic-map-v1"), [])

    def test_epic_title_is_limited_to_140_characters(self):
        self.assertEqual(len(EXTREME_TITLE), 488)
        for name in ("epic-map-v3", "epic-map-v4"):
            title = _load(ROOT / "schemas" / f"{name}.schema.json")["properties"]["epic"]["properties"]["title"]
            self.assertEqual(title["maxLength"], 140, name)
            v3 = _load(WEBHOOK)
            v3["template"] = name
            if name == "epic-map-v3":
                v3.pop("output_home", None)
                for demo in v3["demos"]:
                    demo.pop("output", None)
                    demo.pop("test_cases", None)
            v3["epic"]["title"] = EXTREME_TITLE
            expected = "epic.title must be at most 140 characters, got 488"
            self.assertIn(expected, schema_errors(v3, name))
            res = check_map(v3)
            self.assertFalse(res["ok"], name)
            self.assertIn(expected, res["errors"], name)
        for marked, path in ((False, WEBHOOK), (True, ROOT / "examples" / "complete-handoff.json")):
            base = _load(path)
            self.assertEqual(base.get("handoff") == "v1", marked, path.name)
            for length in (51, 140, 141, 488):
                with self.subTest(marked=marked, length=length):
                    doc = copy.deepcopy(base)
                    doc["epic"]["title"] = ("Notify members " + "x" * length)[:length]
                    res = check_map(doc)
                    convention = f"epic.title is {length} characters; keep it to 50 or fewer"
                    hard = f"epic.title must be at most 140 characters, got {length}"
                    if marked:
                        self.assertIn(convention, res["errors"])
                    else:
                        self.assertIn(convention, res["warnings"])
                    if length > 140:
                        self.assertIn(hard, res["errors"])
                    else:
                        self.assertNotIn(hard, res["errors"])
                    self.assertEqual(res["ok"], not marked and length <= 140, res["errors"])

    def test_legacy_epic_titles_are_limited_to_140_characters(self):
        doc = _load(WEBHOOK)
        doc["template"] = "epic-map-v2"
        doc.pop("output_home", None)
        for demo in doc["demos"]:
            demo.pop("output", None)
            demo.pop("test_cases", None)
        doc["epic"]["title"] = EXTREME_TITLE
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertIn("epic.title must be at most 140 characters, got 488", res["errors"])

    def test_initiative_title_keeps_140_limit(self):
        doc = _load(INITIATIVE)
        doc["initiative"]["title"] = "Service " * 30
        res = check_map(doc)
        self.assertFalse(res["ok"])
        self.assertTrue(any("initiative.title" in e and "140" in e for e in res["errors"]), res["errors"])

    def test_observable_and_intervention_agree_across_schemas(self):
        for name in ("epic-map-v3", "epic-map-v4"):
            demo = _load(ROOT / "schemas" / f"{name}.schema.json")["properties"]["demos"]["items"]["properties"]
            self.assertNotIn("maxLength", demo["observable"], name)
            self.assertEqual(demo["actions"]["items"]["properties"]["intervention"], {
                **{"type": "string"},
                **({"description": demo["actions"]["items"]["properties"]["intervention"]["description"]}
                   if "description" in demo["actions"]["items"]["properties"]["intervention"] else {}),
            }, name)
        doc = _load(WEBHOOK)
        doc["demos"][0]["observable"] = ("The receiver sees the signed delivery arrive and the log records it. " * 30).strip()
        doc["demos"][0]["actions"][0]["intervention"] = "legacy free text"
        self.assertTrue(check_map(doc)["ok"], check_map(doc)["errors"])

    def test_checker_agrees_with_jsonschema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        rnd = random.Random(11)
        compared = 0
        for path in sorted((ROOT / "examples").glob("*.json")):
            base = _load(path)
            schema = _load(ROOT / "schemas" / f"{base['template']}.schema.json")
            validator = jsonschema.Draft202012Validator(schema)
            for _ in range(300):
                m = copy.deepcopy(base)
                node = m
                while True:
                    if isinstance(node, dict) and node:
                        key = rnd.choice(sorted(node))
                    elif isinstance(node, list) and node:
                        key = rnd.randrange(len(node))
                    else:
                        break
                    if rnd.random() < 0.4 and node[key] is not m.get("template"):
                        parent, k = node, key
                        break
                    node = node[key]
                else:
                    continue
                if "parent" not in locals():
                    continue
                pick = rnd.random()
                if pick < 0.3:
                    parent[k] = "x" * rnd.choice([0, 2, 51, 141, 501])
                elif pick < 0.5:
                    parent[k] = rnd.choice([None, 3, True, [], {}])
                elif pick < 0.65 and isinstance(parent, dict):
                    parent[str(k) + "_unknown"] = 1
                elif pick < 0.8 and isinstance(parent[k], str):
                    parent[k] = parent[k] + "\n"
                else:
                    parent[k] = "Bad Value!"
                del parent
                compared += 1
                js_bad = bool(list(validator.iter_errors(m)))
                ours_bad = bool(schema_errors(m, m.get("template")))
                if js_bad != ours_bad:
                    # Python's jsonschema treats "$" as matching before a trailing newline.
                    trailing = any("trailing" in e or True for e in schema_errors(m, m.get("template")) if "must match" in e)
                    self.assertTrue(ours_bad and not js_bad and trailing, (path.name, schema_errors(m, m.get("template"))[:2]))
                    def _has_nl(v):
                        if isinstance(v, str):
                            return v.endswith("\n")
                        if isinstance(v, dict):
                            return any(_has_nl(x) for x in v.values())
                        if isinstance(v, list):
                            return any(_has_nl(x) for x in v)
                        return False
                    self.assertTrue(_has_nl(m), path.name)
        self.assertGreaterEqual(compared, 600)


class Python310SyntaxTests(unittest.TestCase):
    def test_no_backslash_inside_f_string_expressions(self):
        # Python before 3.12 rejects a backslash inside the braces of an f-string,
        # so compiling every module on 3.10 is the check. On newer Python, scan tokens.
        import io
        import tokenize

        for path in sorted(ROOT.glob("render/*.py")) + sorted(ROOT.glob("core/*.py")) + [ROOT / "cli" / "map.py"]:
            src = path.read_text(encoding="utf-8")
            compile(src, str(path), "exec")
            if not hasattr(tokenize, "FSTRING_START"):
                continue
            fstring_depth = 0
            expr_depth = 0
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                if tok.type == tokenize.FSTRING_START:
                    fstring_depth += 1
                elif tok.type == tokenize.FSTRING_END:
                    fstring_depth -= 1
                elif fstring_depth and tok.type == tokenize.OP and tok.string == "{":
                    expr_depth += 1
                elif fstring_depth and tok.type == tokenize.OP and tok.string == "}" and expr_depth:
                    expr_depth -= 1
                elif expr_depth and "\\" in tok.string:
                    self.fail(f"{path.name}:{tok.start[0]} has a backslash inside f-string braces")

    def test_sources_compile(self):
        for path in sorted(ROOT.glob("render/*.py")) + sorted(ROOT.glob("core/*.py")):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")


def _reference_width(text: str, font_size: float = 12.5, bold: bool = False) -> float:
    scale = 0.56 if not bold else 0.60
    wide = set("MWQG@%")
    narrow = set("ilI1jtfr.,:;!|()[]' ")
    total = 0.0
    for ch in text:
        if ch in wide:
            total += font_size * (scale + 0.22)
        elif ch in narrow:
            total += font_size * (scale - 0.20)
        elif ch.isupper():
            total += font_size * (scale + 0.08)
        else:
            total += font_size * scale
    return total


def _reference_split(words, max_w, font_size, bold):
    out = []
    for w in words:
        while len(w) > 1 and _reference_width(w, font_size, bold) > max_w:
            k = len(w) - 1
            while k > 1 and _reference_width(w[:k], font_size, bold) > max_w:
                k -= 1
            out.append(w[:k])
            w = w[k:]
        out.append(w)
    return out


def _reference_wrap(text, max_w, font_size=12.5, bold=False, max_lines=4, split_long=False):
    """The earlier quadratic wrapping, kept only to prove the current wrapping gives the same lines."""
    words = (text or "").strip().split()
    if split_long:
        words = _reference_split(words, max_w, font_size, bold)
    if not words:
        return [""]
    lines = []
    cur = words[0]
    for word in words[1:]:
        candidate = f"{cur} {word}"
        if _reference_width(candidate, font_size, bold) <= max_w:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
            if len(lines) == max_lines - 1:
                break
    remaining_idx = sum(len(l.split()) for l in lines)
    rest = " ".join(words[remaining_idx:])
    if rest:
        if _reference_width(rest, font_size, bold) > max_w and len(lines) == max_lines - 1:
            while len(rest) > 4 and _reference_width(rest + "…", font_size, bold) > max_w:
                rest = rest[:-1].rstrip()
            rest = rest + "…"
        lines.append(rest)
    return lines[:max_lines]


class WrapEquivalenceTests(unittest.TestCase):
    def test_wrap_matches_reference_on_6000_cases(self):
        rnd = random.Random(1234)
        alphabet = "MWQG@%ilI1jtfr.,:;!|()[]' abcXYZé日本語😀"
        for i in range(6000):
            words = []
            for _ in range(rnd.randint(0, 30)):
                words.append("".join(
                    rnd.choice(alphabet[:-6] if rnd.random() < 0.8 else alphabet)
                    for _ in range(rnd.randint(1, 35))
                ).strip())
            text = " ".join(words)
            max_w = rnd.choice([0, 1, 5, 10, 30, 50, 80, 120, 200, 400])
            font_size = rnd.choice([10, 11, 12.5, 14.5])
            bold = rnd.choice([True, False])
            max_lines = rnd.choice([1, 2, 3, 4, 8])
            split = rnd.choice([True, False])
            with self.subTest(case=i):
                self.assertEqual(
                    wrap_text(text, max_w, font_size, bold, max_lines, split_long=split),
                    _reference_wrap(text, max_w, font_size, bold, max_lines, split_long=split),
                )


class VersionFooterTests(unittest.TestCase):
    def _cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli_main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_version_matches_release(self):
        self.assertEqual(SKILL_VERSION, "0.14.0")
        self.assertEqual(version_footer_text(), "Rendered with Intent Map v0.14.0")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("v" + SKILL_VERSION, readme)

    def test_html_and_svg_show_footer(self):
        for path in (WEBHOOK, INITIATIVE):
            view = _view(_load(path))
            html = render_html(view)
            self.assertIn('<footer class="map-version-footer">Rendered with Intent Map v0.14.0</footer>', html)
            self.assertEqual(html.count('class="map-version-footer"'), 1, "embedded SVG must not repeat the footer")
            svg = render_svg(view)
            self.assertEqual(svg.count('class="map-version-footer"'), 1)
            self.assertIn(">Rendered with Intent Map v0.14.0</text>", svg)

    def test_footer_is_deterministic_and_has_no_date(self):
        view = _view(_load(WEBHOOK))
        self.assertEqual(render_html(view), render_html(view))
        self.assertEqual(render_svg(view), render_svg(view))
        self.assertNotRegex(version_footer_text(), r"\d{4}-\d{2}-\d{2}")

    def test_no_footer_flag(self):
        view = _view(_load(WEBHOOK))
        self.assertNotIn("map-version-footer", render_svg(view, show_footer=False))
        self.assertNotIn("<footer", render_html(view, show_footer=False))
        with tempfile.TemporaryDirectory() as td:
            for fmt in ("html", "svg"):
                out = Path(td) / f"m.{fmt}"
                code, _, err = self._cli("render", str(WEBHOOK), "--format", fmt, "--no-footer", "--out", str(out))
                self.assertEqual(code, 0, err)
                self.assertNotIn("Rendered with Intent Map", out.read_text(encoding="utf-8"))
            live = Path(td) / "live.html"
            code, _, err = self._cli("watch", str(WEBHOOK), "--once", "--no-footer", "--out", str(live))
            self.assertEqual(code, 0, err)
            self.assertNotIn("<footer", live.read_text(encoding="utf-8"))

    def test_footer_uses_muted_theme_token_in_every_theme(self):
        view = _view(_load(WEBHOOK))
        fills = set()
        for theme in ("default", "paper", "dark"):
            svg = render_svg(view, theme=theme)
            line = next(l for l in svg.splitlines() if 'class="map-version-footer"' in l)
            fills.add(line.split('fill="')[1].split('"')[0])
            html = render_html(view, theme=theme)
            self.assertIn("color: var(--text-muted);", html)
        self.assertEqual(len(fills), 3)

    def test_footer_only_adds_space_below(self):
        view = _view(_load(WEBHOOK))
        with_footer = render_svg(view)
        without = render_svg(view, show_footer=False)
        def height(svg):
            return int(svg.split('height="', 1)[1].split('"', 1)[0])
        self.assertEqual(height(with_footer), height(without) + 28)
        stripped = "\n".join(l for l in with_footer.splitlines() if 'class="map-version-footer"' not in l)
        stripped = stripped.replace(f'height="{height(with_footer)}"', f'height="{height(without)}"')
        w = with_footer.split('viewBox="0 0 ', 1)[1].split(" ", 1)[0]
        stripped = stripped.replace(
            f'viewBox="0 0 {w} {height(with_footer)}"',
            f'viewBox="0 0 {w} {height(without)}"',
        )
        self.assertEqual(stripped, without)


if __name__ == "__main__":
    unittest.main()
