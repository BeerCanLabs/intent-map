"""Tests for Intent Map v0.10.0: optional live render (watch command)."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from cli.map import main as cli_main
from core.validate import check_map
from render.html import render_html
from render.live import make_live
from render.svg import render_svg

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "webhook-delivery.json"
MARKED = ROOT / "examples" / "complete-handoff.json"


def _run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli_main(list(args))
    return code, out.getvalue(), err.getvalue()


def _view(path: Path) -> dict:
    return check_map(json.loads(path.read_text(encoding="utf-8")))["view"]


class LiveRenderTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = Path(self.td.name)
        self.src = self.dir / "map.json"
        shutil.copy(EXAMPLE, self.src)

    def tearDown(self):
        self.td.cleanup()

    def test_normal_render_has_no_live_script_and_matches_hashes(self):
        hashes = json.loads((ROOT / "tests" / "fixtures" / "v070-render-hashes.json").read_text())
        for key, want in hashes.items():
            f, theme, fmt = key.split("|")
            view = _view(ROOT / f)
            out = render_html(view, theme=theme) if fmt == "html" else render_svg(view, theme=theme)
            self.assertEqual(hashlib.sha256(out.encode("utf-8")).hexdigest(), want, key)
            self.assertNotIn("intent-map-live", out)
        code, out, _ = _run("render", str(self.src))
        self.assertEqual(code, 0)
        self.assertNotIn("intent-map-live", out)

    def test_once_writes_default_fixed_path(self):
        code, out, _ = _run("watch", str(self.src), "--once")
        self.assertEqual(code, 0)
        live = self.dir / "map-live.html"
        self.assertTrue(live.exists())
        self.assertIn(live.resolve().as_uri(), out)
        html = live.read_text(encoding="utf-8")
        normal = render_html(_view(self.src))
        self.assertEqual(html, make_live(normal))
        self.assertIn('id="intent-map-live"', html)
        self.assertEqual(html.count("</body>"), 1)
        self.assertLess(html.index("intent-map-live"), html.index("</body>"))
        # Removing the live script gives back the normal render byte for byte.
        start = html.index('<script id="intent-map-live">')
        end = html.index("</script>", start) + len("</script>\n")
        self.assertEqual(html[:start] + html[end:], normal)
        self.assertEqual(oct(live.stat().st_mode & 0o777), oct(0o644))

    def test_live_script_uses_reload_and_session_storage_not_fetch(self):
        _run("watch", str(self.src), "--once", "--reload", "3.5")
        html = (self.dir / "map-live.html").read_text(encoding="utf-8")
        script = html[html.index('<script id="intent-map-live">'):]
        self.assertIn("var RELOAD_MS = 3500;", script)
        self.assertIn("location.reload()", script)
        self.assertIn("sessionStorage", script)
        self.assertIn("scrollTo", script)
        self.assertIn("is-selected", script)
        self.assertIn("dispatchEvent", script)
        for banned in ("fetch(", "XMLHttpRequest", "http://", "https://"):
            self.assertNotIn(banned, script)

    def test_custom_out_and_theme(self):
        out_path = self.dir / "review" / "live.html"
        code, _, _ = _run("watch", str(self.src), "--once", "--out", str(out_path), "--theme", "dark")
        self.assertEqual(code, 0)
        self.assertEqual(out_path.read_text(encoding="utf-8"), make_live(render_html(_view(self.src), theme="dark")))

    def test_bad_options_and_overwrite_refused(self):
        for extra in (["--reload", "0.1"], ["--reload", "99999"], ["--interval", "0"]):
            code, _, err = _run("watch", str(self.src), "--once", *extra)
            self.assertEqual(code, 1, extra)
            self.assertIn("Error:", err)
        before = self.src.read_bytes()
        code, _, err = _run("watch", str(self.src), "--once", "--out", str(self.src))
        self.assertEqual(code, 1)
        self.assertIn("overwrite", err)
        self.assertEqual(self.src.read_bytes(), before)
        code, _, err = _run("watch", str(self.dir / "missing.json"), "--once")
        self.assertEqual(code, 1)

    def test_invalid_map_refused_at_start(self):
        self.src.write_text("{\"kind\": \"epic-map\"}", encoding="utf-8")
        code, _, err = _run("watch", str(self.src), "--once")
        self.assertEqual(code, 1)
        self.assertFalse((self.dir / "map-live.html").exists())

    def _wait_for(self, pred, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if pred():
                return True
            time.sleep(0.1)
        return pred()

    def test_watch_rerenders_fixed_path_on_change_and_keeps_last_good(self):
        live = self.dir / "map-live.html"
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "cli" / "map.py"), "watch", str(self.src), "--interval", "0.2"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT),
        )
        try:
            self.assertTrue(self._wait_for(live.exists))
            first = live.read_text(encoding="utf-8")
            doc = json.loads(self.src.read_text(encoding="utf-8"))
            doc["epic"]["title"] = doc["epic"]["title"] + " LIVE-EDIT-MARKER"
            self.src.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            self.assertTrue(self._wait_for(lambda: "LIVE-EDIT-MARKER" in live.read_text(encoding="utf-8")))
            good = live.read_text(encoding="utf-8")
            self.assertNotEqual(good, first)
            self.assertIn('id="intent-map-live"', good)
            self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["map-live.html", "map.json"])

            # A half-saved edit must not replace the last good page.
            self.src.write_text("{\"kind\": \"epic-map\",", encoding="utf-8")
            time.sleep(1.0)
            self.assertEqual(live.read_text(encoding="utf-8"), good)

            doc["epic"]["title"] = doc["epic"]["title"] + " SECOND"
            self.src.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            self.assertTrue(self._wait_for(lambda: "SECOND" in live.read_text(encoding="utf-8")))
        finally:
            proc.terminate()
            out, err = proc.communicate(timeout=10)
        self.assertIn("Updated", out)
        self.assertIn("keeping the last good live map", err)

    def test_marked_example_live(self):
        src = self.dir / "marked.json"
        shutil.copy(MARKED, src)
        code, _, _ = _run("watch", str(src), "--once")
        self.assertEqual(code, 0)
        self.assertEqual((self.dir / "marked-live.html").read_text(encoding="utf-8"), make_live(render_html(_view(src))))


if __name__ == "__main__":
    unittest.main()
