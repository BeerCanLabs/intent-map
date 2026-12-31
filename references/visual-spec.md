# Visual Specification & Themes

## Default Theme: `default` (`render/themes/default.json`)
The built-in light default theme:
- **Canvas background:** `#fcfcfc`
- **Phase headers:** Bold rounded pill boxes (`Phase 1`, `Phase 2`, ...) with faint dashed vertical column guides
- **Lane bands:** Tinted horizontal rounded containers with thick 7px colored left accent bars:
  - Slices cycle Blue `#1084FE`, Orange `#FF9800`, Purple `#8B5CF6`, Rose `#E11D48`, Sky `#0EA5E9`
  - Post-merge lanes (`kind: "merge"`): teal `#00BCA6`
- **Post-merge lanes:** Lanes with `kind: "merge"` are drawn as regular slice/track bands and labelled with the continuing number (e.g. `SLICE 4`, `TRACK 4`), using the distinct merge accent color. A leading `Merge N:` / `Slice N:` prefix in the lane name is replaced by that label.
- **Demo cards:** Crisp white rounded cards with colored lane borders, bold `Demo N` header, wrapped title (zero overflow), and neutral, high-contrast classification pills (cool-gray surface, dark text, gray border) with a small geometric icon: an eye for **User-facing** and a gear for **System**. A selected card's pill inverts to dark fill with light text. The top-right legend uses the same pills.
- **Demo type key:** Below the grid (and below any closure footer), still part of the map and before Intent, a key explains both labels in plain words: "User-facing: Someone using the product normally would see or experience this result." and "System: This result happens behind the scenes; people using the product normally do not see it.", followed by "Both kinds can be checked automatically, and neither label makes work wait for a person." It appears in both HTML and standalone SVG and is hidden by `--no-pills`.
- **Selection guarantee:** Clicking a demo highlights ONLY that card and its connected edges using explicit selected-state CSS tokens; non-selected cards and pills never turn black or lose contrast.
- **WCAG 4.5 contrast:** Enforced programmatically on both unselected and selected badge colors by `python3 cli/map.py check-theme <theme>`.

## Additional Built-in Themes
- `paper` (`#f7f4ef` warm paper background, deep forest/rust high-contrast badges)
- `dark` (`#0d1117` dark canvas with luminous lane accents and high-contrast pills)

## Lane Colors: Slices vs Merge
The merge color must never appear in the slice or track palette, so post-merge lanes (`kind: "merge"`) are always visually distinct. `check-theme` rejects any theme that reuses the merge color.
- `default`: Merge teal `#00BCA6`; slices cycle Blue `#1084FE`, Orange `#FF9800`, Purple `#8B5CF6`, Rose `#E11D48`, Sky `#0EA5E9`.
- `dark`: Merge `#26d0be`; slices `#3b9eff`, `#ffa726`, `#a78bfa`, `#fb7185`, `#38bdf8`.
- `paper`: Merge `#78716c`; slices/tracks `#0f766e`, `#1d4ed8`, `#b45309`, `#6d28d9`.

## Header
The outcome/intent statement sits under the title in a tinted lead block with an `INTENT` eyebrow label, larger semibold text, and a left accent bar. The title and the intent statement are shown in full. Long subtitles wrap onto more lines and the header grows to fit; they are never cut off with an ellipsis. If the title does not fit beside the header pills (leaving a 16px gap), the title uses the full width and wraps onto as many lines as needed, and the pills move to rows below it. Pills that do not fit on one row wrap onto further rows. The header grows so that the map starts below all of them. A title that fits beside the pills keeps the original single-row header.

## Accessibility (WCAG 2.1 AA)
- Headings: `<h1>` map title (visually hidden; the SVG shows the same title), `<h2>` detail panel title and Shared Contract, `<h3>` detail subsections.
- SVG: `role="img"` standalone, `role="group"` when embedded in HTML (so button cards stay exposed), with `<title>` and `<desc>` (title, outcome, lane/phase/demo counts).
- Cards: `role="button"`, `tabindex="0"`, `aria-expanded`, `aria-controls="detail-panel"`, and an `aria-label` such as "Demo 4, Phase 2, Slice Dead-Letter Queue & Replay CLI: …. User-facing demo. Press Enter to view details." Cards appear in DOM/Tab order Demo 1 → N.
- Detail panel: `role="region"`, `aria-live="polite"`, `aria-labelledby="detail-title"`; Close button `aria-label="Close demo details"`.
- Keyboard: Tab / Shift+Tab, Enter / Space toggle, Escape closes and returns focus to the card.
- Focus: 3px high-contrast focus ring (card outline rect + CSS `:focus-visible`) on cards, buttons and links.
- Tables: `<caption>` and `<th scope="col">`. Initiative banner: `role="note"`.
- Motion: `@media (prefers-reduced-motion: reduce)` disables transitions.

## Edges, Badges & Shared Contract
- **Axes — X = Phase/Time (1 card wide), Y = Parallelism (vertical stacking):** Every phase/layer column has the exact same width (strictly 1 card wide). Whenever a lane has 2+ independent parallel demos in the same `(lane, phase)` cell, they stack vertically inside that column and the lane grows taller to fit.
- **Bands:** A feeding slice/track band extends horizontally to enclose every demo that belongs to that slice, including demos in Phase 2 or later; it does not stop at phase `P_merge - 1` when the slice continues into a later phase. The post-merge lane band begins at `P_merge`, vertically centered on the feeding lanes (never a full-width empty wait band).
- **Per-Target Merge Points:** Any card with 2+ incoming dependencies has one small join dot (merge point) in the gutter about 26px left of the card, vertically centered on it: every one of that card's dependency lines ends at that dot, and exactly one arrow runs from the dot into the card's left edge. Cards with exactly one incoming dependency get a direct smooth cubic Bezier arrow. Each join dot carries `data-from` (its source ids), `data-to` (its target id) and an accessible `<title>`, so click-to-highlight works. Join dots never sit on cards, lane labels or badges.
- **Merge-Line Routing:** Each merge line (a dependency into a join dot) exits straight east out of its source card when that horizontal run is clear, then takes rounded elbows into a separated vertical channel in the local gutter just before that target's join dot, and curves into the dot. Channels are ordered so lines stay parallel without bundling or crossing. Merge lines always move forward: they never run backward, left of their source card's right edge, including from Phase 2+ source cards to Phase 3+ merge targets. Lines from the same source card stay separate, each with its own exit port and horizontal run.
- **Merge-Line Obstacles:** A merge line never enters another *feeding* slice's band (only its own source slice), never crosses any card (including its own source card and intermediate cards inside a multi-phase post-merge lane), and never crosses the post-merge lane's label text. In a multi-phase post-merge lane, the join dot sits just left of its target card inside the lane rather than strictly on the outer lane perimeter; lines may travel through empty lane margin to reach it without touching cards or labels.
- **Direct Edges:** Direct 1:1 dependency edges render as smooth, individually traceable cubic Bezier curves (`C`) with spaced ports and distinct arcs, bypassing any intermediate card through the lane gutter. Merge lines use the straight-run and rounded-elbow routing described above.
- **Classification badges:** Neutral pills with distinct icons, legible in grayscale and for color-blind viewers, and never colored like a lane.
- **Shared Contract chips:** Slice IDs in the Owner Slice and Consumers columns render as pill chips with a border and dot in that lane's accent color; the IDs themselves are unchanged.
- **Layout order & unified Decisions table:** The visual map (title bar, legend pills, phase headers, slices, demo cards, dependency lines, and closure box) always renders first. Immediately below the map sit the **Intent** block and then the unified **Decisions** table (always titled **Decisions**, never "Upfront Decisions"), followed by Defined terms, Edge cases, Shared Contract, Human Gates & Actions, and Cold-read check. The **Decisions** table lists both upfront decisions (`D1`, `D2`, ... with `None (upfront)` in Dependencies, `OPEN` or `ANSWERED` status, optional option chips, recorded answer, and `expected_input`) and in-line `human_steps[]` decisions (`kind: "decision"`, shown with `Hard stop` or `If needed` instead of a `D`-number, their derived or explicit dependencies, and `expected_input`). Each demo named in an upfront decision's `applies_to` shows its `D`-number tag (`D1` green when answered, `D1?` dashed while open) with no stop-gate. In HTML, clicking a `D`-tag scrolls to `#decision-D1` and highlights that row; clicking a demo link in the table opens that demo's detail tray.
- **Human gates & actions are work stoppages, never card badges:** Demo cards never carry `human_steps[]` badges; a card shows only `Demo N`, its title, and its User-facing / System pill, and keeps its normal height.
- **Acceptance steps:** A `kind: "acceptance"` step with `when: "before"` and `skippable` false or omitted is drawn as an `ACCEPTANCE` stop-gate on the flow line. A skippable acceptance (`skippable: true`) draws no gate or marker; the tray and the Human Gates & Actions table show it with a `Skipped · risk acknowledged` badge and its `risk_acknowledged` note, and the header stoppage count lists it separately, for example `1 skipped risk`.
- **Hard-stop gates (`when: "before"`):** Each demo with one or more `before` steps gets one bold stop-gate on the flow line just before the card: a solid amber rounded rectangle (`#B45309` with white text and pause bars; lighter amber with dark text on the dark theme) labelled with the step kind (`APPROVAL`, `DECISION`, `MANUAL`) or `N STOPS` when there are several. The incoming line stops at the gate and a short arrow continues from the gate into the card. For a merge target (2+ incoming edges) the single gate sits between the join dot and the card. A demo with no incoming edge (typically Phase 1) gets a short entry stub ending in the same gate at its left edge. Gutters, the post-join gap, and the Phase 1 left margin widen only where a gate needs room. Hovering shows each `before` step's kind, summary, reason and owner; clicking opens the demo's tray.
- **If-needed markers (`when: "if-needed"`):** These do not block the arrow. A dashed amber pill hangs below the card's bottom edge, joined by a short dashed tick, labelled `if needed · <kind>` or `if needed · N`. Lanes and stacked gaps gain room below such cards only when needed. Hovering shows the summary, trigger reason and owner; clicking opens the demo's tray.
- **Header stoppage count:** When any demo has `human_steps[]`, a pill left of the legend shows miniature hard-stop and if-needed icons and a count such as `3 hard stops · 4 if needed` (singular `1 hard stop`; a zero half is omitted). In HTML it links to `#human-gates`. Maps without `human_steps[]` show no count and render exactly as before.
- **Epic closure footer:** An optional `closure` object renders as a dashed block below the slice grid (and below the Shared Contract is not affected). It shows the title (and owner), each criterion, one automated check and one human confirmation. Text wraps fully; the validator enforces the schema length limits so nothing overflows. It is not a lane or a demo and has no edges.
- **Right-side demo tray:** Clicking a card opens the demo details in a tray fixed to the right edge of the page; the tray overlays the page, and the map keeps its position, size, and scroll position when the tray opens and closes. Clicking outside the tray or pressing Escape closes it. The tray heading reads "What you should expect from this demo", and a **Demo Type** section explains the label in plain words. For User-facing demos it lists what a person can see (from `user_sees`, or the action summary) and says that being User-facing does not make work wait for anyone to look at it.
- **Embedded map data:** The rendered HTML keeps the raw, unmutated map JSON in `<script id="map-data">` (it passes `validate` unchanged) and places derived per-demo `execution` and `execution_reasons` in a separate `<script id="map-derived">` block used by the demo tray.
- **Human gates & actions in the tray:** When a demo has `human_steps[]`, its tray lists "Verification actions" (the `actions[]` checks with their classification) and a separate "Human gates & actions" section with each step's kind badge, a when badge shown as a bold amber `Hard stop · Before` or a dashed amber `If needed`, summary, and optional reason and owner.
- **Human Gates & Actions table:** When any demo has `human_steps[]`, a table in the Shared Contract panel style appears below the map, under Shared Contract, with columns Demo, Kind, When, Needed (summary plus optional reason) and Owner. Rows stay in demo order so they follow the flow left to right; the When column uses the same bold `Hard stop · Before` and dashed `If needed` badges as the map. The table has `id="human-gates"`. Clicking a demo reference in it opens that demo's tray. The standalone SVG draws the same table. The table is omitted when no demo has `human_steps[]`.

## Progress Badges, Waiting List, and Sign-Off

On an approved Epic Map (`approval.state: "approved"`), each demo shows at most one 18px circular badge in the bottom-right corner inside its card (inset 6px from right and bottom; a crowded card always reserves this corner for the badge, shows as many `D`-number tags as fit followed by a `+N` tag, and lists every decision in its detail tray). Badges never change card size, layout, or arrow routing:

- **Completed (`completed: true`):** green check mark. When `sign_off` is present, the check's `<title>` and `aria-label` and the card's `aria-label` include the sign-off summary (e.g. `Signed off by Maya Chen for the stakeholder team, 22 Dec 2026`).
- **In progress (`progress.state: "in_progress"`):** blue half-filled circle glyph (`colors.progress.inProgress`).
- **Waiting (`progress.state: "waiting"`):** purple hourglass glyph (`colors.progress.waiting`), visually distinct from amber stop-gates and dashed if-needed markers. Accessible label: `Demo N waiting on <waiting_on>: <reason>` (with fixed `since` date when set).
- **Not started:** no badge.

Theme & accessibility:
- `colors.completion` and `colors.progress` (`inProgress`, `waiting`) are defined in `default`, `paper`, and `dark` themes with built-in light/dark fallbacks and enforced WCAG 2.1 contrast >= 4.5:1.
- Never color alone: each state has a distinct shape, `<title>`, `role="img"`, and accessible label on both badge and card.

Header & below-the-map sections:
- **Header count:** extends the progress pill to include non-zero counts, e.g. `9/18 demos done · 3 in progress · 2 waiting`. Zeros are omitted; when only `completed` is used, the exact string `N/M demos done` is preserved. In HTML, clicking the waiting count jumps to the **Waiting** section.
- **Page order:** Visual map -> **Intent** -> **Waiting** (omitted when nothing is waiting) -> **Decisions** -> **Defined terms** -> **Edge cases** -> **Shared Contract** -> **Human Gates & Actions** -> **Cold-read check**. Each section is omitted when it has nothing to show.
- **Waiting table (HTML and standalone SVG):** columns `Demo`, `Waiting on`, `Reason`, `Since`, sorted longest waiting first (oldest `since` first, entries without `since` last). In HTML, clicking any row selects and scrolls to that demo card.
- **Detail tray (HTML):** displays the progress badge and callout (state, waiting on, reason, fixed date `since`) and any `sign_off` summary and note. Dates are always formatted deterministically as fixed dates (e.g. `22 Dec 2026`), never relative phrases.
- **Compatibility:** unapproved maps draw no badges or Waiting section.

## Handoff Sections
- **Defined terms** (`Term`, `Definition`) and **Edge cases** (`Case`, `Expected behavior`, `Applies to`) render below **Decisions** in HTML and standalone SVG. Edge cases that apply to a demo also appear in its HTML tray.
- **Shared Contract details:** the table row keeps the short summary. Notes, the `schema_url` link, and the full `schema` sit in a full-width block under that row. HTML uses an expandable **View full schema** block; standalone SVG prints the whole schema in monospace, wrapping long lines without dropping text.
- **Cold-read check** renders last, with the version covered, date, reader, and each guess's location, question, and resolution.
- **Narrow standalone SVGs:** when a map is narrower than the tables below it, the canvas widens so those tables are not clipped. The map drawing itself keeps its size and position.
- None of these change card size, layout, or arrow routing. All text from the data is escaped.

## Independence Reasons (v0.9.0)
- When a demo has `independent_because`, its HTML detail tray shows an **Independent because** block above the sample output. The text is escaped.
- Nothing is drawn on the cards, so card size, layout, and routing are unchanged. Maps with no `independent_because` produce byte-identical HTML and SVG.
