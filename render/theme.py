"""Theme loading, deep merge, and WCAG 4.5 contrast validation."""
from __future__ import annotations

import json
from pathlib import Path

_THEMES_DIR = Path(__file__).resolve().parent / "themes"
_HEX = set("0123456789abcdefABCDEF")
ICONS = ("eye", "gear", "person", "diamond")
DEFAULT_THEME = "default"
BUILTIN_THEMES = ("default", "paper", "dark")


def default_theme() -> dict:
    return json.loads((_THEMES_DIR / f"{DEFAULT_THEME}.json").read_text(encoding="utf-8"))


def load_theme(source=None) -> dict:
    """Load a theme by built-in name ('default', 'paper', 'dark'), dict, or JSON file path."""
    if source is None:
        return default_theme()
    if isinstance(source, dict):
        return source
    if isinstance(source, str) and source in BUILTIN_THEMES:
        return json.loads((_THEMES_DIR / f"{source}.json").read_text(encoding="utf-8"))
    path = Path(source)
    if not path.is_file():
        raise ValueError(
            f"Unknown theme {source!r}. Built-in themes: {', '.join(BUILTIN_THEMES)} "
            f"(or pass a path to a theme JSON file)."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("theme file must be a JSON object")
    return data


def merge_theme(base: dict, override) -> dict:
    """Deep-merge override onto a copy of base. Lists and scalars replace."""
    out = json.loads(json.dumps(base))
    if not override:
        return out
    if not isinstance(override, dict):
        raise ValueError("theme override must be an object")

    def rec(dst: dict, src: dict) -> None:
        for key, value in src.items():
            if isinstance(value, dict) and isinstance(dst.get(key), dict):
                rec(dst[key], value)
            else:
                dst[key] = value

    rec(out, override)
    return out


def _hex(value: object) -> bool:
    return isinstance(value, str) and len(value) == 7 and value[0] == "#" and all(c in _HEX for c in value[1:])


def _channel(hex_color: str, index: int) -> float:
    raw = int(hex_color[1 + index * 2 : 3 + index * 2], 16) / 255
    return raw / 12.92 if raw <= 0.04045 else ((raw + 0.055) / 1.055) ** 2.4


def contrast_ratio(ink: str, fill: str) -> float:
    """WCAG 2.1 contrast ratio between ink and fill (#RRGGBB)."""
    def lum(color: str) -> float:
        r, g, b = (_channel(color, 0), _channel(color, 1), _channel(color, 2))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    light, dark = lum(ink), lum(fill)
    if dark > light:
        light, dark = dark, light
    return (light + 0.05) / (dark + 0.05)


LEGACY_BADGE_KEYS = {"INTERACTIVE": "USER_FACING", "DETERMINISTIC": "SYSTEM"}


def _normalize_badges(theme):
    """Rename pre-v0.7.0 badge keys (INTERACTIVE, DETERMINISTIC) to USER_FACING and SYSTEM."""
    if not isinstance(theme, dict) or not isinstance(theme.get("colors"), dict):
        return theme
    badges = theme["colors"].get("badges")
    if not isinstance(badges, dict) or not any(k in badges for k in LEGACY_BADGE_KEYS):
        return theme
    out = json.loads(json.dumps(theme))
    b = out["colors"]["badges"]
    for old, new in LEGACY_BADGE_KEYS.items():
        if old in b:
            legacy = b.pop(old)
            if new not in b:
                b[new] = legacy
    return out


def check_theme(theme: dict) -> dict:
    """Validate theme tokens and enforce WCAG >= 4.5 contrast on unselected and selected pill badges."""
    errors: list[str] = []
    if not isinstance(theme, dict):
        return {"ok": False, "errors": ["theme is not an object"]}
    theme = _normalize_badges(theme)
    colors = theme.get("colors") if isinstance(theme.get("colors"), dict) else {}
    shapes = theme.get("shapes") if isinstance(theme.get("shapes"), dict) else {}

    required_colors = (
        "background", "surface", "surfaceSubtle", "text", "textMuted", "textOnAccent",
        "phaseHeaderFill", "phaseHeaderBorder", "phaseHeaderInk",
        "columnGuide", "arrow", "arrowActive", "boxFill", "panelBorder", "codeBg",
    )
    for key in required_colors:
        if not _hex(colors.get(key)):
            errors.append(f"colors.{key} must be a #RRGGBB color")

    lanes = colors.get("lanes") if isinstance(colors.get("lanes"), dict) else {}
    for key in ("slice", "track"):
        pal = lanes.get(key)
        if not isinstance(pal, list) or not pal or any(not _hex(c) for c in pal):
            errors.append(f"colors.lanes.{key} must be a non-empty list of #RRGGBB colors")
    if not _hex(lanes.get("merge")):
        errors.append("colors.lanes.merge must be a #RRGGBB color")
    if _hex(lanes.get("merge")):
        merge_c = lanes["merge"].lower()
        for key in ("slice", "track"):
            pal = lanes.get(key)
            if isinstance(pal, list) and any(isinstance(c, str) and c.lower() == merge_c for c in pal):
                errors.append(f"colors.lanes.{key} must not reuse the merge color {lanes['merge']} (slices and merge rows must be visually distinct)")

    badges = colors.get("badges") if isinstance(colors.get("badges"), dict) else {}
    for kind in ("USER_FACING", "SYSTEM"):
        badge = badges.get(kind) if isinstance(badges.get(kind), dict) else {}
        for k in ("fill", "ink", "border", "dot", "selectedFill", "selectedInk", "selectedBorder", "selectedDot"):
            if not _hex(badge.get(k)):
                errors.append(f"colors.badges.{kind}.{k} must be a #RRGGBB color")
        if badge.get("icon") not in ICONS:
            errors.append(f"colors.badges.{kind}.icon must be one of {', '.join(ICONS)}")
        if _hex(badge.get("ink")) and _hex(badge.get("fill")):
            ratio = contrast_ratio(badge["ink"], badge["fill"])
            if ratio < 4.5:
                errors.append(f"{kind} unselected badge contrast {ratio:.2f} is below 4.5")
        if _hex(badge.get("selectedInk")) and _hex(badge.get("selectedFill")):
            sratio = contrast_ratio(badge["selectedInk"], badge["selectedFill"])
            if sratio < 4.5:
                errors.append(f"{kind} selected badge contrast {sratio:.2f} is below 4.5")

    comp = colors.get("completion")
    if comp is not None:
        if not isinstance(comp, dict):
            errors.append("colors.completion must be an object")
        else:
            for k in ("fill", "ink", "border"):
                if k in comp and not _hex(comp[k]):
                    errors.append(f"colors.completion.{k} must be a #RRGGBB color")
            if _hex(comp.get("ink")) and _hex(comp.get("fill")):
                cratio = contrast_ratio(comp["ink"], comp["fill"])
                if cratio < 4.5:
                    errors.append(f"completion badge contrast {cratio:.2f} is below 4.5")

    prog = colors.get("progress")
    if prog is not None:
        if not isinstance(prog, dict):
            errors.append("colors.progress must be an object")
        else:
            for state_key in ("inProgress", "waiting"):
                sub = prog.get(state_key)
                if sub is not None:
                    if not isinstance(sub, dict):
                        errors.append(f"colors.progress.{state_key} must be an object")
                    else:
                        for k in ("fill", "ink", "border"):
                            if k in sub and not _hex(sub[k]):
                                errors.append(f"colors.progress.{state_key}.{k} must be a #RRGGBB color")
                        if _hex(sub.get("ink")) and _hex(sub.get("fill")):
                            pratio = contrast_ratio(sub["ink"], sub["fill"])
                            if pratio < 4.5:
                                errors.append(f"progress.{state_key} badge contrast {pratio:.2f} is below 4.5")

    weight = shapes.get("phaseHeaderWeight")
    if not isinstance(weight, int) or isinstance(weight, bool) or not 100 <= weight <= 900:
        errors.append("shapes.phaseHeaderWeight must be an integer 100..900")
    for k in ("boxRadius", "laneRadius", "headerRadius", "borderWidth", "selectedBorderWidth"):
        v = shapes.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
            errors.append(f"shapes.{k} must be a number >= 0")
    for k in ("mergeBarDash", "columnGuideDash"):
        v = shapes.get(k)
        if not isinstance(v, str) or not v.replace(" ", "").isdigit():
            errors.append(f"shapes.{k} must be a dash pattern like '6 4'")

    return {"ok": not errors, "errors": errors}


def resolve_theme(source=None) -> dict:
    """Resolve theme by name, dict, or file path, merged over the default theme, and validate."""
    try:
        loaded = load_theme(source) if source is not None else default_theme()
        merged = merge_theme(default_theme(), _normalize_badges(loaded)) if source is not None else loaded
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "errors": [f"theme could not be read: {exc}"]}
    checked = check_theme(merged)
    checked["theme"] = merged
    return checked
