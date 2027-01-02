#!/usr/bin/env python3
"""Portable CLI for the Intent Map skill (intent-map; Python 3 standard library only).

Usage: python3 cli/map.py <command> ...   (or the equivalent wrapper: python3 cli/intent-map <command> ...)
Commands validate, derive, convert, cold-read, complete, progress, watch and render Epic Maps (epic-map v1/v2/v3) and Initiative Maps.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import time
from datetime import datetime, timezone
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import (
    LEGACY_RULE, SYSTEM_RULE, action_warnings, classify_action, demo_execution, demo_warnings,
    execution_label, infer_user_facing, is_legacy_action,
)
from core.convert import load_map_file, normalize_epic_map, v3_to_v4
from core.derive import derive_epic_schedule, derive_initiative_layers
from core.validate import check_map
from render.html import render_html
from render.live import DEFAULT_RELOAD_SECONDS, check_reload_seconds, make_live
from render.svg import render_svg
from render.theme import resolve_theme


def _cmd_validate(args: argparse.Namespace) -> int:
    doc = load_map_file(args.file)
    res = check_map(doc)
    if args.json:
        print(json.dumps({"ok": res["ok"], "errors": res["errors"], "warnings": res.get("warnings", [])}, indent=2))
    else:
        if res["ok"]:
            print(f"OK: {args.file}")
        else:
            print(f"INVALID: {args.file}", file=sys.stderr)
            for err in res["errors"]:
                print(f"  - {err}", file=sys.stderr)
        for warn in res.get("warnings") or []:
            print(f"WARNING: {warn}", file=sys.stderr)
    return 0 if res["ok"] else 1


def _cmd_classify(args: argparse.Namespace) -> int:
    if args.file:
        raw = load_map_file(args.file)
        if isinstance(raw, dict) and raw.get("kind") == "initiative-map":
            print(
                "Initiative Maps do not have demo execution classifications; classify applies to Epic Maps.",
                file=sys.stderr,
            )
            return 1
        doc, _ = normalize_epic_map(raw)
        rows = []
        for d in doc.get("demos", []):
            ex, rules = demo_execution(d.get("actions"))
            if not rules and any(is_legacy_action(a) for a in d.get("actions") or []):
                rules = [LEGACY_RULE]
            rows.append({
                "id": d["id"],
                "demo": d.get("demo"),
                "name": d.get("name"),
                "execution": ex,
                "label": execution_label(ex),
                "rules": rules,
                "warnings": demo_warnings(d),
            })
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                reason = "; ".join(r["rules"]) if r["rules"] else SYSTEM_RULE
                print(f'Demo {r["demo"]} ({r["id"]}): {r["execution"]} — {reason}')
                for w in r["warnings"]:
                    print(f"  WARNING: {w}", file=sys.stderr)
        return 0

    if not args.summary:
        print("Provide either --file <map> or --summary <text>", file=sys.stderr)
        return 2
    surfaces = [s.strip() for s in (args.surfaces or "").split(",") if s.strip()]
    inferred = args.user_facing is None
    user_facing = infer_user_facing(args.summary, surfaces) if inferred else args.user_facing == "yes"
    action = {"user_facing": user_facing, "summary": args.summary}
    if args.user_sees is not None:
        action["user_sees"] = args.user_sees
    ex, rules = classify_action(action)
    warns = action_warnings(action)
    if inferred:
        warns = [
            "Inferred from the summary only. Pass --user-facing yes|no to state whether someone using the "
            "product normally would see or experience this result."
        ] + warns
    if args.driver is not None or args.intervention is not None:
        warns.append("--driver and --intervention are legacy flags and do not affect the classification.")
    if args.json:
        print(json.dumps({"execution": ex, "label": execution_label(ex), "user_facing": user_facing, "rules": rules, "warnings": warns}, indent=2))
    else:
        print(f"{ex}: {'; '.join(rules) if rules else SYSTEM_RULE}")
        for w in warns:
            print(f"WARNING: {w}", file=sys.stderr)
    return 0


def _cmd_derive(args: argparse.Namespace) -> int:
    raw = load_map_file(args.file)
    if raw.get("kind") == "initiative-map":
        out = derive_initiative_layers(raw)
    else:
        norm, _ = normalize_epic_map(raw)
        out = derive_epic_schedule(norm)
    rendered = json.dumps(out, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
        print(f"Wrote derived schedule to {args.out}")
    else:
        print(rendered, end="")
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    raw = load_map_file(args.file)
    if raw.get("kind") == "initiative-map":
        print("Input is an initiative-map; conversion applies to epic-map v1/v2.", file=sys.stderr)
        return 1
    out, src_tpl = normalize_epic_map(raw)
    target = getattr(args, "to", None)
    if target == "v4":
        out = v3_to_v4(out)
    dst_tpl = out.get("template", "epic-map-v3")
    rendered = json.dumps(out, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
        print(f"Converted {args.file} ({src_tpl}) -> {args.out} ({dst_tpl})")
    else:
        print(rendered, end="")
    return 0


def _cmd_render(args: argparse.Namespace) -> int:
    raw = load_map_file(args.file)
    res = check_map(raw)
    if not res["ok"]:
        print(f"Refusing to render invalid map {args.file}:", file=sys.stderr)
        for err in res["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1

    doc = res["view"]
    show_pills = not args.no_pills
    show_title = not args.no_title
    show_footer = not args.no_footer
    theme = args.theme

    try:
        if args.format == "svg":
            content = render_svg(doc, theme=theme, show_pills=show_pills, show_title=show_title, show_footer=show_footer)
        else:
            content = render_html(doc, theme=theme, show_pills=show_pills, show_title=show_title, show_footer=show_footer)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        print(f"Rendered {args.format.upper()} -> {out_path} (theme={theme})")
    else:
        print(content)
    return 0


def _live_output_path(src: Path, out: str | None) -> Path:
    return Path(out) if out else src.with_name(src.stem + "-live.html")


def _write_atomic(path: Path, content: str) -> None:
    """Write via a temp file in the same folder and rename, so a reader never sees a half-written page."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _render_live_once(src: Path, out: Path, args: argparse.Namespace, reload_seconds: float) -> tuple[bool, str]:
    """Render the live page. Returns (written, message). On failure nothing is written."""
    try:
        raw = load_map_file(src)
    except FileNotFoundError:
        return False, f"file not found: {src}"
    except json.JSONDecodeError as exc:
        return False, f"malformed JSON in {src} (line {exc.lineno}, col {exc.colno}): {exc.msg}"
    except (UnicodeDecodeError, OSError, ValueError) as exc:
        return False, str(exc)
    res = check_map(raw)
    if not res["ok"]:
        return False, f"invalid map {src}: " + "; ".join(res["errors"])
    try:
        html = render_html(res["view"], theme=args.theme, show_pills=not args.no_pills, show_title=not args.no_title, show_footer=not args.no_footer)
        content = make_live(html, reload_seconds)
    except (ValueError, FileNotFoundError) as exc:
        return False, str(exc)
    try:
        if out.exists() and out.read_text(encoding="utf-8") == content:
            return True, "unchanged"
        _write_atomic(out, content)
    except OSError as exc:
        return False, str(exc)
    for warn in res.get("warnings") or []:
        print(f"WARNING: {warn}", file=sys.stderr)
    return True, "written"


def _source_digest(src: Path) -> str | None:
    try:
        st = src.stat()
        return f"{st.st_mtime_ns}:{st.st_size}:" + hashlib.sha256(src.read_bytes()).hexdigest()
    except OSError:
        return None


def _cmd_watch(args: argparse.Namespace) -> int:
    src = Path(args.file)
    out = _live_output_path(src, args.out)
    if out.resolve() == src.resolve():
        print(f"Error: the live output {out} would overwrite the map file {src}", file=sys.stderr)
        return 1
    try:
        reload_seconds = check_reload_seconds(args.reload)
        interval = float(args.interval)
        if not interval > 0:
            raise ValueError(f"--interval must be greater than 0 seconds, got {args.interval}")
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if not src.exists():
        print(f"Error: file not found: {src}", file=sys.stderr)
        return 1

    digest = _source_digest(src)
    ok, msg = _render_live_once(src, out, args, reload_seconds)
    if not ok:
        print(f"Refusing to render live map: {msg}", file=sys.stderr)
        return 1
    print(f"Live map -> {out.resolve()} (theme={args.theme}, reloads every {reload_seconds:g}s)", flush=True)
    print(f"Open it in a browser: {out.resolve().as_uri()}", flush=True)
    if args.once:
        return 0
    print(f"Watching {src} for changes every {interval:g}s. Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            time.sleep(interval)
            now = _source_digest(src)
            missing_output = not out.exists()
            if now == digest and not missing_output:
                continue
            if now is None:
                if now != digest:
                    print(f"WARNING: {src} is missing; keeping the last good live map", file=sys.stderr, flush=True)
                digest = now
                continue
            ok, msg = _render_live_once(src, out, args, reload_seconds)
            stamp = datetime.now().strftime("%H:%M:%S")
            if ok:
                digest = now
                if msg == "written":
                    print(f"[{stamp}] Updated {out}", flush=True)
            else:
                digest = now  # wait for the next change instead of repeating the same error
                print(f"[{stamp}] Not updated, keeping the last good live map: {msg}", file=sys.stderr, flush=True)
    except KeyboardInterrupt:
        print("Stopped watching.", flush=True)
        return 0


def _cmd_check_theme(args: argparse.Namespace) -> int:
    res = resolve_theme(args.theme)
    if args.json:
        print(json.dumps({"ok": res["ok"], "errors": res["errors"]}, indent=2))
    else:
        if res["ok"]:
            print(f"OK: theme '{args.theme}' passes schema & WCAG 4.5 contrast checks.")
        else:
            print(f"INVALID THEME: {args.theme}", file=sys.stderr)
            for err in res["errors"]:
                print(f"  - {err}", file=sys.stderr)
    return 0 if res["ok"] else 1


def _find_demo(doc: dict, ref: str) -> dict | None:
    demos = [d for d in doc.get("demos") or [] if isinstance(d, dict)]
    for d in demos:
        if d.get("id") == ref:
            return d
    num = ref[1:] if ref[:1] in ("#",) else ref
    if num.lower().startswith("demo"):
        num = num[4:].strip()
    if num.isdigit():
        for d in demos:
            if d.get("demo") == int(num):
                return d
    return None


def _cmd_complete(args: argparse.Namespace) -> int:
    """Record or clear demo completion (and optional sign-off). Progress only: version and approval.state are untouched."""
    path = Path(args.file)
    text = path.read_text(encoding="utf-8")
    if not (path.suffix.lower() == ".json" or text.lstrip().startswith("{")):
        print("Error: complete edits epic-map-v3 JSON files; convert legacy maps first with 'convert'.", file=sys.stderr)
        return 1
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("kind") != "epic-map" or doc.get("template") not in ("epic-map-v3", "epic-map-v4"):
        print("Error: complete applies to epic-map-v3/v4 JSON maps (completion is tracked per demo on an Epic Map).", file=sys.stderr)
        return 1
    if args.clear and args.undo:
        print("Error: use either --clear or --undo, not both.", file=sys.stderr)
        return 2
    clear = args.clear or args.undo
    has_signoff_flags = any(
        getattr(args, attr, None) is not None
        for attr in ("signed_off_by", "on_behalf_of", "at", "note")
    )
    if clear and has_signoff_flags:
        print("Error: sign-off flags (--signed-off-by, --on-behalf-of, --at, --note) cannot be used with --clear.", file=sys.stderr)
        return 2
    if not clear and not args.signed_off_by and any(
        getattr(args, attr, None) is not None for attr in ("on_behalf_of", "at", "note")
    ):
        print("Error: --on-behalf-of, --at, and --note require --signed-off-by.", file=sys.stderr)
        return 2
    approval = doc.get("approval") if isinstance(doc.get("approval"), dict) else {}
    if not clear and approval.get("state") != "approved":
        print(
            f"Error: completion tracking is for approved maps, but approval.state is {approval.get('state')!r}. "
            "Approve the map before recording completed demos.",
            file=sys.stderr,
        )
        return 1
    targets = []
    for ref in args.demo:
        d = _find_demo(doc, ref.strip())
        if d is None:
            print(f"Error: no demo matches {ref!r} (use a demo id such as d1 or a demo number such as 1).", file=sys.stderr)
            return 1
        targets.append(d)
    if not clear and args.note is not None and len(targets) > 1:
        print(
            "Error: --note cannot be used with multiple --demo flags so one observation is not stamped across multiple demos.",
            file=sys.stderr,
        )
        return 2
    if not clear and getattr(args, "output_location", None) is not None and len(targets) > 1:
        print(
            "Error: --output-location cannot be used with multiple --demo flags so one link is not stamped across multiple demos.",
            file=sys.stderr,
        )
        return 2
    before = json.dumps(doc, sort_keys=True)
    already_done = all(d.get("completed") is True for d in targets)
    for d in targets:
        if clear:
            d.pop("completed", None)
            d.pop("sign_off", None)
        else:
            d.pop("progress", None)
            d["completed"] = True
            if getattr(args, "output_location", None) is not None and isinstance(d.get("output"), dict):
                d["output"]["location"] = args.output_location.strip()
            if args.signed_off_by is not None:
                so = {
                    "by": args.signed_off_by.strip(),
                    "at": args.at.strip() if args.at is not None else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                }
                if args.on_behalf_of is not None:
                    so["on_behalf_of"] = args.on_behalf_of.strip()
                if args.note is not None:
                    so["note"] = args.note.strip()
                d["sign_off"] = so
    res = check_map(doc)
    if not res["ok"]:
        print(f"Refusing to write invalid map {args.file}:", file=sys.stderr)
        for err in res["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1
    changed = json.dumps(doc, sort_keys=True) != before
    out_path = Path(args.out) if args.out else path
    if changed or args.out:
        out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    done_n = sum(1 for d in doc.get("demos") or [] if isinstance(d, dict) and d.get("completed") is True)
    total_n = len(doc.get("demos") or [])
    verb = "Cleared completion for" if clear else "Marked completed:"
    if not clear and already_done and args.signed_off_by is not None:
        verb = "Recorded sign-off for"
    names = ", ".join(f"Demo {d['demo']} ({d['id']})" for d in targets)
    dest = f" -> {out_path}" if args.out else ""
    print(f"{verb} {names} ({done_n}/{total_n} demos done){dest}")
    return 0


def _cmd_progress(args: argparse.Namespace) -> int:
    """Record or clear live progress (in_progress or waiting) on an approved map. Version and approval.state are untouched."""
    path = Path(args.file)
    text = path.read_text(encoding="utf-8")
    if not (path.suffix.lower() == ".json" or text.lstrip().startswith("{")):
        print("Error: progress edits epic-map-v3 JSON files; convert legacy maps first with 'convert'.", file=sys.stderr)
        return 1
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("kind") != "epic-map" or doc.get("template") not in ("epic-map-v3", "epic-map-v4"):
        print("Error: progress applies to epic-map-v3/v4 JSON maps (progress is tracked per demo on an Epic Map).", file=sys.stderr)
        return 1
    if args.clear and args.state:
        print("Error: use either --state or --clear, not both.", file=sys.stderr)
        return 2
    if not args.clear and not args.state:
        print("Error: specify --state (in_progress | waiting) or --clear.", file=sys.stderr)
        return 2
    if args.clear:
        if any(getattr(args, attr, None) is not None for attr in ("on", "reason", "since")):
            print("Error: --on, --reason, and --since cannot be used with --clear.", file=sys.stderr)
            return 2
    else:
        approval = doc.get("approval") if isinstance(doc.get("approval"), dict) else {}
        if approval.get("state") != "approved":
            print(
                f"Error: progress tracking is for approved maps, but approval.state is {approval.get('state')!r}. "
                "Approve the map before recording demo progress.",
                file=sys.stderr,
            )
            return 1
        if args.state == "waiting":
            if not args.on or not args.on.strip():
                print("Error: --state waiting requires --on <person, role, or team>.", file=sys.stderr)
                return 2
            if not args.reason or not args.reason.strip():
                print("Error: --state waiting requires --reason <short sentence>.", file=sys.stderr)
                return 2
        elif args.state == "in_progress":
            if args.on is not None or args.reason is not None:
                print("Error: --on and --reason are only allowed with --state waiting, not --state in_progress.", file=sys.stderr)
                return 2
    targets = []
    for ref in args.demo:
        d = _find_demo(doc, ref.strip())
        if d is None:
            print(f"Error: no demo matches {ref!r} (use a demo id such as d1 or a demo number such as 1).", file=sys.stderr)
            return 1
        targets.append(d)
    if not args.clear:
        for d in targets:
            if d.get("completed") is True:
                print(
                    f"Error: Demo {d.get('demo')} ({d.get('id')}) is already completed; "
                    "clear its completion first with 'complete --clear'.",
                    file=sys.stderr,
                )
                return 1
    before = json.dumps(doc, sort_keys=True)
    for d in targets:
        if args.clear:
            d.pop("progress", None)
        else:
            prog: dict[str, str] = {"state": args.state}
            if args.state == "waiting":
                prog["waiting_on"] = args.on.strip()
                prog["reason"] = args.reason.strip()
            if args.since is not None:
                prog["since"] = args.since.strip()
            d["progress"] = prog
    res = check_map(doc)
    if not res["ok"]:
        print(f"Refusing to write invalid map {args.file}:", file=sys.stderr)
        for err in res["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1
    changed = json.dumps(doc, sort_keys=True) != before
    out_path = Path(args.out) if args.out else path
    if changed or args.out:
        out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    names = ", ".join(f"Demo {d['demo']} ({d['id']})" for d in targets)
    dest = f" -> {out_path}" if args.out else ""
    if args.clear:
        print(f"Cleared progress for {names}{dest}")
    else:
        print(f"Set progress={args.state} for {names}{dest}")
    return 0


def _cold_read_prompt() -> str:
    text = (ROOT / "references" / "cold-read.md").read_text(encoding="utf-8")
    return text.split("<!-- prompt:start -->", 1)[1].split("<!-- prompt:end -->", 1)[0].strip()


def _cmd_cold_read(args: argparse.Namespace) -> int:
    """Print the cold-read prompt with the map, or record and resolve a cold read on the map."""
    path = Path(args.file)
    doc = load_map_file(path)
    if not isinstance(doc, dict) or doc.get("kind") != "epic-map" or doc.get("template") not in ("epic-map-v3", "epic-map-v4"):
        print("Error: cold-read applies to epic-map-v3/v4 JSON maps.", file=sys.stderr)
        return 1
    actions = [a for a in (args.record, args.unavailable, args.resolve) if a is not None]
    if len(actions) > 1:
        print("Error: use only one of --record, --unavailable, or --resolve.", file=sys.stderr)
        return 2
    if not actions:
        shown = {k: v for k, v in doc.items() if k != "cold_read"}
        body = json.dumps(shown, indent=2, ensure_ascii=False)
        fence = chr(96) * 3
        print(f"{_cold_read_prompt()}\n\nMap version {doc.get('version')}:\n\n{fence}json\n{body}\n{fence}")
        return 0
    if args.resolve is None:
        cr = {
            "reader": (args.reader or ("none" if args.unavailable is not None else "Fresh reader")).strip(),
            "at": args.at.strip() if args.at is not None else datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "map_version": doc.get("version"),
        }
        if args.unavailable is not None:
            cr["mode"] = "unavailable"
            cr["unavailable_reason"] = args.unavailable.strip()
            cr["guesses"] = []
        else:
            raw = json.loads(Path(args.record).read_text(encoding="utf-8"))
            guesses = raw.get("guesses") if isinstance(raw, dict) else raw
            if not isinstance(guesses, list):
                print("Error: --record expects a JSON array of guesses or an object with a guesses array.", file=sys.stderr)
                return 1
            cr["mode"] = args.mode or "fresh_agent"
            cr["guesses"] = guesses
        doc["cold_read"] = cr
        n = len(cr["guesses"])
        msg = f"Recorded cold read of version {cr['map_version']} ({cr['mode']}, {n} guess{'es' if n != 1 else ''})"
    else:
        cr = doc.get("cold_read")
        guesses = cr.get("guesses") if isinstance(cr, dict) else None
        if not isinstance(guesses, list) or not 1 <= args.resolve <= len(guesses) or not isinstance(guesses[args.resolve - 1], dict):
            print(f"Error: no cold-read guess number {args.resolve} (guesses are numbered from 1).", file=sys.stderr)
            return 1
        kind = args.kind or ("decision" if args.decision else "resolved")
        if kind == "decision" and not args.decision:
            print("Error: --kind decision needs --decision.", file=sys.stderr)
            return 2
        if kind != "decision" and not (args.resolution or "").strip():
            print("Error: --resolve needs --resolution (or --decision).", file=sys.stderr)
            return 2
        g = guesses[args.resolve - 1]
        for k in ("resolution", "resolution_kind", "decision"):
            g.pop(k, None)
        g["resolution_kind"] = kind
        if args.decision:
            g["decision"] = args.decision.strip()
        if args.resolution:
            g["resolution"] = args.resolution.strip()
        msg = f"Resolved cold-read guess {args.resolve} ({kind})"
    res = check_map(doc)
    if not res["ok"]:
        print(f"Refusing to write invalid map {args.file}:", file=sys.stderr)
        for err in res["errors"]:
            print(f"  - {err}", file=sys.stderr)
        return 1
    out_path = Path(args.out) if args.out else path
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(msg + (f" -> {out_path}" if args.out else ""))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=Path(sys.argv[0]).name, description="Intent Map CLI — validate, derive, convert and render Epic Maps and Initiative Maps (portable, Python 3 stdlib only)")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate an epic map (v1/v2/v3) or initiative map")
    p_val.add_argument("file", help="Path to JSON or YAML map file")
    p_val.add_argument("--json", action="store_true", help="Output JSON report")
    p_val.set_defaults(func=_cmd_validate)

    p_cls = sub.add_parser("classify", help="Classify an action or all demos in a map")
    p_cls.add_argument("--file", help="Path to epic map file")
    p_cls.add_argument("--user-facing", dest="user_facing", choices=["yes", "no"], help="Would someone using the product normally see or experience this result? yes = USER_FACING, no = SYSTEM")
    p_cls.add_argument("--user-sees", dest="user_sees", help="Optional description of what a person can see or experience")
    p_cls.add_argument("--driver", choices=["harness-driven", "human-driven"], help="Legacy flag; ignored")
    p_cls.add_argument("--surfaces", help="Legacy surfaces; ui, display, badge or message hint USER_FACING when --user-facing is omitted")
    p_cls.add_argument("--intervention", choices=["none", "person"], help="Legacy flag; ignored")
    p_cls.add_argument("--summary", help="Action summary text")
    p_cls.add_argument("--json", action="store_true", help="Output JSON")
    p_cls.set_defaults(func=_cmd_classify)

    p_der = sub.add_parser("derive", help="Derive front-loaded phases and phase-ordered demo numbers")
    p_der.add_argument("file", help="Path to map file")
    p_der.add_argument("--out", "-o", help="Write derived JSON to file")
    p_der.set_defaults(func=_cmd_derive)

    p_conv = sub.add_parser("convert", help="Convert epic-map v1/v2/v3 to v3 or v4 JSON")
    p_conv.add_argument("file", help="Path to v1 YAML/JSON, v2 JSON, or v3 JSON file")
    p_conv.add_argument("--to", choices=("v3", "v4"), help="Target schema version (default: keep v3; pass --to v4 to upgrade to epic-map-v4)")
    p_conv.add_argument("--out", "-o", help="Output path")
    p_conv.set_defaults(func=_cmd_convert)

    p_ren = sub.add_parser("render", help="Render an epic map or initiative map to HTML or SVG")
    p_ren.add_argument("file", help="Path to map file")
    p_ren.add_argument("--format", "-f", choices=["html", "svg"], default="html")
    p_ren.add_argument("--theme", "-t", default="default", help="default | paper | dark | path/to/theme.json")
    p_ren.add_argument("--no-pills", action="store_true", help="Hide User-facing/System pills and their legend")
    p_ren.add_argument("--no-title", action="store_true", help="Hide top title and subtitle")
    p_ren.add_argument("--no-footer", action="store_true", help="Hide the skill version footer")
    p_ren.add_argument("--out", "-o", help="Output file path")
    p_ren.set_defaults(func=_cmd_render)

    p_wat = sub.add_parser("watch", help="Write a live HTML map to a fixed path and re-render it there whenever the map file changes")
    p_wat.add_argument("file", help="Path to map file")
    p_wat.add_argument("--out", "-o", help="Fixed output path (default: <map name>-live.html next to the map file)")
    p_wat.add_argument("--theme", "-t", default="default", help="default | paper | dark | path/to/theme.json")
    p_wat.add_argument("--no-pills", action="store_true", help="Hide User-facing/System pills and their legend")
    p_wat.add_argument("--no-title", action="store_true", help="Hide top title and subtitle")
    p_wat.add_argument("--no-footer", action="store_true", help="Hide the skill version footer")
    p_wat.add_argument("--interval", type=float, default=1.0, help="Seconds between checks of the map file (default 1)")
    p_wat.add_argument("--reload", type=float, default=DEFAULT_RELOAD_SECONDS, help="Seconds between the live page's reloads in the browser (default 2, range 0.5 to 3600)")
    p_wat.add_argument("--once", action="store_true", help="Write the live page once and exit without watching")
    p_wat.set_defaults(func=_cmd_watch)

    p_cmp = sub.add_parser("complete", help="Mark demos completed (or clear completion) on an approved Epic Map without changing version or approval")
    p_cmp.add_argument("file", help="Path to an epic-map-v3 JSON file")
    p_cmp.add_argument("--demo", action="append", required=True, help="Demo id (d1) or demo number (1); repeat for several demos")
    p_cmp.add_argument("--clear", action="store_true", help="Clear completion for the named demos")
    p_cmp.add_argument("--output-location", help="Record the final output link or path when marking a single demo completed")
    p_cmp.add_argument("--undo", action="store_true", help="Alias for --clear")
    p_cmp.add_argument("--signed-off-by", dest="signed_off_by", help="Optional person, role, or delegate signing off on any demo; may be added after the demo is completed")
    p_cmp.add_argument("--on-behalf-of", dest="on_behalf_of", help="Stakeholder, team, or role represented by the sign-off")
    p_cmp.add_argument("--at", help="ISO 8601 date or date-time of sign-off (defaults to today's UTC date YYYY-MM-DD)")
    p_cmp.add_argument("--note", help="Brief note of what was observed (single --demo only)")
    p_cmp.add_argument("--out", "-o", help="Write the updated map to this path instead of updating the file in place")
    p_cmp.set_defaults(func=_cmd_complete)

    p_prg = sub.add_parser("progress", help="Set or clear live demo progress (in_progress | waiting) on an approved Epic Map")
    p_prg.add_argument("file", help="Path to an epic-map-v3 JSON file")
    p_prg.add_argument("--demo", action="append", required=True, help="Demo id (d1) or demo number (1); repeat for several demos")
    p_prg.add_argument("--state", choices=("in_progress", "waiting"), help="Live progress state")
    p_prg.add_argument("--on", help="Who must act (required for --state waiting)")
    p_prg.add_argument("--reason", help="One short sentence explaining what is needed (required for --state waiting)")
    p_prg.add_argument("--since", help="Optional ISO 8601 date or date-time when the demo entered this state")
    p_prg.add_argument("--clear", action="store_true", help="Clear progress for the named demos (always allowed)")
    p_prg.add_argument("--out", "-o", help="Write the updated map to this path instead of updating the file in place")
    p_prg.set_defaults(func=_cmd_progress)

    p_cr = sub.add_parser("cold-read", help="Print the cold-read prompt with the map, or record and resolve a cold read")
    p_cr.add_argument("file", help="Path to an epic-map-v3 JSON file")
    p_cr.add_argument("--record", metavar="GUESSES_JSON", help="Store the reader's guesses as cold_read for the current map version")
    p_cr.add_argument("--reader", help="Who did the cold read")
    p_cr.add_argument("--mode", choices=("fresh_agent", "fresh_session"), help="How the read was done (default fresh_agent)")
    p_cr.add_argument("--at", help="ISO 8601 date or date-time of the read (defaults to today's UTC date)")
    p_cr.add_argument("--unavailable", metavar="REASON", help="Record honestly that no fresh reader or session was possible")
    p_cr.add_argument("--resolve", type=int, metavar="N", help="Resolve guess number N (from 1)")
    p_cr.add_argument("--resolution", help="How the guess was resolved, or why it is left to the builder")
    p_cr.add_argument("--kind", choices=("resolved", "decision", "left_to_builder"), help="Kind of resolution")
    p_cr.add_argument("--decision", help="upfront_decisions id or code (such as D2) that settles the guess")
    p_cr.add_argument("--out", "-o", help="Write the updated map to this path instead of updating the file in place")
    p_cr.set_defaults(func=_cmd_cold_read)

    p_th = sub.add_parser("check-theme", help="Validate theme tokens and WCAG 4.5 contrast")
    p_th.add_argument("theme", help="default | paper | dark | path/to/theme.json")
    p_th.add_argument("--json", action="store_true", help="Output JSON report")
    p_th.set_defaults(func=_cmd_check_theme)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        target = exc.filename or getattr(args, "file", None) or getattr(args, "theme", "")
        print(f"Error: file not found: {target}", file=sys.stderr)
        return 1
    except IsADirectoryError as exc:
        target = exc.filename or getattr(args, "file", "")
        print(f"Error: expected a file but got a directory: {target}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        target = getattr(args, "file", None) or getattr(args, "theme", "input")
        print(f"Error: malformed JSON in {target} (line {exc.lineno}, col {exc.colno}): {exc.msg}", file=sys.stderr)
        return 1
    except (UnicodeDecodeError, PermissionError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
