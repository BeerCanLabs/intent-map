"""Deterministic SVG renderer for Epic Maps and Initiative Maps."""
from __future__ import annotations

from html import escape
from core.classify import (
    NO_PAUSE_NOTE, SYSTEM, SYSTEM_DEFINITION, USER_FACING, USER_FACING_DEFINITION,
    demo_execution, execution_label, normalize_execution,
)
from render.layout import (
    FOOTER_H,
    compute_epic_layout, compute_initiative_layout, approx_text_w, wrap_text, lane_color_map, PILL_H,
    map_heading, SUB_LINE_H, SUB_FONT_SIZE, intent_text_x, intent_block_height,
    human_steps_of, human_step_counts, stoppage_summary_text, skipped_acceptance_count, is_skipped_acceptance, STOP_GATE_FONT, IF_MARKER_FONT, STOP_ICON_W,
    all_decisions_of, decision_counts, decisions_summary_text, upfront_counts, upfront_summary_text, UPFRONT_PAD_X, UPFRONT_PAD_TOP, UPFRONT_HEAD_H, UPFRONT_PILL_W,
    UPFRONT_PILL_H, UPFRONT_Q_FONT, UPFRONT_Q_LINE_H, UPFRONT_SMALL_FONT, UPFRONT_SMALL_LINE_H, UPFRONT_CHIP_H,
    UPFRONT_ROW_PAD_Y, UPFRONT_STATUS_W, UPFRONT_COLHEAD_H, DTAG_H, DTAG_FONT, dtag_width,
    INTENT_BLOCK_TOP, INTENT_PAD_TOP, INTENT_EYEBROW_H, INTENT_ACCENT_W,
    completion_tracking_active, demo_is_completed, completion_counts, completion_summary_text,
    demo_progress, demo_sign_off, progress_counts, progress_summary_parts,
    format_iso_date, format_sign_off_summary, waiting_demos_of,
    DONE_CHECK_D, DONE_CHECK_INSET,
)
from render.header import MAP_TITLE_LINE_H, header_layout
from render.theme import resolve_theme
from core.outputs import OUTPUT_KIND_LABELS, resolve_output_link
from core.version import version_footer_text
from core.handoff import (
    cold_read_of, cold_read_rows, cold_read_summary, contract_has_detail, defined_terms_of, demo_labels,
    edge_cases_of, is_marked, schema_format_of, schema_text,
)
from core.validate import is_safe_link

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


_EXEC_ICONS = {
    USER_FACING: ("eye", '<path d="M 0.6 5.5 C 1.9 3.2 3.6 2.1 5.5 2.1 C 7.4 2.1 9.1 3.2 10.4 5.5 C 9.1 7.8 7.4 8.9 5.5 8.9 C 3.6 8.9 1.9 7.8 0.6 5.5 Z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/><circle cx="5.5" cy="5.5" r="1.6" fill="currentColor"/>'),
    SYSTEM: ("gear", '<circle cx="5.5" cy="5.5" r="4.1" fill="none" stroke="currentColor" stroke-width="1.9" stroke-dasharray="1.6 1.62"/><circle cx="5.5" cy="5.5" r="3.0" fill="none" stroke="currentColor" stroke-width="1.3"/><circle cx="5.5" cy="5.5" r="0.9" fill="currentColor"/>'),
}


def _exec_of(demo: dict) -> str:
    return normalize_execution(demo.get("execution")) or demo_execution(demo.get("actions"))[0]


def _icon_svg(kind: str, x: float, y: float, color_cls: str = "pill-icon") -> str:
    """Small geometric icon for classification badges (eye, gear) and status badges (check, dot)."""
    if kind in _EXEC_ICONS:
        name, body = _EXEC_ICONS[kind]
        return (
            f'<g class="{color_cls}" data-icon="{name}" aria-hidden="true" '
            f'transform="translate({x:.2f} {y:.2f})">{body}</g>'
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
    label = execution_label(label) or label
    text_w = approx_text_w(label, font_size=PILL_FONT, bold=True)
    return max(58, int(round(text_w + 7 + ICON_BOX + 4 + 8)))


def _pill_svg(x_right: float, y: float, label: str, badge: dict, cls: str = "") -> str:
    """Render a neutral, high-contrast execution pill with a geometric icon, right-aligned at x_right."""
    w = _pill_width(label)
    shown = execution_label(label) or label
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
        f'font-weight="700" letter-spacing="0.3" fill="{ink}">{_esc(shown)}</text>'
    )
    parts.append("</g>")
    return "".join(parts)


def _render_kind_legend(theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Plain-language key for the two demo labels, drawn as part of the map itself."""
    colors = theme["colors"]
    badge = neutral_badge(colors)
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 12
    font = 12.0
    line_h = 16
    rows = ((USER_FACING, USER_FACING_DEFINITION), (SYSTEM, SYSTEM_DEFINITION))
    pill_w = max(_pill_width(k) for k, _ in rows)
    inner = bw - 2 * pad
    side_by_side = all(pill_w + 8 + approx_text_w(t, font) <= inner / 2 - 12 for _, t in rows)
    body: list[str] = []
    y = start_y + pad
    if side_by_side:
        for i, (k, t) in enumerate(rows):
            x0 = bx + pad + i * (inner / 2)
            body.append(_pill_svg(x0 + _pill_width(k), y, k, badge, cls="kind-legend-pill"))
            body.append(
                f'<text class="kind-legend-text" x="{x0 + _pill_width(k) + 8:.1f}" y="{y + 13:.1f}" font-size="{font}" '
                f'fill="{colors["text"]}">{_esc(t)}</text>'
            )
        y += PILL_H + 8
    else:
        for k, t in rows:
            body.append(_pill_svg(bx + pad + _pill_width(k), y, k, badge, cls="kind-legend-pill"))
            lines = wrap_text(t, max(120.0, inner - pill_w - 8), font_size=font, max_lines=6)
            for j, ln in enumerate(lines):
                body.append(
                    f'<text class="kind-legend-text" x="{bx + pad + pill_w + 8:.1f}" y="{y + 13 + j * line_h:.1f}" '
                    f'font-size="{font}" fill="{colors["text"]}">{_esc(ln)}</text>'
                )
            y += max(PILL_H, len(lines) * line_h + 2) + 8
    note = wrap_text(NO_PAUSE_NOTE, inner, font_size=font, max_lines=6)
    for ln in note:
        body.append(
            f'<text class="kind-legend-note" x="{bx + pad:.1f}" y="{y + 12:.1f}" font-size="{font}" '
            f'fill="{colors["textMuted"]}">{_esc(ln)}</text>'
        )
        y += line_h
    h = int(round(y + pad - start_y))
    label = f"User-facing: {USER_FACING_DEFINITION} System: {SYSTEM_DEFINITION} {NO_PAUSE_NOTE}"
    head = [
        f'<g class="kind-legend" role="note" aria-label="{_esc(label)}">',
        f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{h}" rx="10" fill="{colors["surface"]}" '
        f'stroke="{colors["panelBorder"]}" stroke-width="1"/>',
    ]
    return head + body + ["</g>"], h


def _wrap_all(text: object, max_w: float, font_size: float = 11.0, bold: bool = False) -> list[str]:
    """Wrap without truncating, keeping paragraph breaks."""
    out: list[str] = []
    for para in str(text or "").split("\n"):
        if para.strip():
            out.extend(wrap_text(para, max_w, font_size=font_size, bold=bold, max_lines=10_000, split_long=True))
    return out or [""]


def _mono_lines(text: str, max_w: float, font_size: float = 10.5) -> list[str]:
    """Split preformatted text into lines that fit, preserving indentation and never dropping text."""
    cols = max(20, int(max_w / (font_size * 0.62)))
    out: list[str] = []
    for raw in text.split("\n"):
        line = raw.expandtabs(4).rstrip()
        if len(line) <= cols:
            out.append(line)
            continue
        indent = len(line) - len(line.lstrip(" "))
        cont = " " * min(indent + 2, cols // 3)
        rest = line
        while len(rest) > cols:
            cut = rest.rfind(" ", len(cont) + 1, cols + 1)
            if cut <= len(cont):
                cut = cols
            out.append(rest[:cut])
            rest = cont + rest[cut:].lstrip(" ")
        out.append(rest)
    return out


def _render_svg_table(cls: str, title: str, intro: str, cols: list[tuple[str, float]], rows: list[list[list[tuple[str, str]]]],
                      theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """A titled table below the map. Each cell is a list of (text, style) with style bold|plain|muted."""
    colors = theme["colors"]
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 16
    inner_w = bw - 2 * pad
    total = sum(f for _, f in cols)
    widths = [inner_w * f / total for _, f in cols]
    xs = [bx + pad]
    for cw in widths[:-1]:
        xs.append(xs[-1] + cw)
    intro_lines = _wrap_all(intro, inner_w, 11.0)
    styles = {"bold": (11.0, "700", colors["text"], True), "plain": (11.0, "400", colors["text"], False),
              "muted": (10.5, "400", colors["textMuted"], False)}
    laid = []
    for row in rows:
        cells = []
        for ci, cell in enumerate(row):
            lines = []
            for text, style in cell:
                fs, _w, _c, bold = styles[style]
                for ln in _wrap_all(text, widths[ci] - 16, fs, bold):
                    lines.append((ln, style))
            cells.append(lines)
        rh = max(32, max(len(c) for c in cells) * 15 + 16)
        laid.append((cells, rh))
    head_h = 34 + len(intro_lines) * 15 + 4
    hy = start_y + head_h + (22 if rows else -4)
    total_h = (hy - start_y) + (10 + sum(r[1] for r in laid) if rows else 0) + 12
    parts = [f'<g class="{cls}" role="region" aria-label="{_esc(title)}">',
             f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{total_h}" rx="12" '
             f'fill="{colors["surface"]}" stroke="{colors["panelBorder"]}" stroke-width="1"/>',
             f'<text x="{bx + pad}" y="{start_y + 26}" font-size="14" font-weight="800" fill="{colors["text"]}">{_esc(title)}</text>']
    for i, ln in enumerate(intro_lines):
        parts.append(f'<text x="{bx + pad}" y="{start_y + 44 + i * 15}" font-size="11" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
    if rows:
        for x, (label, _) in zip(xs, cols):
            parts.append(f'<text x="{x:.1f}" y="{hy}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">{_esc(label)}</text>')
        parts.append(f'<line x1="{bx + pad}" y1="{hy + 8}" x2="{bx + bw - pad}" y2="{hy + 8}" stroke="{colors["panelBorder"]}" stroke-width="1"/>')
        ry = hy + 10
        for idx, (cells, rh) in enumerate(laid):
            if idx:
                parts.append(f'<line x1="{bx + pad}" y1="{ry}" x2="{bx + bw - pad}" y2="{ry}" stroke="{colors["panelBorder"]}" stroke-opacity="0.55" stroke-width="1"/>')
            for x, lines in zip(xs, cells):
                for i, (ln, style) in enumerate(lines):
                    fs, fw, fc, _b = styles[style]
                    parts.append(f'<text x="{x:.1f}" y="{ry + 18 + i * 15}" font-size="{fs:g}" font-weight="{fw}" fill="{fc}">{_esc(ln)}</text>')
            ry += rh
    parts.append("</g>")
    return parts, total_h


def _render_svg_defined_terms(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    terms = defined_terms_of(doc)
    if not terms:
        return [], 0
    rows = [[[(t.get("term", ""), "bold")], [(t.get("definition", ""), "plain")]] for t in terms]
    return _render_svg_table("defined-terms-svg", "Defined terms", "What these terms mean everywhere in this map.",
                             [("TERM", 0.24), ("DEFINITION", 0.76)], rows, theme, width, start_y)


def _render_svg_edge_cases(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    cases = edge_cases_of(doc)
    if not cases:
        return [], 0
    labels = demo_labels(doc)
    rows = []
    for e in cases:
        ap = e.get("applies_to") or []
        where = ", ".join(labels.get(a, str(a)) for a in ap) if ap else "Whole map"
        rows.append([[(e.get("case", ""), "bold")], [(e.get("expected", ""), "plain")], [(where, "bold" if ap else "muted")]])
    return _render_svg_table("edge-cases-svg", "Edge cases", "Boundaries, exclusions and partial matches, and what should happen.",
                             [("CASE", 0.34), ("EXPECTED BEHAVIOR", 0.48), ("APPLIES TO", 0.18)], rows, theme, width, start_y)


def _render_svg_cold_read(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    cr = cold_read_of(doc)
    if cr is None:
        return [], 0
    rows = []
    for r in cold_read_rows(doc):
        res = [(r["status"], "bold")] + ([(r["resolution"], "plain")] if r["resolution"] else [])
        rows.append([[(r["where"], "bold")], [(r["question"], "plain")], res])
    intro = cold_read_summary(doc, format_iso_date(cr.get("at")))
    return _render_svg_table("cold-read-svg", "Cold-read check", intro,
                             [("WHERE", 0.16), ("WHAT A FRESH READER WOULD GUESS", 0.42), ("RESOLUTION", 0.42)],
                             rows, theme, width, start_y)


def _contract_detail_layout(item: dict, inner_w: float, marked: bool) -> dict | None:
    """Full-width detail block under a Shared Contract row: notes, link and the full schema."""
    if not (contract_has_detail(item) or (marked and item.get("notes"))):
        return None
    notes = _wrap_all("Notes: " + str(item["notes"]), inner_w - 8, 10.5) if item.get("notes") else []
    url = str(item.get("schema_url") or "")
    link = _mono_lines("Schema link: " + url, inner_w - 8) if url else []
    code = _mono_lines(schema_text(item.get("schema")), inner_w - 24) if "schema" in item else []
    h = 4 + len(notes) * 15 + len(link) * 15
    if code:
        h += 20 + len(code) * 14 + 16
    return {"notes": notes, "url": url, "link": link, "code": code, "h": h + 10}


def _render_contract_detail(item: dict, det: dict, x: float, y: float, inner_w: float, theme: dict) -> list[str]:
    colors = theme["colors"]
    mono = theme["typography"]["monoFamily"]
    parts = ['<g class="contract-detail-svg">']
    cy = y + 12
    for ln in det["notes"]:
        parts.append(f'<text x="{x}" y="{cy}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
        cy += 15
    if det["link"]:
        link_parts = []
        for ln in det["link"]:
            link_parts.append(f'<text x="{x}" y="{cy}" font-size="10.5" font-family="{mono}" fill="{colors["text"]}" '
                              f'text-decoration="underline" xml:space="preserve">{_esc(ln)}</text>')
            cy += 15
        inner = "".join(link_parts)
        if is_safe_link(det["url"]):
            parts.append(f'<a class="contract-schema-link" href="{_esc(det["url"])}">{inner}</a>')
        else:
            parts.append(inner)
    if det["code"]:
        parts.append(f'<text x="{x}" y="{cy + 4}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">'
                     f'FULL SCHEMA ({_esc(schema_format_of(item).upper())})</text>')
        top = cy + 12
        bh = len(det["code"]) * 14 + 16
        parts.append(f'<rect x="{x}" y="{top}" width="{inner_w}" height="{bh}" rx="8" fill="{colors["codeBg"]}" '
                     f'stroke="{colors["panelBorder"]}" stroke-width="1"/>')
        parts.append(f'<g class="contract-schema-svg" font-family="{mono}" font-size="10.5" fill="{colors["text"]}">')
        for i, ln in enumerate(det["code"]):
            if ln:
                parts.append(f'<text x="{x + 12}" y="{top + 20 + i * 14}" xml:space="preserve">{_esc(ln)}</text>')
        parts.append("</g>")
    parts.append("</g>")
    return parts


def _svg_table_min_width(doc: dict) -> int:
    """Narrowest canvas on which every table below the map fits its columns."""
    need = 0
    frame = 2 * MARGIN_X_SVG + 32
    if waiting_demos_of(doc):
        need = max(need, 160 + 150 + 110 + 220 + frame)
    if all_decisions_of(doc):
        need = max(need, 72 + 86 + 145 + 175 + 92 + 96 + 220 + frame)
    demos = [d for d in doc.get("demos") or [] if isinstance(d, dict)]
    steps = [h for d in demos for h in human_steps_of(d)]
    if steps:
        when = 130
        if any(is_skipped_acceptance(h) for h in steps):
            when = max(when, int(approx_text_w("Skipped · risk acknowledged", 9.0, bold=True) + 14 + 16))
        need = max(need, 150 + 120 + when + 120 + 220 + frame)
    items = [i for i in doc.get("shared_contract") or [] if isinstance(i, dict)]
    if items:
        need = max(need, 140 + 135 + 110 + 165 + 180 + frame)
        chips = [str(c) for i in items for c in (i.get("consumers") or [])]
        chip_w = max([max(54, int(round(approx_text_w(c, font_size=10.5, bold=True) + 22))) for c in chips] or [0])
        if chip_w > 165:
            # Grow until the consumers column holds its widest chip.
            w = need
            while w < 4000:
                inner = w - frame
                used = (max(140, int(inner * 0.19)) + max(135, int(inner * 0.16)) + max(110, int(inner * 0.12)))
                cons = max(165, int(inner * 0.19))
                val = max(180, inner - used - cons)
                if inner - used - val >= chip_w:
                    break
                w += 10
            need = max(need, w)
    if items and (is_marked(doc) or any(contract_has_detail(i) for i in items)):
        hw = lambda sid: max(54, int(round(len(str(sid)) * 6.5 + 26)))
        own = max(110, max(hw(i.get("owner_slice", "")) for i in items) + 14)
        con = max(165, max([hw(c) for i in items for c in i.get("consumers") or []] or [0]) + 6)
        need = max(need, int((own + con + 180) / 0.73) + frame)
    if defined_terms_of(doc) or edge_cases_of(doc) or cold_read_of(doc) is not None:
        need = max(need, 800)
    return need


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
    handoff_layout = is_marked(doc) or any(contract_has_detail(i) for i in items)
    if handoff_layout:
        def _hw(sid: object) -> int:
            return max(54, int(round(len(str(sid)) * 6.5 + 26)))
        c_owner = max(c_owner, max(_hw(i.get("owner_slice", "")) for i in items) + 14)
        c_cons = max(c_cons, max([_hw(c) for i in items for c in i.get("consumers") or []] or [0]) + 6)
        c_name = min(c_name, max(140, int(inner_w * 0.16)))
        c_kind = max(90, int(inner_w * 0.11))
    c_val = max(180, inner_w - c_name - c_kind - c_owner - c_cons)
    xs = [bx + pad, bx + pad + c_name, bx + pad + c_name + c_kind, bx + pad + c_name + c_kind + c_val, bx + pad + c_name + c_kind + c_val + c_owner]

    marked = is_marked(doc)
    row_layouts = []
    details = []
    for item in items:
        name_lines = wrap_text(item.get("name", ""), c_name - 12, font_size=11.0, bold=True, max_lines=3)
        kind_lines = wrap_text(item.get("kind", ""), c_kind - 12, font_size=11.0, bold=False, max_lines=3)
        val_txt = item.get("value_or_signature") or item.get("value") or ""
        val_lines = wrap_text(val_txt, c_val - 12, font_size=11.0, bold=False, max_lines=4)
        cons = item.get("consumers") or []
        n_lines = max(len(name_lines), len(kind_lines), len(val_lines), max(1, (len(cons) + 1) // 2))
        rh = max(30, n_lines * 16 + 14)
        det = _contract_detail_layout(item, inner_w, marked)
        if handoff_layout:
            name_lines = _mono_lines(str(item.get("name", "")), c_name - 12, 11.0)
            kind_lines = _wrap_all(item.get("kind", ""), c_kind - 12)
            val_lines = _mono_lines(str(val_txt), c_val - 12, 11.0)
            n_lines = max(len(name_lines), len(kind_lines), len(val_lines), max(1, len(cons)))
            cx_t, rows_t = xs[4], 1
            for cid in cons:
                adv_t = _hw(cid) + 5
                if cx_t + adv_t > bx + bw - pad + 2 and cx_t > xs[4]:
                    cx_t, rows_t = xs[4], rows_t + 1
                cx_t += adv_t
            rh = max(30, n_lines * 15 + 14, rows_t * 22 + 12)
        details.append(det)
        row_layouts.append((item, name_lines, kind_lines, val_lines, rh))

    header_h = 34 + 24
    total_h = header_h + sum(r[4] for r in row_layouts) + sum(d["h"] for d in details if d) + 14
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
        cw = _hw(sid) if handoff_layout else max(54, int(round(tw + 22)))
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
        if details[idx]:
            parts.extend(_render_contract_detail(item, details[idx], bx + pad, ry, inner_w, theme))
            ry += details[idx]["h"]

    parts.append("</g>")
    return parts, total_h



def _render_svg_intent(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Render the INTENT block below the visual map for standalone SVG output."""
    _title, sub_txt = map_heading(doc)
    if not sub_txt:
        return [], 0
    colors = theme["colors"]
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    max_w = max(240.0, width - intent_text_x() - MARGIN_X_SVG - 16)
    lines = wrap_text(sub_txt, max_w, font_size=SUB_FONT_SIZE, bold=False, max_lines=50)
    lines = [l for l in lines if l] or [sub_txt]
    bh = intent_block_height(len(lines))
    by = start_y
    tx = intent_text_x()
    parts: list[str] = [
        '<g class="intent-block" role="note" aria-label="Intent">',
        f'<rect class="intent-bg" x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="10" fill="{colors["surfaceSubtle"]}"/>',
        f'<rect class="intent-accent" x="{bx}" y="{by}" width="{INTENT_ACCENT_W + 6}" height="{bh}" rx="3" fill="{colors["text"]}"/>',
        f'<rect class="intent-bg-cover" x="{bx + INTENT_ACCENT_W}" y="{by}" width="8" height="{bh}" fill="{colors["surfaceSubtle"]}"/>',
        f'<text class="intent-eyebrow" x="{tx:.1f}" y="{by + INTENT_PAD_TOP + 10:.1f}" font-size="10" font-weight="800" letter-spacing="1.6" fill="{colors["text"]}">INTENT</text>',
    ]
    base = by + INTENT_PAD_TOP + INTENT_EYEBROW_H + SUB_FONT_SIZE
    for i, line in enumerate(lines):
        parts.append(
            f'<text class="map-subtitle" x="{tx:.1f}" y="{base + i * SUB_LINE_H:.1f}" '
            f'font-size="{SUB_FONT_SIZE}" font-weight="600" fill="{colors["text"]}">{_esc(line)}</text>'
        )
    parts.append("</g>")
    return parts, bh


def _render_svg_waiting(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Render the Waiting list below Intent and above Decisions in standalone SVG output."""
    rows = waiting_demos_of(doc)
    if not rows:
        return [], 0
    colors = theme["colors"]
    wpal = progress_palette(colors)["waiting"]
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 16
    inner_w = bw - 2 * pad
    c_demo = max(160, int(inner_w * 0.22))
    c_on = max(150, int(inner_w * 0.20))
    c_since = max(110, int(inner_w * 0.14))
    c_reason = max(220, inner_w - c_demo - c_on - c_since)
    xs = [bx + pad]
    for c in (c_demo, c_on, c_reason):
        xs.append(xs[-1] + c)

    laid = []
    for d, prog in rows:
        demo_lines = wrap_text(f"Demo {d.get('demo')}", c_demo - 12, font_size=11.0, bold=True, max_lines=1)
        name_lines = wrap_text(str(d.get("name", "")), c_demo - 12, font_size=10.5, bold=False, max_lines=3)
        on_lines = wrap_text(str(prog.get("waiting_on", "")), c_on - 12, font_size=11.0, bold=True, max_lines=3)
        reason_lines = wrap_text(str(prog.get("reason", "")), c_reason - 16, font_size=11.0, bold=False, max_lines=5)
        since_txt = format_iso_date(prog.get("since")) if prog.get("since") else "\u2014"
        since_lines = wrap_text(since_txt, c_since - 8, font_size=10.5, bold=False, max_lines=2)
        left_h = (len(demo_lines) + len(name_lines)) * 15
        rh = max(34, max(left_h, len(on_lines) * 15, len(reason_lines) * 15, len(since_lines) * 15) + 16)
        laid.append((d, prog, demo_lines, name_lines, on_lines, reason_lines, since_lines, rh))

    header_h = 34 + 18 + 24
    total_h = header_h + sum(r[7] for r in laid) + 14
    parts: list[str] = ['<g class="waiting-section-svg" aria-label="Waiting">']
    parts.append(
        f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{total_h}" rx="12" '
        f'fill="{colors["surface"]}" stroke="{wpal["fill"]}" stroke-width="1.3"/>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 26}" font-size="14" font-weight="800" fill="{colors["text"]}">Waiting</text>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 44}" font-size="11" fill="{colors["textMuted"]}">'
        'Demos blocked on someone or something outside this map. Longest waiting first.</text>'
    )
    hy = start_y + 66
    for hx, hlabel in zip(xs, ("DEMO", "WAITING ON", "REASON", "SINCE")):
        parts.append(
            f'<text x="{hx}" y="{hy}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">{hlabel}</text>'
        )
    parts.append(
        f'<line x1="{bx + pad}" y1="{hy + 8}" x2="{bx + bw - pad}" y2="{hy + 8}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    ry = hy + 10
    for idx, (d, prog, demo_lines, name_lines, on_lines, reason_lines, since_lines, rh) in enumerate(laid):
        if idx > 0:
            parts.append(
                f'<line x1="{bx + pad}" y1="{ry}" x2="{bx + bw - pad}" y2="{ry}" stroke="{colors["panelBorder"]}" stroke-opacity="0.55" stroke-width="1"/>'
            )
        yy = ry + 18
        for ln in demo_lines:
            parts.append(f'<text x="{xs[0]}" y="{yy}" font-size="11" font-weight="700" fill="{colors["text"]}">{_esc(ln)}</text>')
            yy += 15
        for ln in name_lines:
            parts.append(f'<text x="{xs[0]}" y="{yy}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
            yy += 15
        for i, ln in enumerate(on_lines):
            parts.append(f'<text x="{xs[1]}" y="{ry + 18 + i * 15}" font-size="11" font-weight="700" fill="{wpal["fill"]}">{_esc(ln)}</text>')
        for i, ln in enumerate(reason_lines):
            parts.append(f'<text x="{xs[2]}" y="{ry + 18 + i * 15}" font-size="11" fill="{colors["text"]}">{_esc(ln)}</text>')
        for i, ln in enumerate(since_lines):
            parts.append(f'<text x="{xs[3]}" y="{ry + 18 + i * 15}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
        ry += rh
    parts.append("</g>")
    return parts, total_h


def _render_svg_decisions(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Render the unified Decisions table below Intent for standalone SVG output."""
    items = all_decisions_of(doc)
    if not items:
        return [], 0
    colors = theme["colors"]
    pal = _upfront_palette(colors)
    stop = _stop_palette(colors)
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 16
    inner_w = bw - 2 * pad
    c_id = 72
    c_status = 86
    c_deps = max(145, int(inner_w * 0.16))
    c_input = max(175, int(inner_w * 0.20))
    c_applies = max(92, int(inner_w * 0.09))
    c_owner = max(96, int(inner_w * 0.10))
    c_dec = max(220, inner_w - c_id - c_status - c_deps - c_input - c_applies - c_owner)
    xs = [bx + pad]
    for c in (c_id, c_status, c_dec, c_deps, c_input, c_applies):
        xs.append(xs[-1] + c)

    open_upfront = sum(1 for r in items if r["scope"] == "upfront" and r["status"] == "open")
    if open_upfront:
        subtitle = "Upfront decisions have no inline dependencies and must be answered before approving this map."
    else:
        subtitle = "All plan-level and in-line decisions, with their dependencies and expected inputs."

    laid = []
    for r in items:
        q_lines = wrap_text(r["title"], c_dec - 14, font_size=11.0, bold=True, max_lines=6)
        det_lines = wrap_text(r["detail"], c_dec - 14, font_size=10.0, bold=False, max_lines=5) if r["detail"] else []
        ans_lines = wrap_text("Answer: " + r["answer"], c_dec - 14, font_size=10.0, bold=True, max_lines=4) if r["answer"] else []
        dep_lines = wrap_text(r["dependencies_text"], c_deps - 12, font_size=10.5, bold=False, max_lines=5)
        inp_txt = r["expected_input"] or "—"
        inp_lines = wrap_text(inp_txt, c_input - 12, font_size=10.5, bold=False, max_lines=6)
        app_txt = ", ".join(lbl for _, lbl in r["applies"]) if r["applies"] else "Whole map"
        app_lines = wrap_text(app_txt, c_applies - 10, font_size=10.5, bold=True, max_lines=4)
        own_lines = wrap_text(r["owner"] or "—", c_owner - 10, font_size=10.5, bold=False, max_lines=3)
        dec_h = len(q_lines) * 15 + len(det_lines) * 14 + (len(ans_lines) * 14 + 3 if ans_lines else 0)
        rh = max(36, max(dec_h, len(dep_lines) * 14, len(inp_lines) * 14, len(app_lines) * 14, len(own_lines) * 14) + 18)
        laid.append((r, q_lines, det_lines, ans_lines, dep_lines, inp_lines, app_lines, own_lines, rh))

    header_h = 34 + 18 + 24
    total_h = header_h + sum(x[8] for x in laid) + 14
    border = pal["panel_border"] if open_upfront else colors["panelBorder"]
    parts: list[str] = ['<g class="decisions-svg" id="decisions" role="region" aria-label="Decisions">']
    parts.append(
        f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{total_h}" rx="12" '
        f'fill="{colors["surface"]}" stroke="{border}" stroke-width="{1.4 if open_upfront else 1}"/>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 26}" font-size="14" font-weight="800" fill="{colors["text"]}">Decisions</text>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 44}" font-size="11" fill="{colors["textMuted"]}">{_esc(subtitle)}</text>'
    )
    hy = start_y + 66
    for hx, hlabel in zip(xs, ("#", "STATUS", "DECISION", "DEPENDENCIES", "EXPECTED INPUT", "APPLIES TO", "OWNER")):
        parts.append(
            f'<text x="{hx}" y="{hy}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">{hlabel}</text>'
        )
    parts.append(
        f'<line x1="{bx + pad}" y1="{hy + 7}" x2="{bx + bw - pad}" y2="{hy + 7}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    ry = hy + 12
    for idx_r, (r, q_lines, det_lines, ans_lines, dep_lines, inp_lines, app_lines, own_lines, rh) in enumerate(laid):
        if idx_r > 0:
            parts.append(
                f'<line x1="{bx + pad}" y1="{ry - 4}" x2="{bx + bw - pad}" y2="{ry - 4}" stroke="{colors["panelBorder"]}" stroke-width="0.8"/>'
            )
        py = ry + 2
        if r["scope"] == "upfront":
            answered = r["status"] == "answered"
            cw = max(28.0, approx_text_w(r["code"], 10.0, bold=True) + 14)
            parts.append(
                f'<rect x="{xs[0]}" y="{py}" width="{cw:.1f}" height="20" rx="5" '
                + (f'fill="{pal["done_fill"]}" stroke="{pal["done_border"]}" stroke-width="1.2"/>' if answered
                   else f'fill="{colors["surface"]}" stroke="{stop["if_stroke"]}" stroke-width="1.2" stroke-dasharray="3 2"/>')
                + f'<text x="{xs[0] + cw / 2:.1f}" y="{py + 13.5}" text-anchor="middle" font-size="10" font-weight="800" '
                f'fill="{pal["done_ink"] if answered else stop["if_ink"]}">{_esc(r["code"])}</text>'
            )
            st_lbl = "ANSWERED" if answered else "OPEN"
            st_w = 68.0
            parts.append(
                f'<rect x="{xs[1]}" y="{py}" width="{st_w}" height="20" rx="10" '
                f'fill="{pal["done_fill"] if answered else pal["open_fill"]}" '
                f'stroke="{pal["done_border"] if answered else pal["open_border"]}" stroke-width="1.1"/>'
                f'<text x="{xs[1] + st_w / 2:.1f}" y="{py + 13.5}" text-anchor="middle" font-size="9" font-weight="800" '
                f'fill="{pal["done_ink"] if answered else pal["open_ink"]}">{st_lbl}</text>'
            )
        else:
            is_hard = r["when"] == "before"
            tag_lbl = "HARD STOP" if is_hard else "IF NEEDED"
            tw = max(58.0, approx_text_w(tag_lbl, 8.5, bold=True) + 10)
            parts.append(
                f'<rect x="{xs[0]}" y="{py}" width="{tw:.1f}" height="20" rx="5" '
                + (f'fill="{stop["fill"]}" stroke="{stop["border"]}" stroke-width="1.2"/>' if is_hard
                   else f'fill="{colors["surface"]}" stroke="{stop["if_stroke"]}" stroke-width="1.2" stroke-dasharray="3 2"/>')
                + f'<text x="{xs[0] + tw / 2:.1f}" y="{py + 13.5}" text-anchor="middle" font-size="8.5" font-weight="800" '
                f'fill="{stop["ink"] if is_hard else stop["if_ink"]}">{tag_lbl}</text>'
            )
            parts.append(
                f'<text x="{xs[1]}" y="{py + 14}" font-size="10.5" font-weight="700" fill="{colors["textMuted"]}">In-line</text>'
            )
        dy = ry + 14
        for ql in q_lines:
            parts.append(f'<text x="{xs[2]}" y="{dy}" font-size="11" font-weight="700" fill="{colors["text"]}">{_esc(ql)}</text>')
            dy += 15
        for dl in det_lines:
            parts.append(f'<text x="{xs[2]}" y="{dy}" font-size="10" fill="{colors["textMuted"]}">{_esc(dl)}</text>')
            dy += 14
        if ans_lines:
            dy += 2
            for al in ans_lines:
                parts.append(f'<text x="{xs[2]}" y="{dy}" font-size="10" font-weight="700" fill="{pal["answer_ink"]}">{_esc(al)}</text>')
                dy += 14
        for i, dl in enumerate(dep_lines):
            parts.append(f'<text x="{xs[3]}" y="{ry + 14 + i * 14}" font-size="10.5" fill="{colors["text"]}">{_esc(dl)}</text>')
        for i, il in enumerate(inp_lines):
            parts.append(f'<text x="{xs[4]}" y="{ry + 14 + i * 14}" font-size="10.5" fill="{colors["text"]}">{_esc(il)}</text>')
        for i, al in enumerate(app_lines):
            parts.append(f'<text x="{xs[5]}" y="{ry + 14 + i * 14}" font-size="10.5" font-weight="700" fill="{colors["text"]}">{_esc(al)}</text>')
        for i, ol in enumerate(own_lines):
            parts.append(f'<text x="{xs[6]}" y="{ry + 14 + i * 14}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ol)}</text>')
        ry += rh
    parts.append("</g>")
    return parts, total_h

def _render_svg_human_steps(doc: dict, theme: dict, width: int, start_y: int) -> tuple[list[str], int]:
    """Render a compact Human Gates & Actions table for standalone SVG output."""
    rows: list[tuple[dict, dict]] = []
    demos = [d for d in doc.get("demos") or [] if isinstance(d, dict)]
    for d in sorted(demos, key=lambda d: d.get("demo") or 0):
        for h in human_steps_of(d):
            rows.append((d, h))
    if not rows:
        return [], 0
    colors = theme["colors"]
    kind_labels = {"approval": "APPROVAL", "decision": "DECISION", "manual-action": "MANUAL ACTION", "acceptance": "ACCEPTANCE"}
    when_labels = {"before": "Hard stop \u00b7 Before", "if-needed": "If needed"}
    bx = MARGIN_X_SVG
    bw = width - 2 * MARGIN_X_SVG
    pad = 16
    inner_w = bw - 2 * pad
    c_demo = max(150, int(inner_w * 0.18))
    c_kind = max(120, int(inner_w * 0.13))
    c_when = max(130, int(inner_w * 0.13))
    if any(is_skipped_acceptance(h) for d in demos for h in human_steps_of(d)):
        c_when = max(c_when, int(approx_text_w("Skipped · risk acknowledged", 9.0, bold=True) + 14 + 16))
    c_owner = max(120, int(inner_w * 0.14))
    c_need = max(220, inner_w - c_demo - c_kind - c_when - c_owner)
    xs = [bx + pad]
    for c in (c_demo, c_kind, c_when, c_need):
        xs.append(xs[-1] + c)

    laid = []
    for d, h in rows:
        demo_lines = wrap_text(f"Demo {d.get('demo')}", c_demo - 12, font_size=11.0, bold=True, max_lines=1)
        name_lines = wrap_text(str(d.get("name", "")), c_demo - 12, font_size=10.5, bold=False, max_lines=3)
        need_lines = wrap_text(str(h.get("summary", "")), c_need - 16, font_size=11.0, bold=False, max_lines=6)
        reason_lines = wrap_text(str(h["reason"]), c_need - 16, font_size=10.5, bold=False, max_lines=6) if h.get("reason") else []
        if is_skipped_acceptance(h) and h.get("risk_acknowledged"):
            reason_lines = reason_lines + wrap_text("Risk acknowledged: " + str(h["risk_acknowledged"]), c_need - 16, font_size=10.5, bold=False, max_lines=6)
        owner_lines = wrap_text(str(h.get("owner") or "\u2014"), c_owner - 12, font_size=11.0, bold=False, max_lines=3)
        left_h = (len(demo_lines) + len(name_lines)) * 15
        need_h = len(need_lines) * 15 + len(reason_lines) * 14
        rh = max(34, max(left_h, need_h, len(owner_lines) * 15) + 16)
        laid.append((d, h, demo_lines, name_lines, need_lines, reason_lines, owner_lines, rh))

    header_h = 34 + 18 + 24
    total_h = header_h + sum(r[7] for r in laid) + 14
    parts: list[str] = ['<g class="human-steps-svg" aria-label="Human Gates and Actions">']
    parts.append(
        f'<rect x="{bx}" y="{start_y}" width="{bw}" height="{total_h}" rx="12" '
        f'fill="{colors["surface"]}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 26}" font-size="14" font-weight="800" fill="{colors["text"]}">Human Gates &amp; Actions</text>'
    )
    parts.append(
        f'<text x="{bx + pad}" y="{start_y + 44}" font-size="11" fill="{colors["textMuted"]}">'
        'Approvals, decisions and manual steps that people handle around a demo. They do not change its classification.</text>'
    )
    hy = start_y + 66
    for hx, hlabel in zip(xs, ("DEMO", "KIND", "WHEN", "NEEDED", "OWNER")):
        parts.append(
            f'<text x="{hx}" y="{hy}" font-size="10" font-weight="700" letter-spacing="0.4" fill="{colors["textMuted"]}">{hlabel}</text>'
        )
    parts.append(
        f'<line x1="{bx + pad}" y1="{hy + 8}" x2="{bx + bw - pad}" y2="{hy + 8}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    ry = hy + 10
    for idx, (d, h, demo_lines, name_lines, need_lines, reason_lines, owner_lines, rh) in enumerate(laid):
        if idx > 0:
            parts.append(
                f'<line x1="{bx + pad}" y1="{ry}" x2="{bx + bw - pad}" y2="{ry}" stroke="{colors["panelBorder"]}" stroke-opacity="0.55" stroke-width="1"/>'
            )
        yy = ry + 18
        for ln in demo_lines:
            parts.append(f'<text x="{xs[0]}" y="{yy}" font-size="11" font-weight="700" fill="{colors["text"]}">{_esc(ln)}</text>')
            yy += 15
        for ln in name_lines:
            parts.append(f'<text x="{xs[0]}" y="{yy}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
            yy += 15
        k = str(h.get("kind", ""))
        klabel = kind_labels.get(k, k.upper())
        kw = approx_text_w(klabel, font_size=9.0, bold=True) + 14
        parts.append(
            f'<rect x="{xs[1]}" y="{ry + 7}" width="{kw:.1f}" height="16" rx="3.5" fill="{colors["surfaceSubtle"]}" '
            f'stroke="{colors["textMuted"]}" stroke-width="0.9" stroke-dasharray="2.5 1.8"/>'
            f'<text x="{xs[1] + kw / 2:.1f}" y="{ry + 18.3}" text-anchor="middle" font-size="9" font-weight="700" '
            f'letter-spacing="0.3" fill="{colors["text"]}">{_esc(klabel)}</text>'
        )
        wkey = str(h.get("when", ""))
        skipped = is_skipped_acceptance(h)
        wlabel = "Skipped · risk acknowledged" if skipped else when_labels.get(wkey, wkey)
        pal = _stop_palette(colors)
        ww = approx_text_w(wlabel, font_size=9.0, bold=True) + 14
        if skipped:
            parts.append(
                f'<rect class="hs-when-skipped" x="{xs[2]}" y="{ry + 7}" width="{ww:.1f}" height="16" rx="8" '
                f'fill="{colors["surfaceSubtle"]}" stroke="{colors["textMuted"]}" stroke-width="1.1"/>'
                f'<text x="{xs[2] + ww / 2:.1f}" y="{ry + 18.3}" text-anchor="middle" font-size="9" font-weight="700" '
                f'fill="{colors["text"]}">{_esc(wlabel)}</text>'
            )
        elif wkey == "before":
            parts.append(
                f'<rect class="hs-when-hard" x="{xs[2]}" y="{ry + 7}" width="{ww:.1f}" height="16" rx="4" '
                f'fill="{pal["fill"]}" stroke="{pal["border"]}" stroke-width="1.2"/>'
                f'<text x="{xs[2] + ww / 2:.1f}" y="{ry + 18.3}" text-anchor="middle" font-size="9" font-weight="800" '
                f'fill="{pal["ink"]}">{_esc(wlabel)}</text>'
            )
        else:
            parts.append(
                f'<rect class="hs-when-cond" x="{xs[2]}" y="{ry + 7}" width="{ww:.1f}" height="16" rx="8" '
                f'fill="{colors["surface"]}" stroke="{pal["if_stroke"]}" stroke-width="1.2" stroke-dasharray="3 2"/>'
                f'<text x="{xs[2] + ww / 2:.1f}" y="{ry + 18.3}" text-anchor="middle" font-size="9" font-weight="700" '
                f'fill="{pal["if_ink"]}">{_esc(wlabel)}</text>'
            )
        yy = ry + 18
        for ln in need_lines:
            parts.append(f'<text x="{xs[3]}" y="{yy}" font-size="11" fill="{colors["text"]}">{_esc(ln)}</text>')
            yy += 15
        for ln in reason_lines:
            parts.append(f'<text x="{xs[3]}" y="{yy - 1}" font-size="10.5" fill="{colors["textMuted"]}">{_esc(ln)}</text>')
            yy += 14
        for i, ln in enumerate(owner_lines):
            parts.append(f'<text x="{xs[4]}" y="{ry + 18 + i * 15}" font-size="11" fill="{colors["text"]}">{_esc(ln)}</text>')
        ry += rh
    parts.append("</g>")
    return parts, total_h


STOP_FILL = "#B45309"
STOP_BORDER = "#7C2D12"
STOP_INK = "#FFFFFF"
IF_INK_LIGHT = "#9A3412"


def _stop_palette(colors: dict) -> dict:
    dark = str(colors.get("background", "#ffffff")).lower() in ("#0d1117",) or _is_dark(colors.get("background", "#ffffff"))
    return {
        "fill": "#D97706" if dark else STOP_FILL,
        "border": "#FCD34D" if dark else STOP_BORDER,
        "ink": "#1C1917" if dark else STOP_INK,
        "if_ink": "#FBBF24" if dark else IF_INK_LIGHT,
        "if_stroke": "#F59E0B" if dark else STOP_FILL,
    }


def _is_dark(hex_color: str) -> bool:
    try:
        h = hex_color.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (ValueError, IndexError):
        return False
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 110


def _pause_icon(x: float, y: float, color: str) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="3" height="10" rx="0.8" fill="{color}"/>'
        f'<rect x="{x + 5:.1f}" y="{y:.1f}" width="3" height="10" rx="0.8" fill="{color}"/>'
    )


def _render_human_markers(layout: dict, theme: dict, embedded: bool) -> list[str]:
    colors = theme["colors"]
    pal = _stop_palette(colors)
    out: list[str] = []
    gates = layout.get("stop_gates") or []
    markers = layout.get("if_needed_markers") or []
    if gates:
        out.append('<g class="stop-gates" role="group" aria-label="Hard stops">')
        for g in gates:
            x, y, w, h = g["x"], g["y"], g["w"], g["h"]
            ay = g["arrow_y"]
            tid = _esc(g["target"])
            out.append(
                f'<g class="stop-gate human-marker" role="button" tabindex="0" data-card-id="{tid}" '
                f'data-gate-target="{tid}" data-placement="{_esc(g["placement"])}" aria-label="{_esc(g["title"].splitlines()[0])}">'
                f'<title>{_esc(g["title"])}</title>'
            )
            if g["placement"] == "start":
                out.append(
                    f'<line class="stop-gate-stub" x1="{g["stub_x"]:.1f}" y1="{ay:.1f}" x2="{x:.1f}" y2="{ay:.1f}" '
                    f'stroke="{colors["arrow"]}" stroke-width="1.7"/>'
                )
                out.append(f'<circle cx="{g["stub_x"]:.1f}" cy="{ay:.1f}" r="2.4" fill="{colors["arrow"]}"/>')
            # short arrow from the gate into the card
            out.append(
                f'<line class="stop-gate-arrow edge-path" data-from="{tid}" data-to="{tid}" x1="{x + w:.1f}" y1="{ay:.1f}" '
                f'x2="{x + w + 16 - 1:.1f}" y2="{ay:.1f}" stroke="{colors["arrow"]}" stroke-width="1.7" marker-end="url(#arrow-head)"/>'
            )
            out.append(
                f'<rect class="stop-gate-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" '
                f'fill="{pal["fill"]}" stroke="{pal["border"]}" stroke-width="1.6"/>'
            )
            out.append(_pause_icon(x + 7, y + (h - 10) / 2.0, pal["ink"]))
            tx = x + 7 + STOP_ICON_W + 5
            out.append(
                f'<text class="stop-gate-text" x="{tx:.1f}" y="{y + h / 2 + 3.3:.1f}" font-size="{STOP_GATE_FONT}" '
                f'font-weight="800" letter-spacing="0.4" fill="{pal["ink"]}">{_esc(g["label"])}</text>'
            )
            out.append("</g>")
        out.append("</g>")
    if markers:
        out.append('<g class="if-needed-markers" role="group" aria-label="If-needed human steps">')
        for m in markers:
            x, y, w, h = m["x"], m["y"], m["w"], m["h"]
            tid = _esc(m["target"])
            out.append(
                f'<g class="if-needed-marker human-marker" role="button" tabindex="0" data-card-id="{tid}" '
                f'data-gate-target="{tid}" aria-label="{_esc(m["title"].splitlines()[0])}">'
                f'<title>{_esc(m["title"])}</title>'
            )
            out.append(
                f'<line class="if-needed-tick" x1="{m["tick_x"]:.1f}" y1="{m["tick_y0"]:.1f}" x2="{m["tick_x"]:.1f}" y2="{y:.1f}" '
                f'stroke="{pal["if_stroke"]}" stroke-width="1.4" stroke-dasharray="2.5 2"/>'
            )
            out.append(
                f'<rect class="if-needed-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h / 2:.1f}" '
                f'fill="{colors["surface"]}" stroke="{pal["if_stroke"]}" stroke-width="1.4" stroke-dasharray="3.5 2.2"/>'
            )
            out.append(
                f'<text class="if-needed-text" x="{x + w / 2:.1f}" y="{y + h / 2 + 3.1:.1f}" text-anchor="middle" '
                f'font-size="{IF_MARKER_FONT}" font-weight="700" fill="{pal["if_ink"]}">{_esc(m["label"])}</text>'
            )
            out.append("</g>")
        out.append("</g>")
    return out


def _render_stoppage_summary(x_right: float, y: float, hard: int, cond: int, colors: dict, embedded: bool, skipped: int = 0) -> list[str]:
    """Header pill summarising human stoppages, with tiny legend icons for hard stops and if-needed steps."""
    pal = _stop_palette(colors)
    text = stoppage_summary_text(hard, cond, skipped)
    font = 10.0
    icon_w = (15.0 if hard else 0.0) + (22.0 if cond else 0.0)
    w = round(9 + icon_w + approx_text_w(text, font, bold=True) + 9, 1)
    x = x_right - w
    label = f"Human stoppages: {text}. Go to the Human Gates &amp; Actions table."
    inner: list[str] = []
    inner.append(
        f'<rect class="stoppage-summary-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{PILL_H}" rx="{PILL_H / 2:.1f}" '
        f'fill="{colors["surface"]}" stroke="{pal["if_stroke"]}" stroke-width="1.4"/>'
    )
    ix = x + 9
    cy = y + PILL_H / 2.0
    if hard:
        # miniature solid stop gate with pause bars
        inner.append(f'<rect x="{ix:.1f}" y="{cy - 5:.1f}" width="11" height="10" rx="2.2" fill="{pal["fill"]}"/>')
        inner.append(f'<rect x="{ix + 3:.1f}" y="{cy - 2.8:.1f}" width="1.7" height="5.6" rx="0.5" fill="{pal["ink"]}"/>')
        inner.append(f'<rect x="{ix + 6.3:.1f}" y="{cy - 2.8:.1f}" width="1.7" height="5.6" rx="0.5" fill="{pal["ink"]}"/>')
        ix += 15
    if cond:
        if hard:
            # dashed tick linking the hard-stop icon area to the dashed if-needed icon
            inner.append(
                f'<line x1="{ix - 4:.1f}" y1="{cy:.1f}" x2="{ix + 3:.1f}" y2="{cy:.1f}" stroke="{pal["if_stroke"]}" '
                f'stroke-width="1.1" stroke-dasharray="1.8 1.4"/>'
            )
            ix += 3
        inner.append(
            f'<rect x="{ix:.1f}" y="{cy - 4.5:.1f}" width="16" height="9" rx="4.5" fill="{colors["surface"]}" '
            f'stroke="{pal["if_stroke"]}" stroke-width="1.2" stroke-dasharray="2.4 1.6"/>'
        )
        ix += 19
    inner.append(
        f'<text class="stoppage-summary-text" x="{ix + 1:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" '
        f'font-weight="800" fill="{pal["if_ink"]}">{_esc(text)}</text>'
    )
    body = "".join(inner)
    if embedded:
        return [
            f'<a class="stoppage-summary-link" href="#human-gates" aria-label="{label}">'
            f'<g class="stoppage-summary" role="img"><title>{label}</title>{body}</g></a>'
        ]
    return [f'<g class="stoppage-summary" role="img" aria-label="{label}"><title>{label}</title>{body}</g>']


def _decision_tag_layout(card: dict) -> list[dict]:
    """Positions of D-number tags on a demo card (header row, or a row under the title if crowded)."""
    tags = card.get("dtags") or []
    if not tags:
        return []
    cx, cy, cw, ch = card["x"], card["y"], card["w"], card["h"]
    widths = [dtag_width(t["label"]) for t in tags]
    total = sum(widths) + 4 * (len(tags) - 1)
    start = cx + 12 + approx_text_w(f"Demo {card['demo'].get('demo')}", 12.5, bold=True) + 8
    pill_left = cx + cw - 10 - 107
    placed = []
    if start + total + 8 <= pill_left:
        tx = start
        ty = cy + 10 + (18 - DTAG_H) / 2.0
        for t, tw in zip(tags, widths):
            placed.append({**t, "x": tx, "y": ty, "w": tw})
            tx += tw + 4
    else:
        tx = cx + 12
        ty = cy + ch - 8 - DTAG_H
        # Always leave the bottom-right corner free for a done, in-progress, or waiting badge.
        limit = cx + cw - DONE_CHECK_INSET - DONE_CHECK_D - 4
        if tx + total <= limit:
            for t, tw in zip(tags, widths):
                placed.append({**t, "x": tx, "y": ty, "w": tw})
                tx += tw + 4
        else:
            # Show the longest prefix that fits beside a "+N" chip; the detail tray lists every decision.
            count = len(tags) - 1
            while count > 0:
                used = sum(widths[:count]) + 4 * count
                if tx + used + dtag_width(f"+{len(tags) - count}") <= limit:
                    break
                count -= 1
            for t, tw in zip(tags[:count], widths[:count]):
                placed.append({**t, "x": tx, "y": ty, "w": tw})
                tx += tw + 4
            hidden = tags[count:]
            label = f"+{len(hidden)}"
            placed.append({
                "more": True, "code": "", "label": label, "hidden": hidden,
                "status": "open" if any(t["status"] == "open" for t in hidden) else "answered",
                "x": tx, "y": ty, "w": dtag_width(label),
            })
    return placed


def _render_decision_tags(card: dict, cx: float, cy: float, cw: float, ch: float, colors: dict, embedded: bool) -> list[str]:
    pal = _upfront_palette(colors)
    stop = _stop_palette(colors)
    out: list[str] = []
    for t in _decision_tag_layout(card):
        if t.get("more"):
            hidden = t["hidden"]
            names = ", ".join(h["label"] for h in hidden)
            opened = sum(1 for h in hidden if h["status"] == "open")
            title = f"{len(hidden)} more decision{'s' if len(hidden) != 1 else ''}: {names}."
            if opened:
                title += f" {opened} open."
            title += " Open the demo details to see all decisions."
            dash = ' stroke-dasharray="3 2"' if opened else ""
            stroke = stop["if_stroke"] if opened else colors["panelBorder"]
            ink = stop["if_ink"] if opened else colors["text"]
            out.append(
                f'<g class="decision-tag decision-tag-more" data-decision-demo="{_esc(card["demo"]["id"])}" '
                f'role="button" tabindex="0" aria-label="{_esc(title)}" style="cursor:pointer"><title>{_esc(title)}</title>'
                f'<rect class="decision-tag-bg" x="{t["x"]:.1f}" y="{t["y"]:.1f}" width="{t["w"]:.1f}" height="{DTAG_H}" rx="4" '
                f'fill="{colors["surfaceSubtle"]}" stroke="{stroke}" stroke-width="1.2"{dash}/>'
                f'<text class="decision-tag-text" x="{t["x"] + t["w"] / 2:.1f}" y="{t["y"] + DTAG_H / 2 + 3.4:.1f}" text-anchor="middle" '
                f'font-size="{DTAG_FONT}" font-weight="800" fill="{ink}">{_esc(t["label"])}</text></g>'
            )
            continue
        answered = t["status"] == "answered"
        code = _esc(t["code"])
        if answered:
            title = f"{t['code']} (answered upfront decision): {t['question']}"
            if t.get("answer"):
                title += f"\nAnswer: {t['answer']}"
        else:
            title = f"{t['code']} (open upfront decision, must be answered before this map is approved): {t['question']}"
        title += "\nGo to the Decisions table."
        body = (
            f'<rect class="decision-tag-bg" x="{t["x"]:.1f}" y="{t["y"]:.1f}" width="{t["w"]:.1f}" height="{DTAG_H}" rx="4" '
            + (f'fill="{pal["done_fill"]}" stroke="{pal["done_border"]}" stroke-width="1.2"/>' if answered
               else f'fill="{colors["surface"]}" stroke="{stop["if_stroke"]}" stroke-width="1.2" stroke-dasharray="3 2"/>')
            + f'<text class="decision-tag-text" x="{t["x"] + t["w"] / 2:.1f}" y="{t["y"] + DTAG_H / 2 + 3.4:.1f}" text-anchor="middle" '
            f'font-size="{DTAG_FONT}" font-weight="800" fill="{pal["done_ink"] if answered else stop["if_ink"]}">{_esc(t["label"])}</text>'
        )
        g = (f'<g class="decision-tag decision-tag-{t["status"]}" data-upfront-code="{code}" role="link" tabindex="0" '
             f'aria-label="{_esc(title.splitlines()[0])}"><title>{_esc(title)}</title>{body}</g>')
        if embedded:
            g = f'<a class="decision-tag-link" href="#decision-{code}">{g}</a>'
        out.append(g)
    return out


def _upfront_palette(colors: dict) -> dict:
    dark = _is_dark(colors.get("background", "#ffffff"))
    stop = _stop_palette(colors)
    return {
        "open_fill": stop["fill"],
        "open_ink": stop["ink"],
        "open_border": stop["border"],
        "done_fill": "#14532D" if dark else "#DCFCE7",
        "done_ink": "#DCFCE7" if dark else "#166534",
        "done_border": "#22C55E" if dark else "#16A34A",
        "panel_border": stop["if_stroke"],
        "answer_ink": "#86EFAC" if dark else "#166534",
    }


def _upfront_link(inner: str, href: str, embedded: bool, cls: str = "") -> str:
    if embedded:
        return f'<a class="{cls}" href="{href}">{inner}</a>'
    return inner


def _render_upfront_panel(layout: dict, colors: dict, embedded: bool = False) -> list[str]:
    """Decision table: # (D1, D2, ...), Status, Decision, Applies to, Answer, Owner."""
    up = layout.get("upfront")
    if not up:
        return []
    pal = _upfront_palette(colors)
    x, y, w, h = up["x"], up["y"], up["w"], up["h"]
    all_done = up["open"] == 0
    accent = pal["done_border"] if all_done else pal["panel_border"]
    cols = up["cols"]
    wide = up["wide"]
    out = ['<g class="upfront-decisions" id="upfront-decisions" role="region" aria-label="Upfront Decisions">']
    out.append(
        f'<rect class="upfront-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="10" '
        f'fill="{colors["surface"]}" stroke="{accent}" stroke-width="1.4"/>'
    )
    out.append(
        f'<rect class="upfront-accent" x="{x:.1f}" y="{y:.1f}" width="5" height="{h:.1f}" rx="2.5" fill="{accent}"/>'
    )
    hx = x + UPFRONT_PAD_X
    hy = y + UPFRONT_PAD_TOP
    out.append(
        f'<text class="upfront-heading" x="{hx:.1f}" y="{hy + 14:.1f}" font-size="14" font-weight="800" '
        f'fill="{colors["text"]}">Upfront Decisions</text>'
    )
    sub_x = hx + approx_text_w("Upfront Decisions", 14, bold=True) + 12
    sub_fill = pal["answer_ink"] if all_done else colors["textMuted"]
    out.append(
        f'<text class="upfront-subtitle" x="{sub_x:.1f}" y="{hy + 13.5:.1f}" font-size="11.5" '
        f'font-weight="{700 if all_done else 500}" fill="{sub_fill}">{_esc(up["subtitle"])}</text>'
    )
    # column headers
    chy = up["head_y"]
    heads = [("code", "#"), ("status", "STATUS"), ("decision", "DECISION")]
    if wide:
        heads += [("applies", "APPLIES TO"), ("answer", "ANSWER"), ("owner", "OWNER")]
    for key, label in heads:
        out.append(
            f'<text class="upfront-colhead" x="{cols[key]["x"]:.1f}" y="{chy + 13:.1f}" font-size="9.5" font-weight="800" '
            f'letter-spacing="0.8" fill="{colors["textMuted"]}">{label}</text>'
        )
    out.append(
        f'<line class="upfront-divider" x1="{hx:.1f}" y1="{chy + UPFRONT_COLHEAD_H - 1:.1f}" x2="{x + w - UPFRONT_PAD_X:.1f}" '
        f'y2="{chy + UPFRONT_COLHEAD_H - 1:.1f}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
    )
    for i, row in enumerate(up["rows"]):
        ry = row["y"]
        if i:
            out.append(
                f'<line class="upfront-divider" x1="{hx:.1f}" y1="{ry:.1f}" x2="{x + w - UPFRONT_PAD_X:.1f}" y2="{ry:.1f}" '
                f'stroke="{colors["panelBorder"]}" stroke-width="1"/>'
            )
        answered = row["status"] == "answered"
        top = ry + UPFRONT_ROW_PAD_Y
        code = _esc(row["code"])
        out.append(
            f'<g class="upfront-row" id="upfront-{code}" data-upfront-id="{_esc(row["id"])}" data-upfront-code="{code}">'
        )
        # D-number tag
        cw = round(approx_text_w(row["code"], 10.5, bold=True) + 14, 1)
        cf = pal["done_fill"] if answered else colors["surface"]
        ci = pal["done_ink"] if answered else pal["open_ink"] if "open_ink" in pal else colors["text"]
        out.append(
            f'<rect class="upfront-code upfront-code-{row["status"]}" x="{cols["code"]["x"]:.1f}" y="{top - 1:.1f}" width="{cw:.1f}" '
            f'height="18" rx="4" fill="{pal["done_fill"] if answered else colors["surfaceSubtle"]}" '
            f'stroke="{pal["done_border"] if answered else pal["panel_border"]}" stroke-width="1.2"'
            + ('' if answered else ' stroke-dasharray="3 2"') + '/>'
        )
        out.append(
            f'<text class="upfront-code-text" x="{cols["code"]["x"] + cw / 2:.1f}" y="{top + 12:.1f}" text-anchor="middle" '
            f'font-size="10.5" font-weight="800" fill="{pal["done_ink"] if answered else _stop_palette(colors)["if_ink"]}">{code}</text>'
        )
        # status pill
        pill_label = "ANSWERED" if answered else "OPEN"
        pf = pal["done_fill"] if answered else pal["open_fill"]
        pi = pal["done_ink"] if answered else pal["open_ink"]
        pb = pal["done_border"] if answered else pal["open_border"]
        px = cols["status"]["x"]
        pw = UPFRONT_STATUS_W - 8
        out.append(
            f'<g class="upfront-status upfront-{row["status"]}">'
            f'<rect x="{px:.1f}" y="{top - 1:.1f}" width="{pw:.1f}" height="{UPFRONT_PILL_H}" rx="{UPFRONT_PILL_H / 2:.1f}" '
            f'fill="{pf}" stroke="{pb}" stroke-width="1.2"/>'
            f'<text x="{px + pw / 2:.1f}" y="{top + 11.5:.1f}" text-anchor="middle" font-size="9.5" '
            f'font-weight="800" letter-spacing="0.6" fill="{pi}">{pill_label}</text></g>'
        )
        dx = cols["decision"]["x"]
        ty = top + UPFRONT_Q_FONT
        for line in row["question_lines"]:
            out.append(
                f'<text class="upfront-question" x="{dx:.1f}" y="{ty:.1f}" font-size="{UPFRONT_Q_FONT}" font-weight="700" '
                f'fill="{colors["text"]}">{_esc(line)}</text>'
            )
            ty += UPFRONT_Q_LINE_H
        cursor = top + len(row["question_lines"]) * UPFRONT_Q_LINE_H
        if row["why_lines"]:
            cursor += 2
            for line in row["why_lines"]:
                out.append(
                    f'<text class="upfront-why" x="{dx:.1f}" y="{cursor + UPFRONT_SMALL_FONT - 1:.1f}" font-size="{UPFRONT_SMALL_FONT}" '
                    f'fill="{colors["textMuted"]}">{_esc(line)}</text>'
                )
                cursor += UPFRONT_SMALL_LINE_H
        if row["chips"]:
            cursor += 5
            for chip in row["chips"]:
                cyy = cursor + chip["row"] * (UPFRONT_CHIP_H + 4)
                out.append(
                    f'<rect class="upfront-option" x="{chip["x"]:.1f}" y="{cyy:.1f}" width="{chip["w"]:.1f}" height="{UPFRONT_CHIP_H}" '
                    f'rx="{UPFRONT_CHIP_H / 2:.1f}" fill="{colors["surfaceSubtle"]}" stroke="{colors["panelBorder"]}" stroke-width="1"/>'
                )
                out.append(
                    f'<text class="upfront-option-text" x="{chip["x"] + chip["w"] / 2:.1f}" y="{cyy + 12.5:.1f}" text-anchor="middle" '
                    f'font-size="10.5" font-weight="600" fill="{colors["text"]}">{_esc(chip["label"])}</text>'
                )
            cursor += row["chip_rows"] * UPFRONT_CHIP_H + (row["chip_rows"] - 1) * 4
        link_fill = colors["text"]
        if wide:
            ax = cols["applies"]["x"]
            if row["applies"]:
                for k, a in enumerate(row["applies"]):
                    ay = top + UPFRONT_SMALL_FONT + k * UPFRONT_SMALL_LINE_H
                    t = (
                        f'<text class="upfront-applies" x="{ax:.1f}" y="{ay:.1f}" font-size="{UPFRONT_SMALL_FONT}" font-weight="700" '
                        f'fill="{link_fill}" text-decoration="underline">{_esc(a["label"])}</text>'
                    )
                    if embedded:
                        t = (f'<g class="upfront-demo-link" role="button" tabindex="0" data-demo-id="{_esc(a["id"])}" '
                             f'data-card-id="{_esc(a["id"])}">{t}</g>')
                    out.append(t)
            else:
                out.append(
                    f'<text x="{ax:.1f}" y="{top + UPFRONT_SMALL_FONT:.1f}" font-size="{UPFRONT_SMALL_FONT}" fill="{colors["textMuted"]}">\u2014</text>'
                )
            nx = cols["answer"]["x"]
            if row["answer_lines"]:
                for k, line in enumerate(row["answer_lines"]):
                    out.append(
                        f'<text class="upfront-answer" x="{nx:.1f}" y="{top + UPFRONT_SMALL_FONT + k * UPFRONT_SMALL_LINE_H:.1f}" '
                        f'font-size="{UPFRONT_SMALL_FONT}" font-weight="700" fill="{pal["answer_ink"]}">{_esc(line)}</text>'
                    )
            else:
                out.append(
                    f'<text class="upfront-answer-open" x="{nx:.1f}" y="{top + UPFRONT_SMALL_FONT:.1f}" font-size="{UPFRONT_SMALL_FONT}" '
                    f'font-style="italic" fill="{colors["textMuted"]}">Awaiting answer</text>'
                )
            ox = cols["owner"]["x"]
            if row["owner_lines"]:
                for k, line in enumerate(row["owner_lines"]):
                    out.append(
                        f'<text class="upfront-owner" x="{ox:.1f}" y="{top + UPFRONT_SMALL_FONT + k * UPFRONT_SMALL_LINE_H:.1f}" '
                        f'font-size="{UPFRONT_SMALL_FONT}" font-weight="600" fill="{colors["text"]}">{_esc(line)}</text>'
                    )
            else:
                out.append(
                    f'<text x="{ox:.1f}" y="{top + UPFRONT_SMALL_FONT:.1f}" font-size="{UPFRONT_SMALL_FONT}" fill="{colors["textMuted"]}">\u2014</text>'
                )
        else:
            for line in row["applies_lines"]:
                cursor += 3
                out.append(
                    f'<text class="upfront-applies" x="{dx:.1f}" y="{cursor + UPFRONT_SMALL_FONT - 1:.1f}" font-size="{UPFRONT_SMALL_FONT}" '
                    f'font-weight="700" fill="{colors["text"]}">{_esc(line)}</text>'
                )
                cursor += UPFRONT_SMALL_LINE_H
            if row["answer_lines"]:
                cursor += 3
                for line in row["answer_lines"]:
                    out.append(
                        f'<text class="upfront-answer" x="{dx:.1f}" y="{cursor + UPFRONT_SMALL_FONT - 1:.1f}" font-size="{UPFRONT_SMALL_FONT}" '
                        f'font-weight="700" fill="{pal["answer_ink"]}">{_esc(line)}</text>'
                    )
                    cursor += UPFRONT_SMALL_LINE_H
            for line in row["owner_lines"]:
                cursor += 2
                out.append(
                    f'<text class="upfront-owner" x="{dx:.1f}" y="{cursor + UPFRONT_SMALL_FONT - 1:.1f}" font-size="{UPFRONT_SMALL_FONT}" '
                    f'fill="{colors["textMuted"]}">{_esc(line)}</text>'
                )
                cursor += UPFRONT_SMALL_LINE_H
        out.append("</g>")
    out.append("</g>")
    return out


def _render_upfront_summary(x_right: float, y: float, open_n: int, answered_n: int, colors: dict, embedded: bool, inline_n: int = 0) -> tuple[list[str], float]:
    pal = _upfront_palette(colors)
    text = decisions_summary_text(open_n, answered_n, inline_n)
    font = 10.0
    w = round(9 + 10 + 5 + approx_text_w(text, font, bold=True) + 9, 1)
    x = x_right - w
    done = open_n == 0 and answered_n > 0
    stroke = pal["done_border"] if done else pal["panel_border"]
    ink = pal["answer_ink"] if done else _stop_palette(colors)["if_ink"]
    dot = pal["done_border"] if done else pal["open_fill"]
    label = f"Decisions: {text}. Go to the Decisions table."
    cy = y + PILL_H / 2.0
    body = (
        f'<rect class="upfront-summary-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{PILL_H}" rx="{PILL_H / 2:.1f}" '
        f'fill="{colors["surface"]}" stroke="{stroke}" stroke-width="1.4"/>'
        f'<circle cx="{x + 14:.1f}" cy="{cy:.1f}" r="4" fill="{dot}"/>'
        f'<text class="upfront-summary-text" x="{x + 24:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" font-weight="800" fill="{ink}">{_esc(text)}</text>'
    )
    if embedded:
        frag = (f'<a class="upfront-summary-link" href="#decisions" aria-label="{label}">'
                f'<g class="upfront-summary" role="img"><title>{label}</title>{body}</g></a>')
    else:
        frag = f'<g class="upfront-summary" role="img" aria-label="{label}"><title>{label}</title>{body}</g>'
    return [frag], w



def completion_palette(colors: dict) -> dict:
    """Colors for the completed-demo check: theme tokens when present, else light/dark defaults."""
    dark = _is_dark(colors.get("background", "#ffffff"))
    base = (
        {"fill": "#22C55E", "ink": "#052E16", "border": "#0D1117"}
        if dark else {"fill": "#15803D", "ink": "#FFFFFF", "border": "#FFFFFF"}
    )
    custom = colors.get("completion")
    if isinstance(custom, dict):
        for k in ("fill", "ink", "border"):
            v = custom.get(k)
            if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
                base[k] = v
    return base


def _done_check_box(card: dict) -> tuple[float, float, float]:
    """(x, y, diameter) of the completed check: bottom-right inside the card, or bottom-left
    when a D-number tag row sits along the bottom and would reach into the right corner."""
    cx, cy, cw, ch = card["x"], card["y"], card["w"], card["h"]
    d = DONE_CHECK_D
    x = cx + cw - DONE_CHECK_INSET - d
    y = cy + ch - DONE_CHECK_INSET - d
    tags = _decision_tag_layout(card) if card.get("dtags") else []
    bottom_tags = [t for t in tags if t["y"] + DTAG_H > y - 3]
    if bottom_tags and max(t["x"] + t["w"] for t in bottom_tags) > x - 4:
        x = cx + DONE_CHECK_INSET
    return round(x, 1), round(y, 1), d


def progress_palette(colors: dict) -> dict:
    """Colors for live progress badges (inProgress, waiting): theme tokens or light/dark defaults."""
    dark = _is_dark(colors.get("background", "#ffffff"))
    base = (
        {
            "inProgress": {"fill": "#60A5FA", "ink": "#0C1929", "border": "#0D1117"},
            "waiting": {"fill": "#C084FC", "ink": "#1E0A3C", "border": "#0D1117"},
        }
        if dark else {
            "inProgress": {"fill": "#1D4ED8", "ink": "#FFFFFF", "border": "#FFFFFF"},
            "waiting": {"fill": "#7E22CE", "ink": "#FFFFFF", "border": "#FFFFFF"},
        }
    )
    custom = colors.get("progress")
    if isinstance(custom, dict):
        for state_key in ("inProgress", "waiting"):
            sub = custom.get(state_key)
            if isinstance(sub, dict):
                for k in ("fill", "ink", "border"):
                    v = sub.get(k)
                    if isinstance(v, str) and len(v) == 7 and v.startswith("#"):
                        base[state_key][k] = v
    return base


def _render_done_check(
    card: dict,
    colors: dict,
    demo_no,
    sign_off: dict | None = None,
    output_href: str | None = None,
    output_kind: str | None = None,
) -> str:
    pal = completion_palette(colors)
    x, y, d = _done_check_box(card)
    r = d / 2.0
    mx, my = x + r, y + r
    label = f"Demo {demo_no} completed"
    if sign_off:
        label = f"{label}. {format_sign_off_summary(sign_off)}."
    if output_href:
        kind_lbl = OUTPUT_KIND_LABELS.get(output_kind or "", "output").lower()
        label = f"{label} Open {kind_lbl} output: {output_href}."
    # Check glyph drawn as a shape (not color alone).
    path = (
        f"M {mx - 4.2:.1f} {my + 0.2:.1f} L {mx - 1.3:.1f} {my + 3.1:.1f} L {mx + 4.4:.1f} {my - 3.2:.1f}"
    )
    body = (
        f'<circle class="demo-done-check-bg" cx="{mx:.1f}" cy="{my:.1f}" r="{r:.1f}" '
        f'fill="{pal["fill"]}" stroke="{pal["border"]}" stroke-width="1.5"/>'
        f'<path class="demo-done-check-mark" d="{path}" fill="none" stroke="{pal["ink"]}" stroke-width="2.2" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
    )
    if output_href:
        return (
            f'<a class="demo-done-check-link" href="{_esc(output_href)}" rel="noopener noreferrer" '
            f'aria-label="{_esc(label)}">'
            f'<g class="demo-done-check" data-completed="true" data-output-href="{_esc(output_href)}">'
            f'<title>{_esc(label)}</title>{body}</g></a>'
        )
    return (
        f'<g class="demo-done-check" role="img" aria-label="{_esc(label)}" data-completed="true">'
        f'<title>{_esc(label)}</title>{body}</g>'
    )


def _render_progress_badge(card: dict, colors: dict, demo_no, prog: dict) -> str:
    """Render an in_progress (half-filled circle) or waiting (hourglass) badge in the card corner."""
    state = prog.get("state")
    ppal = progress_palette(colors)
    x, y, d = _done_check_box(card)
    r = d / 2.0
    mx, my = x + r, y + r
    if state == "in_progress":
        pal = ppal["inProgress"]
        since_txt = format_iso_date(prog.get("since")) if prog.get("since") else ""
        label = f"Demo {demo_no} in progress" + (f" since {since_txt}" if since_txt else "")
        ir = 4.8
        half_path = f"M {mx:.1f} {my - ir:.1f} A {ir:.1f} {ir:.1f} 0 0 0 {mx:.1f} {my + ir:.1f} Z"
        return (
            f'<g class="demo-progress-badge demo-progress-in-progress" role="img" '
            f'aria-label="{_esc(label)}" data-progress-state="in_progress">'
            f'<title>{_esc(label)}</title>'
            f'<circle class="demo-progress-bg" cx="{mx:.1f}" cy="{my:.1f}" r="{r:.1f}" '
            f'fill="{pal["fill"]}" stroke="{pal["border"]}" stroke-width="1.5"/>'
            f'<circle class="demo-progress-ring" cx="{mx:.1f}" cy="{my:.1f}" r="{ir:.1f}" '
            f'fill="none" stroke="{pal["ink"]}" stroke-width="1.5"/>'
            f'<path class="demo-progress-half" d="{half_path}" fill="{pal["ink"]}"/>'
            f'</g>'
        )
    # waiting -> hourglass glyph
    pal = ppal["waiting"]
    on = str(prog.get("waiting_on", "")).strip()
    reason = str(prog.get("reason", "")).strip()
    since_txt = format_iso_date(prog.get("since")) if prog.get("since") else ""
    label = f"Demo {demo_no} waiting on {on}: {reason}" + (f" (since {since_txt})" if since_txt else "")
    hg_path = (
        f"M {mx - 3.6:.1f} {my - 4.4:.1f} L {mx + 3.6:.1f} {my - 4.4:.1f} "
        f"M {mx - 3.6:.1f} {my + 4.4:.1f} L {mx + 3.6:.1f} {my + 4.4:.1f} "
        f"M {mx - 2.6:.1f} {my - 4.4:.1f} L {mx - 2.6:.1f} {my - 2.3:.1f} L {mx:.1f} {my:.1f} "
        f"L {mx + 2.6:.1f} {my - 2.3:.1f} L {mx + 2.6:.1f} {my - 4.4:.1f} "
        f"M {mx - 2.6:.1f} {my + 4.4:.1f} L {mx - 2.6:.1f} {my + 2.3:.1f} L {mx:.1f} {my:.1f} "
        f"L {mx + 2.6:.1f} {my + 2.3:.1f} L {mx + 2.6:.1f} {my + 4.4:.1f}"
    )
    return (
        f'<g class="demo-progress-badge demo-progress-waiting" role="img" '
        f'aria-label="{_esc(label)}" data-progress-state="waiting">'
        f'<title>{_esc(label)}</title>'
        f'<circle class="demo-progress-bg" cx="{mx:.1f}" cy="{my:.1f}" r="{r:.1f}" '
        f'fill="{pal["fill"]}" stroke="{pal["border"]}" stroke-width="1.5"/>'
        f'<path class="demo-progress-hourglass" d="{hg_path}" fill="none" stroke="{pal["ink"]}" '
        f'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
        f'</g>'
    )


def _render_completion_summary(x_right: float, y: float, done: int, total: int, colors: dict) -> tuple[str, float]:
    pal = completion_palette(colors)
    text = completion_summary_text(done, total)
    font = 10.0
    w = round(9 + 11 + 5 + approx_text_w(text, font, bold=True) + 9, 1)
    x = x_right - w
    cy = y + PILL_H / 2.0
    label = f"Progress: {text}."
    ix = x + 9
    body = (
        f'<rect class="completion-summary-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{PILL_H}" rx="{PILL_H / 2:.1f}" '
        f'fill="{colors["surface"]}" stroke="{pal["fill"]}" stroke-width="1.4"/>'
        f'<circle cx="{ix + 5.5:.1f}" cy="{cy:.1f}" r="5.5" fill="{pal["fill"]}"/>'
        f'<path d="M {ix + 2.9:.1f} {cy + 0.1:.1f} L {ix + 4.7:.1f} {cy + 1.9:.1f} L {ix + 8.2:.1f} {cy - 2.0:.1f}" fill="none" '
        f'stroke="{pal["ink"]}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<text class="completion-summary-text" x="{ix + 16:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" '
        f'font-weight="800" fill="{colors["text"]}">{_esc(text)}</text>'
    )
    return f'<g class="completion-summary" role="img" aria-label="{_esc(label)}"><title>{_esc(label)}</title>{body}</g>', w


def _render_progress_summary(
    x_right: float,
    y: float,
    done: int,
    in_progress: int,
    waiting: int,
    total: int,
    colors: dict,
    embedded: bool,
) -> tuple[str, float]:
    """Render extended header count like '9/18 demos done · 3 in progress · 2 waiting'."""
    if in_progress == 0 and waiting == 0:
        return _render_completion_summary(x_right, y, done, total, colors)
    comp_pal = completion_palette(colors)
    prog_pal = progress_palette(colors)
    parts = progress_summary_parts(done, in_progress, waiting, total)
    full_text = " \u00b7 ".join(txt for _, txt in parts)
    font = 10.0
    sep = " \u00b7 "
    sep_w = approx_text_w(sep, font, bold=True)
    # Leading status dot matches the highest-priority active state
    lead_kind = parts[0][0]
    lead_pal = (
        comp_pal if lead_kind == "done"
        else prog_pal["inProgress"] if lead_kind == "in_progress"
        else prog_pal["waiting"]
    )
    border_color = prog_pal["waiting"]["fill"] if waiting > 0 else (
        prog_pal["inProgress"]["fill"] if in_progress > 0 else comp_pal["fill"]
    )
    seg_widths = [approx_text_w(txt, font, bold=True) for _, txt in parts]
    text_total_w = sum(seg_widths) + sep_w * max(0, len(parts) - 1)
    w = round(9 + 11 + 5 + text_total_w + 10, 1)
    x = x_right - w
    cy = y + PILL_H / 2.0
    label = f"Progress: {full_text}."
    ix = x + 9
    # Leading mini glyph
    if lead_kind == "done":
        lead_icon = (
            f'<circle cx="{ix + 5.5:.1f}" cy="{cy:.1f}" r="5.5" fill="{lead_pal["fill"]}"/>'
            f'<path d="M {ix + 2.9:.1f} {cy + 0.1:.1f} L {ix + 4.7:.1f} {cy + 1.9:.1f} L {ix + 8.2:.1f} {cy - 2.0:.1f}" fill="none" '
            f'stroke="{lead_pal["ink"]}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    elif lead_kind == "in_progress":
        lead_icon = (
            f'<circle cx="{ix + 5.5:.1f}" cy="{cy:.1f}" r="5.5" fill="{lead_pal["fill"]}"/>'
            f'<circle cx="{ix + 5.5:.1f}" cy="{cy:.1f}" r="3.1" fill="none" stroke="{lead_pal["ink"]}" stroke-width="1.1"/>'
            f'<path d="M {ix + 5.5:.1f} {cy - 3.1:.1f} A 3.1 3.1 0 0 0 {ix + 5.5:.1f} {cy + 3.1:.1f} Z" fill="{lead_pal["ink"]}"/>'
        )
    else:
        lead_icon = (
            f'<circle cx="{ix + 5.5:.1f}" cy="{cy:.1f}" r="5.5" fill="{lead_pal["fill"]}"/>'
            f'<path d="M {ix + 3.4:.1f} {cy - 2.8:.1f} L {ix + 7.6:.1f} {cy - 2.8:.1f} '
            f'M {ix + 3.4:.1f} {cy + 2.8:.1f} L {ix + 7.6:.1f} {cy + 2.8:.1f} '
            f'M {ix + 4.0:.1f} {cy - 2.8:.1f} L {ix + 7.0:.1f} {cy + 2.8:.1f} '
            f'M {ix + 7.0:.1f} {cy - 2.8:.1f} L {ix + 4.0:.1f} {cy + 2.8:.1f}" '
            f'fill="none" stroke="{lead_pal["ink"]}" stroke-width="1.1" stroke-linecap="round"/>'
        )
    seg_svg: list[str] = []
    cur_x = ix + 16.0
    for idx, (kind, txt) in enumerate(parts):
        if idx > 0:
            seg_svg.append(
                f'<text x="{cur_x:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" font-weight="800" fill="{colors["textMuted"]}">{_esc(sep)}</text>'
            )
            cur_x += sep_w
        if kind == "waiting" and embedded:
            seg_svg.append(
                f'<g class="waiting-summary-link" role="button" tabindex="0" aria-label="Jump to Waiting list ({_esc(txt)})" style="cursor:pointer">'
                f'<title>Jump to Waiting list</title>'
                f'<text class="completion-summary-text waiting-summary-text" x="{cur_x:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" '
                f'font-weight="800" fill="{prog_pal["waiting"]["fill"]}" text-decoration="underline">{_esc(txt)}</text>'
                f'</g>'
            )
        else:
            fill_c = prog_pal["waiting"]["fill"] if kind == "waiting" else colors["text"]
            seg_svg.append(
                f'<text class="completion-summary-text" x="{cur_x:.1f}" y="{cy + 3.5:.1f}" font-size="{font}" '
                f'font-weight="800" fill="{fill_c}">{_esc(txt)}</text>'
            )
        cur_x += seg_widths[idx]
    body = (
        f'<rect class="completion-summary-bg" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{PILL_H}" rx="{PILL_H / 2:.1f}" '
        f'fill="{colors["surface"]}" stroke="{border_color}" stroke-width="1.4"/>'
        f'{lead_icon}'
        + "".join(seg_svg)
    )
    role_attr = 'role="group"' if (embedded and waiting > 0) else 'role="img"'
    return f'<g class="completion-summary" {role_attr} aria-label="{_esc(label)}"><title>{_esc(label)}</title>{body}</g>', w


def _render_stacked_header(doc: dict, head: dict, title_txt: str, colors: dict, embedded: bool) -> list[str]:
    """Render a wrapped title with the header pills on separate rows below it."""
    out: list[str] = []
    lines = head["lines"]
    if lines:
        spans = []
        for i, line in enumerate(lines):
            y = 34 + i * MAP_TITLE_LINE_H
            spans.append(f'<tspan x="24" y="{y}">{_esc(line)}</tspan>')
        out.append(
            f'<text class="map-title" x="24" y="34" font-size="18" font-weight="800" fill="{colors["text"]}">'
            + " ".join(spans) + "</text>"
        )

    for p in head["pills"]:
        rx, ly = p["right"], p["y"]
        key = p["key"]
        if key in ("system", "user"):
            if key == "system":
                frag = [_pill_svg(rx, ly, SYSTEM, neutral_badge(colors), cls="legend-pill pill-system")]
            else:
                frag = [_pill_svg(rx, ly, USER_FACING, neutral_badge(colors), cls="legend-pill pill-user-facing")]
        elif key == "stoppage":
            hard_n, cond_n = human_step_counts(doc)
            frag = _render_stoppage_summary(rx, ly, hard_n, cond_n, colors, embedded, skipped_acceptance_count(doc))
        elif key == "decisions":
            up_open, up_done, inline_n = decision_counts(doc)
            frag, _ = _render_upfront_summary(rx, ly, up_open, up_done, colors, embedded, inline_n)
        elif key == "progress":
            done_n, in_prog_n, wait_n, total_n = progress_counts(doc)
            f, _ = _render_progress_summary(rx, ly, done_n, in_prog_n, wait_n, total_n, colors, embedded)
            frag = [f]
        else:
            raise ValueError(f"unknown header pill: {key}")
        if p["scale"] < 1.0:
            x = p["x"]
            out.append(
                f'<g transform="translate({x:.1f} {ly:.1f}) scale({p["scale"]:.4f}) translate({-x:.1f} {-ly:.1f})">'
                + "".join(frag) + "</g>"
            )
        else:
            out.extend(frag)
    return out


def render_svg(
    doc: dict,
    *,
    theme=None,
    show_pills: bool = True,
    show_title: bool = True,
    embedded: bool = False,
    show_footer: bool = True,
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
    map_w = w
    if kind == "epic-map" and not embedded:
        # Widen a narrow standalone canvas only when a table below the map would be clipped.
        w = max(w, _svg_table_min_width(doc))
    bottom_parts: list[str] = []
    cursor_y = layout["height"] - 8
    extra_h = 0
    if kind == "epic-map" and show_pills:
        legend_parts, legend_h = _render_kind_legend(th, w, cursor_y)
        bottom_parts.extend(legend_parts)
        cursor_y += legend_h + 16
        extra_h += legend_h + 16
    if not embedded:
        if show_title:
            intent_parts, intent_h = _render_svg_intent(doc, th, w, cursor_y)
            if intent_h:
                bottom_parts.extend(intent_parts)
                cursor_y += intent_h + 16
                extra_h += intent_h + 16
        if kind == "epic-map":
            wait_parts, wait_h = _render_svg_waiting(doc, th, w, cursor_y)
            if wait_h:
                bottom_parts.extend(wait_parts)
                cursor_y += wait_h + 16
                extra_h += wait_h + 16
            dec_parts, dec_h = _render_svg_decisions(doc, th, w, cursor_y)
            if dec_h:
                bottom_parts.extend(dec_parts)
                cursor_y += dec_h + 16
                extra_h += dec_h + 16
            for section in (_render_svg_defined_terms, _render_svg_edge_cases):
                sec_parts, sec_h = section(doc, th, w, cursor_y)
                if sec_h:
                    bottom_parts.extend(sec_parts)
                    cursor_y += sec_h + 16
                    extra_h += sec_h + 16
            if doc.get("shared_contract"):
                contract_parts, contract_h = _render_svg_shared_contract(doc, th, w, cursor_y)
                if contract_h:
                    bottom_parts.extend(contract_parts)
                    cursor_y += contract_h + 16
                    extra_h += contract_h + 16
            human_parts, human_h = _render_svg_human_steps(doc, th, w, cursor_y)
            if human_h:
                bottom_parts.extend(human_parts)
                cursor_y += human_h + 16
                extra_h += human_h + 16
            cr_parts, cr_h = _render_svg_cold_read(doc, th, w, cursor_y)
            if cr_h:
                bottom_parts.extend(cr_parts)
                cursor_y += cr_h + 16
                extra_h += cr_h + 16
    h = layout["height"] + extra_h
    draw_footer = show_footer and not embedded
    if draw_footer:
        h += FOOTER_H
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
        n_user = sum(1 for d in doc.get("demos") or [] if _exec_of(d) == USER_FACING)
        desc_txt = (
            f"Epic map with {n_lanes} lanes, {n_cols} phases and {n_cards} demos "
            f"({n_user} user-facing, {n_cards - n_user} system). Outcome: {sub_txt}"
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

    head = header_layout(doc, map_w, show_pills, show_title)
    if head["stacked"]:
        out.extend(_render_stacked_header(doc, head, title_txt, colors, embedded))
    else:
        if show_title:
            out.append(
                f'<text class="map-title" x="24" y="34" font-size="18" font-weight="800" fill="{colors["text"]}">'
                f'{_esc(title_txt)}</text>'
            )

        if kind == "epic-map" and show_pills:
            ly = 20 if show_title else 14
            rx = map_w - 24
            det_badge = neutral_badge(colors)
            int_badge = neutral_badge(colors)
            out.append(_pill_svg(rx, ly, SYSTEM, det_badge, cls="legend-pill pill-system"))
            det_w = _pill_width(SYSTEM)
            out.append(_pill_svg(rx - det_w - 8, ly, USER_FACING, int_badge, cls="legend-pill pill-user-facing"))
            hard_n, cond_n = human_step_counts(doc)
            skip_n = skipped_acceptance_count(doc)
            pill_right = rx - det_w - 8 - _pill_width(USER_FACING) - 14
            if hard_n or cond_n or skip_n:
                out.extend(_render_stoppage_summary(pill_right, ly, hard_n, cond_n, colors, embedded, skip_n))
                text = stoppage_summary_text(hard_n, cond_n, skip_n)
                icon_w = (15.0 if hard_n else 0.0) + (22.0 if cond_n else 0.0)
                pill_right -= round(9 + icon_w + approx_text_w(text, 10.0, bold=True) + 9, 1) + 8
            up_open, up_done, inline_n = decision_counts(doc)
            if up_open or up_done or inline_n:
                frags, _uw = _render_upfront_summary(pill_right, ly, up_open, up_done, colors, embedded, inline_n)
                out.extend(frags)
            done_n, in_prog_n, wait_n, total_n = progress_counts(doc)
            if done_n or in_prog_n or wait_n:
                if up_open or up_done or inline_n:
                    pill_right -= _uw + 8
                frag, _cw = _render_progress_summary(pill_right, ly, done_n, in_prog_n, wait_n, total_n, colors, embedded)
                out.append(frag)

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
        disp = (layout.get("lane_labels") or {}).get(lane["id"])
        lines = lr_info["label_lines"]
        kind_tag = lane.get("kind", "slice").upper()
        if disp:
            kind_tag = disp["tag"]
        if lr_info.get("header_layout") == "top":
            out.append(
                f'<text x="{lx + 18}" y="{ly + 20:.1f}" font-size="10" font-weight="700" '
                f'letter-spacing="0.6" fill="{c}">{_esc(kind_tag)}</text>'
            )
            title_txt = disp["title"] if disp else " ".join(lines)
            out.append(
                f'<text x="{lx + 64}" y="{ly + 20:.1f}" font-size="12.5" font-weight="700" '
                f'fill="{colors["text"]}">{_esc(title_txt)}</text>'
            )
        else:
            if disp and disp["stripped"]:
                lines = wrap_text(disp["title"], max(60.0, lr_info["label_w"] - 30.0), font_size=13.0, bold=True, max_lines=4)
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

    out.append('<g class="edges">')
    edge_cuts = layout.get("edge_cuts") or {}
    for ep in layout["edges"]:
        ekind = ep.get("kind", "direct")
        cut = edge_cuts.get(ep["index"])
        # An edge that runs into a hard-stop gate stops at the gate; the gate's own short
        # arrow continues into the card.
        marker = "" if (ekind == "join-in" or cut) else ' marker-end="url(#arrow-head)"'
        d_attr = cut["d"] if cut else ep["d"]
        out.append(
            f'<path class="edge-path" data-edge-kind="{_esc(ekind)}" data-from="{_esc(ep["from"])}" data-to="{_esc(ep["to"])}" '
            f'd="{d_attr}" fill="none" stroke="{colors["arrow"]}" stroke-width="1.7"{marker}/>'
        )
    out.append("</g>")

    if layout.get("stop_gates") or layout.get("if_needed_markers"):
        out.extend(_render_human_markers(layout, th, embedded))

    closure_layout = layout.get("closure")
    if closure_layout:
        cl = closure_layout
        out.append('<g class="closure" role="group" aria-label="Epic closure">')
        out.append(
            f'<rect x="{cl["x"]:.1f}" y="{cl["y"]:.1f}" width="{cl["w"]:.1f}" height="{cl["h"]:.1f}" '
            f'rx="10" fill="{colors["surface"]}" stroke="{colors["arrow"]}" stroke-width="1.4" stroke-dasharray="6 4"/>'
        )
        ty = cl["y"] + 16 + 16
        for tl in cl["title_lines"]:
            out.append(
                f'<text x="{cl["x"] + 16:.1f}" y="{ty:.1f}" font-family="{_esc(font)}" font-size="15" '
                f'font-weight="700" fill="{colors["text"]}">{_esc(tl)}</text>'
            )
            ty += 20
        ty -= 6
        for ent in cl["entries"]:
            ty += 14
            out.append(
                f'<text x="{cl["x"] + 16:.1f}" y="{ty:.1f}" font-family="{_esc(font)}" font-size="12" '
                f'font-weight="700" fill="{colors["textMuted"]}">{_esc(ent["label"].upper())}</text>'
            )
            for line in ent["lines"]:
                out.append(
                    f'<text x="{cl["x"] + 200:.1f}" y="{ty:.1f}" font-family="{_esc(font)}" font-size="13" '
                    f'fill="{colors["text"]}">{_esc(line)}</text>'
                )
                ty += 18
            ty += 6
        out.append("</g>")

    if layout.get("join_nodes"):
        out.append('<g class="merge-points" role="group" aria-label="Merge points">')
        for jn in layout["join_nodes"]:
            srcs = " ".join(jn["sources"])
            title = f'Merge point: {_esc(", ".join(jn["sources"]))} converge into {_esc(jn["target"])}'
            out.append(
                f'<g class="merge-point" role="img" data-from="{_esc(srcs)}" data-to="{_esc(jn["target"])}" '
                f'aria-label="{title}"><title>{title}</title>'
            )
            out.append(
                f'<circle class="merge-point-dot" cx="{jn["x"]:.1f}" cy="{jn["y"]:.1f}" r="{jn["r"]:.1f}" '
                f'fill="{colors["arrow"]}" stroke="{colors["surface"]}" stroke-width="2"/>'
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
            exec_kind = _exec_of(d)
            lane_name = lane_names.get(d["lane_id"], d["lane_id"])
            lane_kind = next((ln.get("kind", "slice") for ln in doc.get("lanes") or [] if ln["id"] == d["lane_id"]), "slice")
            lane_desc = lane_name if lane_kind == "merge" or lane_name.lower().startswith("slice") else f"Slice {lane_name}"
            hs = human_steps_of(d)
            human_aria = ""
            if hs:
                counts = []
                for hk, word in (("approval", "approval"), ("decision", "decision"), ("manual-action", "manual action")):
                    n = sum(1 for h in hs if h.get("kind") == hk)
                    if n:
                        counts.append(f"{n} {word}{'s' if n != 1 else ''}")
                human_aria = f" Human gates and actions: {', '.join(counts) or len(hs)}."
            if completion_tracking_active(doc):
                if demo_is_completed(d):
                    so = demo_sign_off(d)
                    human_aria += f" Completed. {format_sign_off_summary(so)}." if so else " Completed."
                else:
                    prog = demo_progress(d)
                    if prog:
                        if prog["state"] == "in_progress":
                            stxt = format_iso_date(prog.get("since")) if prog.get("since") else ""
                            human_aria += f" In progress since {stxt}." if stxt else " In progress."
                        elif prog["state"] == "waiting":
                            stxt = format_iso_date(prog.get("since")) if prog.get("since") else ""
                            human_aria += (
                                f" Waiting on {prog.get('waiting_on', '')}: {prog.get('reason', '')}."
                                + (f" Since {stxt}." if stxt else "")
                            )
            label = (
                f'{coord}, Phase {d["phase"]}, {lane_desc}: {d["name"]}. '
                f'{execution_label(exec_kind)} demo.{human_aria} Press Enter to view details.'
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
                out.append(_pill_svg(cx + cw - 10, cy + 10, exec_kind, badge, cls=f"card-pill pill-{exec_kind.lower().replace('_', '-')}"))
            for i, line in enumerate(card["title_lines"]):
                out.append(
                    f'<text class="card-title" x="{cx + 12}" y="{cy + 44 + i * 16}" font-size="12.5" '
                    f'font-weight="600" fill="{colors["text"]}">{_esc(line)}</text>'
                )
            linked_done = None
            if completion_tracking_active(doc):
                if demo_is_completed(d):
                    href = resolve_output_link(doc, d)
                    okind = (d.get("output") or {}).get("kind") if isinstance(d.get("output"), dict) else None
                    if href:
                        linked_done = _render_done_check(card, colors, d["demo"], demo_sign_off(d), href, okind)
                    else:
                        out.append(_render_done_check(card, colors, d["demo"], demo_sign_off(d)))
                else:
                    prog = demo_progress(d)
                    if prog:
                        out.append(_render_progress_badge(card, colors, d["demo"], prog))
            out.append("</g>")
            if linked_done:
                out.append(linked_done)
            if card.get("dtags"):
                out.extend(_render_decision_tags(card, cx, cy, cw, ch, colors, embedded))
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

    if bottom_parts:
        out.extend(bottom_parts)
    if draw_footer:
        out.append(
            f'<text class="map-version-footer" x="{w - 24}" y="{h - 12}" text-anchor="end" '
            f'font-size="12" fill="{colors["textMuted"]}">{_esc(version_footer_text())}</text>'
        )
    out.append("</svg>")
    return "\n".join(out)
