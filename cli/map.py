#!/usr/bin/env python3
"""Portable CLI for the Intent Map skill (intent-map; Python 3 standard library only).

Usage: python3 cli/map.py <command> ...   (or the equivalent wrapper: python3 cli/intent-map <command> ...)
Commands validate, derive, convert and render Epic Maps (epic-map v1/v2/v3) and Initiative Maps.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.classify import action_warnings, classify_action, demo_execution, demo_warnings
from core.convert import load_map_file, normalize_epic_map
from core.derive import derive_epic_schedule, derive_initiative_layers
from core.validate import check_map
from render.html import render_html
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
            rows.append({
                "id": d["id"],
                "demo": d.get("demo"),
                "name": d.get("name"),
                "execution": ex,
                "rules": rules,
                "warnings": demo_warnings(d),
            })
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                reason = "; ".join(r["rules"]) if r["rules"] else "Harness-driven config/API only"
                print(f'Demo {r["demo"]} ({r["id"]}): {r["execution"]} — {reason}')
                for w in r["warnings"]:
                    print(f"  WARNING: {w}", file=sys.stderr)
        return 0

    if not args.summary:
        print("Provide either --file <map> or --summary <text>", file=sys.stderr)
        return 2
    missing = [
        flag for flag, value in (
            ("--driver", args.driver),
            ("--surfaces", args.surfaces),
            ("--intervention", args.intervention),
        ) if value is None
    ]
    if missing:
        print(
            "classify --summary needs explicit labels: missing " + ", ".join(missing)
            + ". Pass --driver (harness-driven|human-driven), --surfaces (comma-separated), "
            "and --intervention (none|person).",
            file=sys.stderr,
        )
        return 2
    action = {
        "driver": args.driver,
        "surfaces": [s.strip() for s in args.surfaces.split(",") if s.strip()],
        "intervention": args.intervention,
        "summary": args.summary,
    }
    ex, rules = classify_action(action)
    warns = action_warnings(action)
    if args.json:
        print(json.dumps({"execution": ex, "rules": rules, "warnings": warns}, indent=2))
    else:
        print(f"{ex}: {'; '.join(rules) if rules else 'Harness-driven config/API only'}")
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
    rendered = json.dumps(out, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
        print(f"Converted {args.file} ({src_tpl}) -> {args.out} (epic-map-v3)")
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
    theme = args.theme

    try:
        if args.format == "svg":
            content = render_svg(doc, theme=theme, show_pills=show_pills, show_title=show_title)
        else:
            content = render_html(doc, theme=theme, show_pills=show_pills, show_title=show_title)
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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=Path(sys.argv[0]).name, description="Intent Map CLI — validate, derive, convert and render Epic Maps and Initiative Maps (portable, Python 3 stdlib only)")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate an epic map (v1/v2/v3) or initiative map")
    p_val.add_argument("file", help="Path to JSON or YAML map file")
    p_val.add_argument("--json", action="store_true", help="Output JSON report")
    p_val.set_defaults(func=_cmd_validate)

    p_cls = sub.add_parser("classify", help="Classify an action or all demos in a map")
    p_cls.add_argument("--file", help="Path to epic map file")
    p_cls.add_argument("--driver", choices=["harness-driven", "human-driven"], help="Required with --summary: harness-driven or human-driven")
    p_cls.add_argument("--surfaces", help="Required with --summary: comma-separated surfaces (api,config,ui,display,badge,console,message)")
    p_cls.add_argument("--intervention", choices=["none", "person"], help="Required with --summary: none or person")
    p_cls.add_argument("--summary", help="Action summary text")
    p_cls.add_argument("--json", action="store_true", help="Output JSON")
    p_cls.set_defaults(func=_cmd_classify)

    p_der = sub.add_parser("derive", help="Derive front-loaded phases and phase-ordered demo numbers")
    p_der.add_argument("file", help="Path to map file")
    p_der.add_argument("--out", "-o", help="Write derived JSON to file")
    p_der.set_defaults(func=_cmd_derive)

    p_conv = sub.add_parser("convert", help="Convert epic-map v1/v2 to epic-map-v3 JSON")
    p_conv.add_argument("file", help="Path to v1 YAML/JSON or v2 JSON file")
    p_conv.add_argument("--out", "-o", help="Output path")
    p_conv.set_defaults(func=_cmd_convert)

    p_ren = sub.add_parser("render", help="Render an epic map or initiative map to HTML or SVG")
    p_ren.add_argument("file", help="Path to map file")
    p_ren.add_argument("--format", "-f", choices=["html", "svg"], default="html")
    p_ren.add_argument("--theme", "-t", default="default", help="default | paper | dark | path/to/theme.json")
    p_ren.add_argument("--no-pills", action="store_true", help="Hide INTERACTIVE/DETERMINISTIC pills")
    p_ren.add_argument("--no-title", action="store_true", help="Hide top title and subtitle")
    p_ren.add_argument("--out", "-o", help="Output file path")
    p_ren.set_defaults(func=_cmd_render)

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
