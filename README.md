<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/intent-map-lockup-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/logo/intent-map-lockup-light.png">
    <img alt="Intent Map" src="docs/logo/intent-map-lockup-light.png" width="320">
  </picture>
</h1>

**Intent made visible.**

Turn any PRD, GitHub issue, or rough conversation into an interactive, visual build map that breaks the work into demonstrable chunks called demos and dependency chains called slices — where serial dependencies create phases of work, and when multiple slices converge, it creates a merge point where a new slice begins — before a single line of code gets written.

A portable, zero-dependency skill for **Claude**, **Cursor**, **Gemini**, and **Grok**.

**The agent owns the breakdown.** Any agent that picks up this skill is responsible for generating the work breakdown itself. The skill tells it how to document that breakdown in a structured data contract so it renders consistently for users, whichever agent produced it.

![Intent Map example](docs/intent-map-example.png)

---

## Why Intent Map?

Most teams try to control AI coding agents by piling on more guardrails, longer rules, and tighter step-by-step checklists.

Guardrails tell an agent what *not* to do. They don't show either of you what you're actually trying to build.

Intent Map flips the workflow: **make the intent visible first, align on observable outcomes, then let agents build.**

- **Every card is a demonstrable chunk (a demo), not a ticket.** No internal engineering tasks or code layers — every box describes completed work that can be demonstrated as done, with a value statement, walkthrough, sample output, and pass/fail criteria.
- **Parallel slices for real throughput.** Work splits into independent slices with explicit behavioral boundaries and a **Shared Contract** table, so multiple agents can build simultaneously without stepping on each other. Slices never depend on each other directly; shared inputs are recorded in the Shared Contract with an owner and its consumers.
- **Per-target merge points.** When a demo needs two or more earlier demos, their lines run straight out of their own slice and converge into one small merge point just left of that demo, followed by a single arrow into it. Lines from the same demo stay separate so each one can be traced. Work that genuinely needs several slices finished goes after the merge points, in the next slice, which stays vertically centered on the slices that feed it.
- **Automated vs. human checks separated up front.** Every demo is strictly classified as `DETERMINISTIC` (machine-verifiable CLI, API, or test suite) or `INTERACTIVE` (requires human eyes, UI clicks, or judgment).
- **Visual map first, then Intent, then unified Decisions.** The visual map (phases, slices, demos, flow lines, and closure) always renders first, followed immediately below by the **Intent** block and a unified **Decisions** table. Root-level `upfront_decisions[]` records plan-level decisions (`D1`, `D2`, ..., showing `None (upfront)` for dependencies) that must be answered before the map is approved, while in-line `human_steps[]` decisions (`kind: "decision"`) appear in the same **Decisions** table with their dependencies and `expected_input`. Answered upfront decisions show their `D`-number tag on the demos they apply to. A map marked approved while any upfront decision is still open fails validation. `human_steps[]` also supports `acceptance` steps, which pause the flow at an `ACCEPTANCE` stop-gate unless marked `skippable` with a recorded `risk_acknowledged`.
- **Demos show finished work; human gates stay separate.** A demo is where completed work is demonstrated as done, not where work gets approved or done by hand. Optional `human_steps[]` record approvals to start work, human decisions, and manual steps agents cannot do, shown as bold hard-stop gates on the flow line before a demo (`before`), dashed if-needed markers below the card, a stoppage count in the header, and a **Human Gates & Actions** table below the map, without changing the demo's `DETERMINISTIC` / `INTERACTIVE` classification.
- **Front-loaded phases, no idle gaps.** Demos schedule automatically as early as their dependencies allow.
- **Built for alignment, not one-shot generation.** A mandatory **Revision Loop** treats the first render as a draft for discussion — split slices, reclassify demos, adjust edges, and re-render deterministically until the map matches your intent.

Works for a single cohesive outcome (**Epic Map**) or multi-epic efforts (**Initiative Map**).

---

## Quick Start (Claude / Claude Code)

Install the skill into your Claude skills directory:

```bash
git clone https://github.com/BeerCanLabs/intent-map.git ~/.claude/skills/intent-map
```

Or unpack a release archive:

```bash
mkdir -p ~/.claude/skills/intent-map
tar -xzf intent-map.tar.gz -C ~/.claude/skills/intent-map --strip-components=1
```

Then prompt Claude naturally:

> "Use the `intent-map` skill to turn this PRD into a validated Intent Map and render the interactive HTML."

Claude reads `SKILL.md`, extracts the outcome and demos, classifies each demo, derives front-loaded phases, validates the JSON, and renders a self-contained HTML map you can click through and revise.

*(Adapters for **Cursor / Grok**, **Gemini**, and **GitHub Issues** live in [`adapters/`](adapters/).)*

---

## CLI Reference

Everything runs locally with **Python 3 standard library only** — zero external packages, zero API keys, byte-identical deterministic output.

```bash
# Validate a map against the schema and rules
python3 cli/map.py validate examples/webhook-delivery.json

# Verify DETERMINISTIC vs INTERACTIVE demo classifications
python3 cli/map.py classify --file examples/webhook-delivery.json

# Compute front-loaded ASAP phases and phase-ordered demo numbers
python3 cli/map.py derive my-map.json --out my-map.json

# Render self-contained interactive HTML (themes: default, paper, dark, or custom JSON)
python3 cli/map.py render examples/webhook-delivery.json --format html --theme default --out rendered/webhook-delivery.html

# Render static SVG
python3 cli/map.py render examples/webhook-delivery.json --format svg --theme default --out rendered/webhook-delivery.svg

# Check theme tokens and WCAG >= 4.5 contrast
python3 cli/map.py check-theme default

# Upgrade legacy v1 YAML / v2 JSON maps
python3 cli/map.py convert old-map.yaml --out new-map.json

# Run the test suite
python3 -m unittest discover -s tests -v
```

---

## Reading a Map

- **Columns are phases.** Each phase column is one demo wide, and demos are scheduled as early as their dependencies allow.
- **Rows are slices.** Parallel demos in the same slice and phase stack vertically.
- **Merge points show real dependencies.** Only the lines that feed the same demo meet at a merge point, so you can see exactly which demos a later demo needs.
- **Click any demo** to open its details in a tray on the right: the walkthrough, value statement, sample output, and what you should expect from the demo.
- **Closure criteria**, when a map defines them, appear as a dashed footer below the map.
- **Human gates & actions**, when a demo lists them, appear as bold stop-gates on the flow line before the demo (`before`) or dashed markers below the card (`if needed`), with a stoppage count in the header and the **Human Gates & Actions** table below the Shared Contract. Every human requirement is a work stoppage, never a badge inside a demo card.

---

## How the Revision Loop Works

The first map is a draft to react to, never a final decree:

1. **Review the rendered map** — click through demos, check the Shared Contract, and spot missing edges or slices that should split or merge.
2. **Give targeted feedback** — e.g., *"Split Slice 2 into auth and billing, and mark Demo 4 interactive."*
3. **Patch only what changed** — untouched slices and stable IDs stay intact, `derive` recalculates phases if dependencies shifted, `version` increments, and HTML/SVG re-renders deterministically.
4. **Repeat until aligned** — then hand each slice to an agent (or a fleet) and let them run.

---

## Accessible by Default

Every rendered HTML map targets **WCAG 2.1 AA**:

- Clean `<h1>`–`<h3>` heading hierarchy and semantic landmarks
- SVG `<title>` and `<desc>` summaries plus descriptive `aria-label`, `aria-expanded`, and `aria-controls` on every demo card
- Full keyboard navigation (`Tab` in demo order, `Enter` / `Space` to inspect, `Escape` to close and return focus) with high-contrast 3px `:focus-visible` rings
- `aria-live="polite"` detail panel, captioned Shared Contract table with `<th scope="col">`, `prefers-reduced-motion` support, and automated WCAG ≥ 4.5 contrast checks across all themes

---

## Repository Layout

```text
intent-map/
├── SKILL.md        # Portable agent skill instructions
├── cli/map.py      # Single CLI entrypoint (validate, classify, derive, convert, render, check-theme)
├── core/           # Stdlib-only classifier, scheduler, converter, and validator
├── render/         # Deterministic SVG & interactive HTML renderer + themes (default, paper, dark)
├── schemas/        # JSON schemas for Epic Maps, Initiative Maps, and themes
├── references/     # Breakdown rules, classification rubric, lanes/phases, visual spec
├── adapters/       # Thin setup guides for Claude, Cursor/Grok, Gemini, and GitHub Issues
├── examples/       # Fictional Epic Map and Initiative Map examples
├── docs/           # Example screenshot and brand/logo assets (docs/logo/ SVGs & PNGs)
└── tests/          # Unit test suite
```

---

## Built at BeerCanLabs

**Intent Map** is built and maintained by [BeerCanLabs](https://github.com/BeerCanLabs).
