"""Deterministic SVG renderer for Epic Maps and Initiative Maps."""
from __future__ import annotations

from html import escape
from core.classify import demo_execution
from render.layout import (
    compute_epic_layout, compute_initiative_layout, approx_text_w, wrap_text, lane_color_map, PILL_H,
    map_heading, SUB_LINE_H, SUB_FONT_SIZE, intent_text_x, intent_block_height,
    INTENT_BLOCK_TOP, INTENT_PAD_TOP, INTENT_EYEBROW_H, INTENT_ACCENT_W,
)
from render.theme import resolve_theme

MARGIN_X_SVG = 24


def _esc(s: str) -> str:
    return escape(str(s), quote=True)


PILL_FONT = 9.5
ICON_BOX = 11.0


def neutral_badge(colors: dict) -> dict:
    """Neutral high-contrast execution badge derived from the theme's own tokens."""
    return {
        "fill": colors["surfaceSubtle"],
        "ink": colors["text"],
        "border": colors["textMuted"],
        "selectedFill": colors["text"],
        "selectedInk": colors["background"],
        "selectedBorder": colors["text"],
    }


def _icon_svg(kind: str, x: float, y: float, color_cls: str = "pill-icon") -> str:
    """Small geometric icon for execution badges (check-box, cursor) and status badges (check, dot)."""
    if kind == "DETERMINISTIC":
        return (
            f'<g class="{color_cls}" data-icon="check-box" aria-hidden="true">'
            f'<rect x="{x + 0.8:.2f}" y="{y + 0.8:.2f}" width="9.4" height="9.4" rx="2" fill="none" stroke="currentColor" stroke-width="1.4"/>'
            f'<path d="M {x + 3.0:.2f} {y + 5.7:.2f} L {x + 4.8:.2f} {y + 7.5:.2f} L {x + 8.1:.2f} {y + 3.6:.2f}" '
            f'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
            f'</g>'
        )
    if kind == "APPROVED":
        return (
            f'<g class="{color_cls}" data-icon="check" aria-hidden="true">'
            f'<path d="M {x + 1.8:.2f} {y + 5.8:.2f} L {x + 4.4:.2f} {y + 8.4:.2f} L {x + 9.2:.2f} {y + 2.8:.2f}" '
            f'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
            f'</g>'
        )
    if kind == "PROPOSED":
        return (
            f'<g class="{color_cls}" data-icon="dot" aria-hidden="true">'
            f'<circle cx="{x + 5.5:.2f}" cy="{y + 5.5:.2f}" r="3.4" fill="none" stroke="currentColor" stroke-width="1.6"/>'
            f'</g>'
        )
    return (
        f'<g class="{color_cls}" data-icon="cursor" aria-hidden="true">'
        f'<path d="M {x + 2.2:.2f} {y + 0.8:.2f} L {x + 2.2:.2f} {y + 9.6:.2f} L {x + 4.5:.2f} {y + 7.4:.2f} '
        f'L {x + 6.1:.2f} {y + 10.4:.2f} L {x + 7.7:.2f} {y + 9.6:.2f} L {x + 6.1:.2f} {y + 6.7:.2f} '
        f'L {x + 9.2:.2f} {y + 6.5:.2f} Z" fill="currentColor" stroke="currentColor" stroke-width="0.6" stroke-linejoin="round"/>'
        f'</g>'
    )


def _pill_width(label: str) -> int:
    text_w = approx_text_w(label, font_size=PILL_FONT, bold=True)
    return max(58, int(round(text_w + 7 + ICON_BOX + 4 + 8)))


def _pill_svg(x_right: float, y: float, label: str, badge: dict, cls: str = "") -> str:
    """Render a neutral, high-contrast execution pill with a geometric icon, right-aligned at x_right."""
    w = _pill_width(label)
    x = x_right - w
    ink = badge["ink"]
    parts = [f'<g class="pill {cls}" data-pill-kind="{_esc(label)}" style="color: {ink}">']
    parts.append(
        f'<rect class="pill-bg" x="{x:.1f}" y="{y:.1f}" width="{w}" height="{PILL_H}" '
        f'rx="{PILL_H / 2:.1f}" fill="{badge["fill"]}" stroke="{badge["border"]}" stroke-width="1"/>'
    )
    parts.append(_icon_svg(label, x + 7, y + (PILL_H - ICON_BOX) / 2.0))
    tx = x + 7 + ICON_BOX + 4
    ty = y + PILL_H / 2 + 3.2
    parts.append(
        f'<text class="pill-text" x="{tx:.1f}" y="{ty:.1f}" font-size="{PILL_FONT}" '
        f'font-weight="700" letter-spacing="0.3" fill="{ink}">{_esc(label)}</text>'
    )
    parts.append("</g>")
    return "".join(parts)


def _render_svg_shared_contract(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Render a compact Shared Contract table for standalone SVG output."""
    items = doc.get("shared_contract") or []
    if not items:
        return [], 0
    colors = theme["colors"]
    mono = theme["typography"]["monoFamily"]
    lane_colors = lane_color_map(doc.get("lanes") or [], theme)
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 16
    inner_w = bw - 2 * pad
    # Column widths: Name, Kind (generous so no mid-word wrap), Value, Owner, Consumers
    c_name = max(140, int(inner_w * 0.19))
    c_kind = max(135, int(inner_w * 0.16))
    c_owner = max(110, int(inner_w * 0.12))
    c_cons = max(165, int(inner_w * 0.19))
    c_val = max(180, inner_w - c_name - c_kind - c_owner - c_cons)
    xs = [bx + pad, bx + pad + c_name, bx + pad + c_name + c_kind, bx + pad + c_name + c_kind + c_val, bx + pad + c_name + c_kind + c_val + c_owner]

    row_layouts = []
    for item in items:
        name_lines = wrap_text(item.get("name", ""), c_name - 12, font_size=11.0, bold=True, max_lines=3)
        kind_lines = wrap_text(item.get("kind", ""), c_kind - 12, font_size=11.0, bold=False, max_lines=3)
        val_txt = item.get("value_or_signature") or item.get("value") or ""
        val_lines = wrap_text(val_txt, c_val - 12, font_size=11.0, bold=False, max_lines=4)
        cons = item.get("consumers") or []
        n_lines = max(len(name_lines), len(kind_lines), len(val_lines), max(1, (len(cons) + 1) // 2))
        rh = max(30, n_lines * 16 + 14)
        row_layouts.append((item, name_lines, kind_lines, val_lines, rh))

    header_h = 34 + 24
    total_h = header_h + sum(r[4] for r in row_layouts) + 14
    parts: list[str] = [f'<g class="shared-contract-svg" aria-label="Shared Contract">']
    parts.append(
        f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{total_h}" rx="12" '
        f'fill="{colors["surface"]}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 26}" font-size="14" font-weight="800" fill="{colors["text"]}">Shared Contract</text>'
    )
    hy = start_y + 48
    headers = ("NAME", "KIND", "VALUE / SIGNATURE", "OWNER SLICE", "CONSUMERS")
    for hx, hlabel in zip(xs, headers):
        parts.append(
            f'<text x="{hx}" y="{hy}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">{hlabel}</text>'
        )
    parts.append(
        f'<line x1="{bx + pad}" y1="{hy + 8}" x2="{bx + bw - pad}" y2="{hy + 8}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )

    def _chip_svg(cx: float, cy: float, sid: str) -> tuple[str, float]:
        accent = lane_colors.get(sid) or colors["panelBorder"]
        tw = approx_text_w(sid, font_size=10.5, bold=True)
        cw = max(54, int(round(tw + 22)))
        ch = 19
        g = (
            f'<g class="slice-chip-svg" data-slice-id="{_esc(sid)}">'
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw}" height="{ch}" rx="{ch / 2:.1f}" '
            f'fill="{colors["surface"]}" stroke="{accent}" stroke-width="1.3"/>'
            f'<circle cx="{cx + 8.5:.1f}" cy="{cy + ch / 2:.1f}" r="3.0" fill="{accent}"/>'
            f'<text x="{cx + 15:.1f}" y="{cy + 13.2:.1f}" font-size="10.5" font-weight="600" '
            f'font-family="{mono}" fill="{colors["text"]}">{_esc(sid)}</text></g>'
        )
        return g, cw + 5

    ry = hy + 10
    for idx, (item, name_lines, kind_lines, val_lines, rh) in enumerate(row_layouts):
        if idx > 0:
            parts.append(
                f'<line x1="{bx + pad}" y1="{ry}" x2="{bx + bw - pad}" y2="{ry}" stroke="{colors["panelBorder"]}" stroke-opacity="0.55" stroke-width="1"/>'
            )
        for i, ln in enumerate(name_lines):
            parts.append(
                f'<text x="{xs[0]}" y="{ry + 18 + i * 15}" font-size="11" font-weight="600" font-family="{mono}" fill="{colors["text"]}">{_esc(ln)}</text>'
            )
        for i, ln in enumerate(kind_lines):
            parts.append(
                f'<text x="{xs[1]}" y="{ry + 18 + i * 15}" font-size="11" font-weight="500" fill="{colors["text"]}">{_esc(ln)}</text>'
            )
        for i, ln in enumerate(val_lines):
            parts.append(
                f'<text x="{xs[2]}" y="{ry + 18 + i * 15}" font-size="11" font-weight="500" font-family="{mono}" fill="{colors["text"]}">{_esc(ln)}</text>'
            )
        chip_g, _ = _chip_svg(xs[3], ry + 6, str(item.get("owner_slice", "")))
        parts.append(chip_g)
        cx_cur = xs[4]
        cy_cur = ry + 6
        max_x = bx + bw - pad
        for cid in item.get("consumers") or []:
            cg, adv = _chip_svg(cx_cur, cy_cur, str(cid))
            if cx_cur + adv > max_x + 2 and cx_cur > xs[4]:
                cx_cur = xs[4]
                cy_cur += 22
                cg, adv = _chip_svg(cx_cur, cy_cur, str(cid))
            parts.append(cg)
            cx_cur += adv
        ry += rh

    parts.append("</g>")
    return parts, total_h


def render_svg(
    doc: dict,
    *,
    theme=None,
    show_pills: bool = True,
    show_title: bool = True,
    embedded: bool = False,
) -> str:
    """Render a validated epic-map-v3 view or initiative-map-v1 dict to deterministic SVG.

    embedded=True is used by the HTML page (SVG gets role="group" so its button cards stay
    exposed to assistive tech); a standalone SVG gets role="img". Both carry <title>/<desc>.
    """
    resolved = resolve_theme(theme)
    if not resolved["ok"]:
        raise ValueError("Invalid theme: " + "; ".join(resolved["errors"]))
    th = resolved["theme"]
    colors = th["colors"]
    shapes = th["shapes"]
    font = th["typography"]["fontFamily"]

    kind = doc.get("kind", "epic-map")
    if kind == "initiative-map":
        layout = compute_initiative_layout(doc, th, show_pills=show_pills, show_title=show_title)
    else:
        layout = compute_epic_layout(doc, th, show_pills=show_pills, show_title=show_title)

    w = layout["width"]
    contract_parts: list[str] = []
    contract_h = 0
    if not embedded and kind == "epic-map" and doc.get("shared_contract"):
        contract_parts, contract_h = _render_svg_shared_contract(doc, th, w, layout["height"] - 8)
    h = layout["height"] + (contract_h + 16 if contract_h else 0)
    out: list[str] = []

    title_txt, sub_txt = map_heading(doc)
    if kind == "initiative-map":
        n_lanes = len(doc.get("tracks") or [])
        n_cols = len({e["layer"] for e in doc.get("epics") or []})
        n_cards = len(doc.get("epics") or [])
        desc_txt = (
            f"Initiative map with {n_lanes} tracks, {n_cols} layers and {n_cards} epics. "
            f"{sub_txt} Informational only; no approval gate."
        )
    else:
        n_lanes = len(doc.get("lanes") or [])
        n_cols = len({d["phase"] for d in doc.get("demos") or []})
        n_cards = len(doc.get("demos") or [])
        n_int = sum(1 for d in doc.get("demos") or [] if (d.get("execution") or demo_execution(d.get("actions"))[0]) == "INTERACTIVE")
        desc_txt = (
            f"Epic map with {n_lanes} lanes, {n_cols} phases and {n_cards} demos "
            f"({n_int} interactive, {n_cards - n_int} deterministic). Outcome: {sub_txt}"
        )
    role = "group" if embedded else "img"
    out.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" class="epic-map-svg" data-kind="{_esc(kind)}" '
        f'role="{role}" aria-labelledby="map-svg-title" aria-describedby="map-svg-desc" '
        f'style="font-family: {font}; background: {colors["background"]};">'
    )
    out.append(f'<title id="map-svg-title">{_esc(title_txt)}</title>')
    out.append(f'<desc id="map-svg-desc">{_esc(desc_txt)}</desc>')

    out.append("<defs>")
    out.append(
        f'<marker id="arrow-head" viewBox="0 0 10 10" refX="8.5" refY="5" '
        f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="{colors["arrow"]}"/>'
        f"</marker>"
    )
    out.append(
        f'<marker id="arrow-head-active" viewBox="0 0 10 10" refX="8.5" refY="5" '
        f'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
        f'<path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="{colors["arrowActive"]}"/>'
        f"</marker>"
    )
    out.append("</defs>")

    out.append(f'<rect x="0" y="0" width="{w}" height="{h}" fill="{colors["background"]}"/>')

    if show_title:
        out.append(
            f'<text class="map-title" x="24" y="34" font-size="18" font-weight="800" fill="{colors["text"]}">'
            f'{_esc(title_txt)}</text>'
        )
        lines = layout.get("subtitle_lines") or [sub_txt]
        bx = MARGIN_X_SVG
        bw = w - 2 * MARGIN_X_SVG
        bh = intent_block_height(len(lines))
        by = INTENT_BLOCK_TOP
        eyebrow = "INTENT" if kind != "initiative-map" else "INTENT"
        out.append('<g class="intent-block" role="note" aria-label="Intent">')
        out.append(
            f'<rect class="intent-bg" x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="10" '
            f'fill="{colors["surfaceSubtle"]}"/>'
        )
        out.append(
            f'<rect class="intent-accent" x="{bx}" y="{by}" width="{INTENT_ACCENT_W + 6}" height="{bh}" rx="3" '
            f'fill="{colors["text"]}"/>'
        )
        out.append(
            f'<rect class="intent-bg-cover" x="{bx + INTENT_ACCENT_W}" y="{by}" width="8" height="{bh}" '
            f'fill="{colors["surfaceSubtle"]}"/>'
        )
        tx = intent_text_x()
        out.append(
            f'<text class="intent-eyebrow" x="{tx:.1f}" y="{by + INTENT_PAD_TOP + 10:.1f}" font-size="10" '
            f'font-weight="800" letter-spacing="1.6" fill="{colors["text"]}">{eyebrow}</text>'
        )
        base = by + INTENT_PAD_TOP + INTENT_EYEBROW_H + SUB_FONT_SIZE
        for i, line in enumerate(lines):
            out.append(
                f'<text class="map-subtitle" x="{tx:.1f}" y="{base + i * SUB_LINE_H:.1f}" '
                f'font-size="{SUB_FONT_SIZE}" font-weight="600" '
                f'fill="{colors["text"]}">{_esc(line)}</text>'
            )
        out.append("</g>")

    if kind == "epic-map" and show_pills:
        ly = 20 if show_title else 14
        rx = w - 24
        det_badge = neutral_badge(colors)
        int_badge = neutral_badge(colors)
        out.append(_pill_svg(rx, ly, "DETERMINISTIC", det_badge, cls="legend-pill pill-deterministic"))
        det_w = _pill_width("DETERMINISTIC")
        out.append(_pill_svg(rx - det_w - 8, ly, "INTERACTIVE", int_badge, cls="legend-pill"))

    out.append('<g class="column-guides">')
    for ph in layout["phase_headers"]:
        gx = ph["guide_x"]
        out.append(
            f'<line x1="{gx:.1f}" y1="{layout["grid_top"]}" x2="{gx:.1f}" y2="{layout["grid_bottom"]}" '
            f'stroke="{colors["columnGuide"]}" stroke-width="1.2" '
            f'stroke-dasharray="{shapes["columnGuideDash"]}"/>'
        )
    out.append("</g>")

    out.append('<g class="phase-headers">')
    for ph in layout["phase_headers"]:
        out.append(
            f'<rect x="{ph["x"]}" y="{ph["y"]}" width="{ph["w"]}" height="{ph["h"]}" '
            f'rx="{shapes["headerRadius"]}" fill="{colors["phaseHeaderFill"]}" '
            f'stroke="{colors["phaseHeaderBorder"]}" stroke-width="1.4"/>'
        )
        cx = ph["x"] + ph["w"] / 2.0
        cy = ph["y"] + ph["h"] / 2.0 + 5.0
        out.append(
            f'<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-size="14" '
            f'font-weight="{shapes["phaseHeaderWeight"]}" fill="{colors["phaseHeaderInk"]}">'
            f'{_esc(ph["label"])}</text>'
        )
    out.append("</g>")

    out.append('<g class="lanes">')
    band_op = colors["lanes"].get("bandOpacity", 0.08)
    border_op = colors["lanes"].get("bandBorderOpacity", 0.30)
    lr = shapes["laneRadius"]
    for lr_info in layout["lanes"]:
        lane = lr_info["lane"]
        c = lr_info["color"]
        lx, ly, lw, lh = lr_info["x"], lr_info["y"], lr_info["w"], lr_info["h"]
        out.append(f'<g class="lane-band" data-lane-id="{_esc(lane["id"])}">')
        out.append(
            f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="{lr}" '
            f'fill="{c}" fill-opacity="{band_op}"/>'
        )
        out.append(
            f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" rx="{lr}" '
            f'fill="none" stroke="{c}" stroke-opacity="{border_op}" stroke-width="1.2"/>'
        )
        out.append(
            f'<rect x="{lx}" y="{ly}" width="7" height="{lh}" rx="3.5" fill="{c}"/>'
        )
        lines = lr_info["label_lines"]
        kind_tag = lane.get("kind", "slice").upper()
        if lr_info.get("header_layout") == "top":
            out.append(
                f'<text x="{lx + 18}" y="{ly + 20:.1f}" font-size="10" font-weight="700" '
                f'letter-spacing="0.6" fill="{c}">{_esc(kind_tag)}</text>'
            )
            title_txt = " ".join(lines)
            out.append(
                f'<text x="{lx + 64}" y="{ly + 20:.1f}" font-size="12.5" font-weight="700" '
                f'fill="{colors["text"]}">{_esc(title_txt)}</text>'
            )
        else:
            total_txt_h = len(lines) * 18 + 16
            ty0 = ly + (lh - total_txt_h) / 2.0 + 11
            out.append(
                f'<text x="{lx + 18}" y="{ty0:.1f}" font-size="10" font-weight="700" '
                f'letter-spacing="0.6" fill="{c}">{_esc(kind_tag)}</text>'
            )
            for i, line in enumerate(lines):
                out.append(
                    f'<text x="{lx + 18}" y="{ty0 + 17 + i * 18:.1f}" font-size="13" '
                    f'font-weight="700" fill="{colors["text"]}">{_esc(line)}</text>'
                )
        out.append("</g>")
    out.append("</g>")

    if layout["merge_bars"]:
        out.append('<g class="merge-rails">')
        for mb in layout["merge_bars"]:
            c = mb["color"]
            cy = mb.get("cy", mb["y"] + mb["h"] / 2.0)
            x0, x1 = mb["x"], mb["x"] + mb["w"]
            label = mb["label"]
            lab_w = approx_text_w(label, 11.0, True) + 22
            lab_h = 22
            lx = (x0 + x1) / 2.0 - lab_w / 2.0
            out.append(f'<g class="merge-rail" data-lane-id="{_esc(mb["lane_id"])}">')
            out.append(
                f'<line class="merge-rail-line" x1="{x0:.1f}" y1="{cy:.1f}" x2="{x1:.1f}" y2="{cy:.1f}" '
                f'stroke="{c}" stroke-width="1.6" stroke-dasharray="2 5" stroke-linecap="round"/>'
            )
            for nx in [x0] + list(mb.get("nodes") or []) + [x1]:
                if lx - 4 < nx < lx + lab_w + 4:
                    continue
                out.append(
                    f'<circle class="merge-rail-node" cx="{nx:.1f}" cy="{cy:.1f}" r="3.2" '
                    f'fill="{colors["background"]}" stroke="{c}" stroke-width="1.6"/>'
                )
            out.append(
                f'<rect class="merge-rail-label-bg" x="{lx:.1f}" y="{cy - lab_h / 2.0:.1f}" width="{lab_w:.1f}" '
                f'height="{lab_h}" rx="{lab_h / 2.0:.1f}" fill="{colors["surface"]}" stroke="{c}" stroke-width="1.2"/>'
            )
            out.append(
                f'<text class="merge-rail-label" x="{(x0 + x1) / 2.0:.1f}" y="{cy + 4.0:.1f}" text-anchor="middle" '
                f'font-size="11" font-weight="700" fill="{colors["text"]}">{_esc(label)}</text>'
            )
            out.append("</g>")
        out.append("</g>")

    out.append('<g class="edges">')
    for ep in layout["edges"]:
        ekind = ep.get("kind", "regular")
        marker = "" if ekind == "merge-in" else ' marker-end="url(#arrow-head)"'
        out.append(
            f'<path class="edge-path" data-edge-kind="{_esc(ekind)}" data-from="{_esc(ep["from"])}" data-to="{_esc(ep["to"])}" '
            f'd="{ep["d"]}" fill="none" stroke="{colors["arrow"]}" stroke-width="1.7"{marker}/>'
        )
    out.append("</g>")

    if layout.get("merge_gates"):
        out.append('<g class="merge-gates">')
        for mg in layout["merge_gates"]:
            if "y" not in mg or "h" not in mg:
                continue
            gx = mg["x"]
            gw = mg["w"]
            gy = mg["y"]
            gh = mg["h"]
            gc = mg["color"]
            out.append(f'<g class="merge-gate" data-lane-id="{_esc(mg["lane_id"])}">')
            out.append(
                f'<rect class="merge-gate-bar" x="{gx - gw / 2.0:.1f}" y="{gy:.1f}" width="{gw:.1f}" '
                f'height="{gh:.1f}" rx="{gw / 2.0:.1f}" fill="{gc}"/>'
            )
            pill_txt = mg.get("label") or "MERGE"
            pw = approx_text_w(pill_txt, 9.5, True) + 16
            ph = 18
            px = gx - pw / 2.0
            steep_from_above = any(
                ep.get("kind") == "merge-in" and ep.get("gate_lane") == mg["lane_id"]
                and ep.get("points") and ep["points"][0][1] < gy - 45.0
                and ep["points"][0][0] > gx - 180.0
                for ep in layout["edges"]
            )
            py = (gy + gh + 6.0) if steep_from_above else max(layout["grid_top"] + 2.0, gy - ph - 6.0)
            out.append(
                f'<rect class="merge-gate-pill-bg" x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" '
                f'height="{ph}" rx="{ph / 2.0:.1f}" fill="{colors["surface"]}" stroke="{gc}" stroke-width="1.4"/>'
            )
            out.append(
                f'<text class="merge-gate-pill" x="{gx:.1f}" y="{py + 12.5:.1f}" text-anchor="middle" '
                f'font-size="9.5" font-weight="800" letter-spacing="0.6" fill="{colors["text"]}">{_esc(pill_txt)}</text>'
            )
            for nd in mg.get("in_nodes") or []:
                out.append(
                    f'<circle class="merge-gate-node merge-gate-in" cx="{nd["x"]:.1f}" cy="{nd["y"]:.1f}" r="3.4" '
                    f'fill="{colors["surface"]}" stroke="{gc}" stroke-width="1.8"/>'
                )
            for nd in mg.get("out_nodes") or []:
                out.append(
                    f'<circle class="merge-gate-node merge-gate-out" cx="{nd["x"]:.1f}" cy="{nd["y"]:.1f}" r="3.4" '
                    f'fill="{gc}" stroke="{colors["surface"]}" stroke-width="1.2"/>'
                )
            out.append("</g>")
        out.append("</g>")

    out.append('<g class="cards">')
    br = shapes["boxRadius"]
    bw = shapes["borderWidth"]
    lane_names = {}
    for ln in (doc.get("lanes") or []) + (doc.get("tracks") or []):
        lane_names[ln["id"]] = ln.get("name", ln["id"])
    ordered_cards = sorted(
        layout["cards"],
        key=(lambda c: (c["demo"]["demo"], c["demo"]["id"])) if kind == "epic-map"
        else (lambda c: (c["epic"].get("number") if c["epic"].get("number") is not None else 0, c["epic"]["id"])),
    )
    for card in ordered_cards:
        cx, cy, cw, ch = card["x"], card["y"], card["w"], card["h"]
        accent = card["color"]
        if kind == "epic-map":
            d = card["demo"]
            cid = d["id"]
            coord = f'Demo {d["demo"]}'
            exec_kind = d.get("execution") or demo_execution(d.get("actions"))[0]
            lane_name = lane_names.get(d["lane_id"], d["lane_id"])
            lane_kind = next((ln.get("kind", "slice") for ln in doc.get("lanes") or [] if ln["id"] == d["lane_id"]), "slice")
            lane_desc = lane_name if lane_kind == "merge" or lane_name.lower().startswith("slice") else f"Slice {lane_name}"
            label = (
                f'{coord}, Phase {d["phase"]}, {lane_desc}: {d["name"]}. '
                f'{exec_kind.capitalize()} demo. Press Enter to view details.'
            )
            out.append(
                f'<g class="map-card" role="button" tabindex="0" aria-expanded="false" aria-controls="detail-panel" '
                f'data-card-id="{_esc(cid)}" data-exec="{_esc(exec_kind)}" '
                f'data-accent="{_esc(accent)}" aria-label="{_esc(label)}">'
            )
            if embedded:
                out.append(
                    f'<rect class="card-focus" aria-hidden="true" opacity="0" x="{cx - 4}" y="{cy - 4}" width="{cw + 8}" height="{ch + 8}" '
                    f'rx="{br + 4}" fill="none" stroke="{colors["text"]}" stroke-width="3"/>'
                )
            out.append(
                f'<rect class="card-bg" x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="{br}" '
                f'fill="{colors["boxFill"]}" stroke="{accent}" stroke-width="{bw}"/>'
            )
            out.append(
                f'<text class="card-coord" x="{cx + 12}" y="{cy + 23}" font-size="12.5" '
                f'font-weight="800" fill="{accent}">{_esc(coord)}</text>'
            )
            if show_pills:
                badge = neutral_badge(colors)
                out.append(_pill_svg(cx + cw - 10, cy + 10, exec_kind, badge, cls=f"card-pill pill-{exec_kind.lower()}"))
            for i, line in enumerate(card["title_lines"]):
                out.append(
                    f'<text class="card-title" x="{cx + 12}" y="{cy + 44 + i * 16}" font-size="12.5" '
                    f'font-weight="600" fill="{colors["text"]}">{_esc(line)}</text>'
                )
            out.append("</g>")
        else:
            ep = card["epic"]
            cid = ep["id"]
            if ep.get("kind") == "workstream":
                if ep.get("number") is not None:
                    coord = f'Workstream · #{ep["number"]}'
                elif ep.get("child_issues"):
                    coord = f'Workstream · {len(ep["child_issues"])} issues'
                else:
                    coord = "Workstream"
            elif ep.get("number") is not None:
                coord = f'Epic #{ep["number"]}'
            else:
                coord = ep["id"].replace("-", " ").title()
            astate = (ep.get("approval_state") or "").upper()
            track_name = lane_names.get(ep["track_id"], ep["track_id"])
            state_txt = f' {astate.capitalize()}.' if astate in ("APPROVED", "PROPOSED") else ""
            label = (
                f'{coord}, Layer {ep["layer"]}, Track {track_name}: {ep["title"]}.{state_txt} '
                f'Press Enter to view details.'
            )
            out.append(
                f'<g class="map-card" role="button" tabindex="0" aria-expanded="false" aria-controls="detail-panel" '
                f'data-card-id="{_esc(cid)}" data-accent="{_esc(accent)}" '
                f'aria-label="{_esc(label)}">'
            )
            if embedded:
                out.append(
                    f'<rect class="card-focus" aria-hidden="true" opacity="0" x="{cx - 4}" y="{cy - 4}" width="{cw + 8}" height="{ch + 8}" '
                    f'rx="{br + 4}" fill="none" stroke="{colors["text"]}" stroke-width="3"/>'
                )
            out.append(
                f'<rect class="card-bg" x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="{br}" '
                f'fill="{colors["boxFill"]}" stroke="{accent}" stroke-width="{bw}"/>'
            )
            out.append(
                f'<text class="card-coord" x="{cx + 12}" y="{cy + 23}" font-size="12.5" '
                f'font-weight="800" fill="{accent}">{_esc(coord)}</text>'
            )
            if show_pills and astate in ("APPROVED", "PROPOSED"):
                badge = colors["badges"].get(astate)
                if badge:
                    out.append(_pill_svg(cx + cw - 10, cy + 10, astate, badge, cls=f"card-pill pill-{astate.lower()}"))
            for i, line in enumerate(card["title_lines"]):
                out.append(
                    f'<text class="card-title" x="{cx + 12}" y="{cy + 44 + i * 16}" font-size="12.5" '
                    f'font-weight="600" fill="{colors["text"]}">{_esc(line)}</text>'
                )
            out.append("</g>")
    out.append("</g>")

    if contract_parts:
        out.extend(contract_parts)
    out.append("</svg>")
    return "\n".join(out)
