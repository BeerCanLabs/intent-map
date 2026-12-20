# Visual Specification & Themes

## Default Theme: `default` (`render/themes/default.json`)
The built-in light default theme:
- **Canvas background:** `#fcfcfc`
- **Phase headers:** Bold rounded pill boxes (`Phase 1`, `Phase 2`, ...) with faint dashed vertical column guides
- **Lane bands:** Tinted horizontal rounded containers with thick 7px colored left accent bars:
  - Slices cycle Blue `#1084FE`, Orange `#FF9800`, Purple `#8B5CF6`, Rose `#E11D48`, Sky `#0EA5E9`
  - Merge rows: teal `#00BCA6`
- **Post-merge lanes:** Lanes with `kind: "merge"` are drawn as regular slice/track bands and labelled with the continuing number (e.g. `SLICE 4`, `TRACK 4`), using the distinct merge accent color. A leading `Merge N:` / `Slice N:` prefix in the lane name is replaced by that label.
- **Demo cards:** Crisp white rounded cards with colored lane borders, bold `Demo N` header, wrapped title (zero overflow), and neutral, high-contrast execution pills (cool-gray surface, dark text, gray border) with a small geometric icon: a check-in-box for `DETERMINISTIC` and a pointer cursor for `INTERACTIVE`. A selected card's pill inverts to dark fill with light text. The top-right legend uses the same pills.
- **Selection guarantee:** Clicking a demo highlights ONLY that card and its connected edges using explicit selected-state CSS tokens; non-selected cards and pills never turn black or lose contrast.
- **WCAG 4.5 contrast:** Enforced programmatically on both unselected and selected badge colors by `python3 cli/map.py check-theme <theme>`.

## Additional Built-in Themes
- `paper` (`#f7f4ef` warm paper background, deep forest/rust high-contrast badges)
- `dark` (`#0d1117` dark canvas with luminous lane accents and high-contrast pills)

## Lane Colors: Slices vs Merge
The merge color must never appear in the slice or track palette, so merge rows are always visually distinct. `check-theme` rejects any theme that reuses the merge color.
- `default`: Merge teal `#00BCA6`; slices cycle Blue `#1084FE`, Orange `#FF9800`, Purple `#8B5CF6`, Rose `#E11D48`, Sky `#0EA5E9`.
- `dark`: Merge `#26d0be`; slices `#3b9eff`, `#ffa726`, `#a78bfa`, `#fb7185`, `#38bdf8`.
- `paper`: Merge `#78716c`; slices/tracks `#0f766e`, `#1d4ed8`, `#b45309`, `#6d28d9`.

## Header
The outcome/intent statement sits under the title in a tinted lead block with an `INTENT` eyebrow label, larger semibold text, and a left accent bar. The title and the intent statement are shown in full. Long subtitles wrap onto more lines and the header grows to fit; they are never cut off with an ellipsis.

## Accessibility (WCAG 2.1 AA)
- Headings: `<h1>` map title (visually hidden; the SVG shows the same title), `<h2>` detail panel title and Shared Contract, `<h3>` detail subsections.
- SVG: `role="img"` standalone, `role="group"` when embedded in HTML (so button cards stay exposed), with `<title>` and `<desc>` (title, outcome, lane/phase/demo counts).
- Cards: `role="button"`, `tabindex="0"`, `aria-expanded`, `aria-controls="detail-panel"`, and an `aria-label` such as "Demo 4, Phase 2, Slice Dead-Letter Queue & Replay CLI: …. Deterministic demo. Press Enter to view details." Cards appear in DOM/Tab order Demo 1 → N.
- Detail panel: `role="region"`, `aria-live="polite"`, `aria-labelledby="detail-title"`; Close button `aria-label="Close demo details"`.
- Keyboard: Tab / Shift+Tab, Enter / Space toggle, Escape closes and returns focus to the card.
- Focus: 3px high-contrast focus ring (card outline rect + CSS `:focus-visible`) on cards, buttons and links.
- Tables: `<caption>` and `<th scope="col">`. Initiative banner: `role="note"`.
- Motion: `@media (prefers-reduced-motion: reduce)` disables transitions.

## Edges, Badges & Shared Contract
- **Axes — X = Phase/Time (1 card wide), Y = Parallelism (vertical stacking):** Every phase/layer column has the exact same width (strictly 1 card wide). Whenever a lane has 2+ independent parallel demos in the same `(lane, phase)` cell, they stack vertically inside that column and the lane grows taller to fit.
- **Per-Target Merge Points:** Feeding slice/track bands terminate cleanly at phase `P_merge - 1`, and the post-merge lane band begins at `P_merge`, vertically centered on the feeding lanes (never a full-width empty wait band). Any card with 2+ incoming dependencies has one small join dot (merge point) in the gutter about 26px left of the card, vertically centered on it: every one of that card's dependency curves ends at that dot, and exactly one arrow runs from the dot into the card's left edge. Cards with exactly one incoming dependency get a direct curved arrow. Each join dot carries `data-from` (its source ids), `data-to` (its target id) and an accessible `<title>`, so click-to-highlight works. Join dots never sit on cards, lane labels or badges.
- **Curved Bezier Edges:** Dependencies render as smooth, individually traceable cubic Bezier curves (`C`) with spaced ports and distinct arcs (no stacked orthogonal vertical spines), bypassing any intermediate card through the lane gutter. **Lane-corridor routing into merge points:** a cross-slice dependency that feeds a join dot in a later column leaves its source card, eases into a horizontal corridor that belongs to its own slice (inside the slice band, or just below it), follows that corridor to the right edge of the feeding bands, and only then curves into its target's join dot. Corridors in the same slice are at least 7px apart and never run through a card. Lines from different slices therefore stay in separate tracks and converge only near the join dot, which keeps long cross-slice lines short to follow and reduces crossings. A source already next to the join column runs its corridor into the gap before the join column and turns toward the dot there. Dependencies within one slice keep the plain S-curve.
- **Execution badges:** Neutral pills with distinct icons, legible in grayscale and for color-blind viewers, and never colored like a lane.
- **Shared Contract chips:** Slice IDs in the Owner Slice and Consumers columns render as pill chips with a border and dot in that lane's accent color; the IDs themselves are unchanged.
- **Epic closure footer:** An optional `closure` object renders as a dashed block below the slice grid (and below the Shared Contract is not affected). It shows the title (and owner), each criterion, one DETERMINISTIC check and one INTERACTIVE confirm. Text wraps fully; the validator enforces the schema length limits so nothing overflows. It is not a lane or a demo and has no edges.
- **Right-side demo tray:** Clicking a card opens the demo details in a tray fixed to the right edge of the page; the map shifts left so the selected card stays visible. Clicking outside the tray or pressing Escape closes it. The tray heading reads "What you should expect from this demo", explains what the demo's classification means for review, and for INTERACTIVE demos lists the specific steps the person takes ("You will …").
