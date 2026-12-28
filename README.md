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

![Intent Map example showing parallel slices, stop-the-line human gates, Intent, and the unified Decisions table](docs/intent-map-example.png)

---

## Why Intent Map?

Most teams try to control AI coding agents by piling on more guardrails, longer rules, and tighter step-by-step checklists.

Guardrails tell an agent what *not* to do. They don't show either of you what you're actually trying to build.

Intent Map flips the workflow: **make the intent visible first, align on observable outcomes, then let agents build.**

- **Every card is a demonstrable chunk (a demo), not a ticket.** No internal engineering tasks or code layers — every box describes completed work that can be demonstrated as done, with a value statement, walkthrough, sample output, and pass/fail criteria.
- **Parallel slices for real throughput.** Work splits into independent dependency chains called slices, with explicit behavioral boundaries and a **Shared Contract** table, so multiple agents can build simultaneously without stepping on each other.
- **Merge points where slices converge.** Serial dependencies create phases of work. When multiple slices converge on a demo, their lines meet at a merge point and a new slice begins, so you can see exactly which earlier demos it needs.
- **Demos and human-required work kept apart.** `DETERMINISTIC` and `INTERACTIVE` describe how completed work is verified. Approvals, decisions, manual actions, and acceptance are separate work stoppages and never change that classification.
- **Visual map first, then Intent, then Decisions.** The map always renders first, followed by the **Intent** block and one **Decisions** table listing every decision with its dependencies and expected input.
- **Front-loaded phases, no idle gaps.** Demos schedule automatically as early as their dependencies allow.
- **Built for alignment, not one-shot generation.** A mandatory **Revision Loop** treats the first render as a draft for discussion — split slices, reclassify demos, adjust edges, and re-render deterministically until the map matches your intent.

Works for a single cohesive outcome (**Epic Map**) or multi-epic efforts (**Initiative Map**).

---

## Demos vs. Human-Required Work

An Intent Map keeps two different kinds of human involvement apart.

**Demos are where completed work is demonstrated as done.** Every demo is classified by how that finished work is verified:

- **`DETERMINISTIC`** — verified automatically by a CLI command, API call, or test suite.
- **`INTERACTIVE`** — completed work that still requires a human to look at, click through, or exercise a UI or other surface to verify it works.

**Human-required work and decisions are work stoppages or plan-level choices.** They are not demos, and they do **not** change a demo's `DETERMINISTIC` / `INTERACTIVE` classification.

| Item | What it is | Where it lives | How it appears |
|---|---|---|---|
| **Demo · `DETERMINISTIC`** | Completed work verified automatically by a CLI command, API call, or test suite | Demo `actions[]` | Demo card with the `DETERMINISTIC` pill |
| **Demo · `INTERACTIVE`** | Completed work a human must look at, click through, or exercise in a UI or other surface to verify | Demo `actions[]` | Demo card with the `INTERACTIVE` pill |
| **Plan-level decision** | A decision with no inline dependencies that must be answered before the map can be approved | `upfront_decisions[]` | Numbered `D1`, `D2`, ... in the **Decisions** table with `None (upfront)` dependencies; an answered decision shows a `D`-tag on the demo(s) it applies to, with no stop-gate |
| **In-line decision** | A decision whose required input comes from an earlier demo's output | `human_steps[]`, `kind: "decision"` | In-line stop-the-line gate, or a dashed `if-needed` marker; no `D`-number; listed in the same **Decisions** table with its dependencies and expected input |
| **Approval** | An explicit human go-ahead required before high-impact work starts | `human_steps[]`, `kind: "approval"` | Bold hard-stop gate on the flow line before the demo, or a dashed `if-needed` marker |
| **Manual action** | A step an agent cannot perform because it lacks access, credentials, or permissions (for example, installing an app or completing a web-UI confirmation) | `human_steps[]`, `kind: "manual-action"` | Bold hard-stop gate before the demo, or a dashed `if-needed` marker for a conditional fallback |
| **Acceptance** | Sign-off on completed work before moving forward | `human_steps[]`, `kind: "acceptance"` | Pauses the flow at an `ACCEPTANCE` stop-gate by default; if marked `skippable` with a recorded `risk_acknowledged`, no gate is drawn and the acknowledged risk is recorded |

Approvals, in-line decisions, manual actions, and acceptance steps are also listed in the **Human Gates & Actions** table below the map.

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

# Mark demos completed on an approved map (clears progress; INTERACTIVE demos require --signed-off-by)
python3 cli/map.py complete my-map.json --demo d1
python3 cli/map.py complete my-map.json --demo 2 --signed-off-by "Maya Chen" --on-behalf-of "the stakeholder team"

# Track live in-progress and waiting demos (--clear removes progress)
python3 cli/map.py progress my-map.json --demo d3 --state in_progress
python3 cli/map.py progress my-map.json --demo 4 --state waiting --on "Finance operations" --reason "Confirm the daily refund cap"

# Check theme tokens and WCAG >= 4.5 contrast
python3 cli/map.py check-theme default

# Upgrade legacy v1 YAML / v2 JSON maps
python3 cli/map.py convert old-map.yaml --out new-map.json

# Run the test suite
python3 -m unittest discover -s tests -v
```

---

## Reading a Map

**Page order:** the **visual map** always comes first, followed by **Intent**, then **Decisions**, then the **Shared Contract**, then **Human Gates & Actions**.

- **Columns are phases.** Each phase column is one demo wide, and demos are scheduled as early as their dependencies allow.
- **Rows are slices.** Parallel demos in the same slice and phase stack vertically.
- **Merge points show where slices converge.** Only the lines that feed the same demo meet at a merge point, and the slice that begins there stays vertically centered on the slices that feed it.
- **Click any demo** to open its details in a tray on the right: the walkthrough, value statement, sample output, what you should expect from the demo, and any human steps around it.
- **`D`-number tags** on a demo card point to a plan-level decision. An answered decision shows a solid `D1` tag; an open one shows a dashed `D1?` tag. In HTML, clicking a tag jumps to that decision's row.
- **Bold hard-stop gates** (`APPROVAL`, `DECISION`, `MANUAL`, `ACCEPTANCE`, or `N STOPS`) sit on the flow line before a demo (`before`).
- **Dashed `if-needed` markers** hang below a card for conditional human steps that pause the work only if triggered.
- **Live progress badges on approved maps.** Each card shows at most one corner badge: a **green check** for completed demos (`demos[].completed: true`, with optional `sign_off` details in the detail tray), a **blue half-filled circle** for `in_progress`, a **purple hourglass** for `waiting` (blocked on someone outside the map, distinct from amber stop-gates), and no badge for not started. The header summarizes active counts (e.g. `2/6 demos done · 1 in progress · 2 waiting`), and when any demo is waiting, a **Waiting** table appears below **Intent** and above **Decisions** (longest waiting first; clicking a row in HTML jumps to its card). See `examples/order-refunds-progress.json` for a full showcase.
- **Clickable header counts** summarize decisions (for example `1 open decision · 2 inline`) and stoppages (for example `5 hard stops · 2 if needed · 1 skipped risk`), and link to the **Decisions** and **Human Gates & Actions** tables.
- **Closure criteria**, when a map defines them, appear as a dashed footer below the map.
- **Intent** states the outcome the map is meant to deliver.
- **Decisions** lists every decision for the map — plan-level `D`-numbered decisions and in-line decisions — with its status, dependencies, expected input, the demo it applies to, and its owner.
- **Shared Contract** records the shared inputs between slices, with an owner and its consumers.
- **Human Gates & Actions** lists every approval, decision, manual action, and acceptance step, with its kind, when it applies, and its owner.

---

## How the Revision Loop Works

The first map is a draft to react to, never a final decree:

1. **Review the rendered map** — click through demos, check the **Decisions**, **Shared Contract**, and **Human Gates & Actions** tables, and spot missing edges or slices that should split or merge.
2. **Give targeted feedback** — e.g., *"Split Slice 2 into auth and billing, and mark Demo 4 interactive."*
3. **Patch only what changed** — untouched slices and stable IDs stay intact, `derive` recalculates phases if dependencies shifted, `version` increments, and HTML/SVG re-renders deterministically. Recording or clearing `completed`, `progress`, or `sign_off` is progress, not a plan change, so it neither increments `version` nor resets approval.
4. **Repeat until aligned** — answer any open plan-level decisions before approving the map, then hand each slice to an agent (or a fleet) and let them run.
5. **Track progress on the approved map** — record active work and external blockers with `cli/map.py progress`, mark finished demos with `cli/map.py complete` (adding `--signed-off-by` for interactive demos), and re-render.

---

## Accessible by Default

Every rendered HTML map targets **WCAG 2.1 AA**:

- Clean `<h1>`–`<h3>` heading hierarchy and semantic landmarks
- SVG `<title>` and `<desc>` summaries plus descriptive `aria-label`, `aria-expanded`, and `aria-controls` on every demo card
- Full keyboard navigation (`Tab` in demo order, `Enter` / `Space` to inspect, `Escape` to close and return focus) with high-contrast 3px `:focus-visible` rings
- `aria-live="polite"` detail panel, captioned **Decisions**, **Shared Contract**, and **Human Gates & Actions** tables with `<th scope="col">`, `prefers-reduced-motion` support, and automated WCAG ≥ 4.5 contrast checks across all themes

---

## Repository Layout

```text
intent-map/
├── SKILL.md        # Portable agent skill instructions
├── cli/map.py      # Single CLI entrypoint (validate, classify, derive, convert, complete, render, check-theme)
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
