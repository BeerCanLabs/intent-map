---
name: intent-map
description: Turn a PRD or conversation into a validated, visual Epic Map (or Initiative Map for 2+ epics) with dependency-bounded Slices, front-loaded Phases, strict DETERMINISTIC vs INTERACTIVE demo classification, and deterministic self-contained HTML/SVG rendering.
---

# Intent Map Skill

**Intent Map** (skill slug `intent-map`, canonical repo `BeerCanLabs/intent-map`) turns intended outcomes into maps. An Intent Map represents one of two map types:
- an **Epic Map** (`epic-map-v3`) for a single epic, or
- an **Initiative Map** (`initiative-map-v1`) for work spanning 2+ epics.

The map-type names `epic-map` and `initiative-map` stay unchanged, and legacy `epic-map` v1 YAML, v2 JSON, and the GitHub issue labels `epic-map:proposed` / `epic-map:approved` remain fully supported.

Turn a PRD, design doc, or freeform verbal/text conversation into a clear, stakeholder-ready **Epic Map** (or **Initiative Map** when work spans 2+ epics) that shows:
- **What** a real user or stakeholder can watch working at each step (**Demonstrations**)
- **Which** tracks can be built in parallel by independent agent teams (**Slices** + **Merge** rows)
- **When** each demo lands (**Phases**, computed by front-loaded ASAP longest-chain scheduling)
- **How** each demo is verified (**DETERMINISTIC** vs **INTERACTIVE**)

This skill is **100% portable** across Claude, Gemini, Grok, and Cursor. All validation, derivation, conversion, and rendering run locally via Python 3 standard library only (`python3 cli/map.py ...`, zero external dependencies).

---

## Step 1: Intake (PRD or Conversation)

Accept either:
- A structured PRD, GitHub issue, or design brief, **or**
- A rough verbal/text conversation where the stakeholder describes what they want.

Before drawing anything, extract:
1. **The Client-Facing Outcome** — one plain sentence naming *who* gets *what* observable capability when the epic ships. Never write internal engineering jargon ("refactor module X", "wire up hooks").
2. **Scope Check: Single Epic vs. Initiative**
   - **1 cohesive client-facing outcome** → build an **Epic Map** (`epic-map-v3`).
   - **2 or more independently shippable epics** sharing a larger goal → build an **Initiative Map** (`initiative-map-v1`) showing tracks, layers, and cross-epic dependencies, plus individual Epic Maps for each epic.
   - **Rule:** Initiative maps are **informational only** (`approval.required: false`). Approval always happens on each individual Epic Map.

---

## Step 2: Break Work into Demonstrations

Every card on an Epic Map is a **Demonstration** — something a stakeholder can actually watch run or click through, NOT an internal task or code layer.

For every Demo, write:
- `title`: Short, scannable title (ideally 3–6 words)
- `value_statement`: Plain-language reason this demo matters to the user/client
- `demo_line`: One-sentence summary of the demo
- `observable`: Concrete walkthrough of **what you see when you watch this demo**. For `INTERACTIVE` demos, explicitly name the **human action** and the **screen / UI surface**.
- `sample_output` *(optional, strongly recommended)*: Concrete CLI output, API payload, or step-by-step UI state transcript shown in the detail panel
- `acceptance_criteria` *(optional)*: Short bulleted list of pass/fail conditions
- `actions[]`: Ordered list of `{ kind: "do" | "see" | "assert" | "command", text: "..." }`

See `references/breakdown-rules.md` for good vs. bad demo examples.

---

## Step 3: Classify Execution (`DETERMINISTIC` vs `INTERACTIVE`)

Every Demo is classified strictly from its `actions[]` and `observable`:
- **`DETERMINISTIC`** — Every action is machine-verifiable without human eyes: CLI command, exit code, HTTP/API status & JSON payload, schema check, DB/file assertion, automated test suite.
- **`INTERACTIVE`** — *Any* action involves a browser/UI screen, clicking, typing, visual layout, audio/video, human judgment, or live human-in-the-loop sign-off.
- **Gray-area tie-breaker:** Whenever an action is ambiguous or could require human eyes, classify it as **`INTERACTIVE`**.

Verify your classification with:
```bash
python3 cli/map.py classify --file my-epic.json
```

See `references/classification.md` for the full decision table.

---

## Step 4: Derive Slices, Merge Rows, Edges & Front-Loaded Phases

1. **Slices (Lanes):** Group demos into parallel `slice` lanes that independent agent teams can implement concurrently without stepping on each other.
2. **Merge Rows:** When 2+ slices must join for end-to-end integration or release verification, add a `merge` lane with `span: [1, N]` (wait bar across earlier phases) and `span_label`.
3. **Edges:** Connect prerequisite demos with `{ from, to, label, intent }`, where `intent` states the exact **behavioral boundary** (what the upstream demo proves or supplies that the downstream demo relies on).
4. **Shared Contract *(optional)*:** When multiple slices share a filename, schema, endpoint, or type name, list it in `shared_contract[]` (`name`, `kind`, `value`, `owner_slice`, `consumers[]`).
5. **Front-Loaded Phases (ASAP):** Every demo sits in `phase = 1` if it has no incoming edges, or `phase = 1 + max(dep.phase)` otherwise. Never leave idle gaps. Number demos `1..N` in strict phase order (`(phase, lane_index, id)`).

Compute phases and demo numbers automatically:
```bash
python3 cli/map.py derive my-epic.json --out my-epic.json
```

See `references/lanes-phases-initiatives.md` and `references/data-contract.md`.

---

## Step 5: Validate & Render Deterministic HTML / SVG

Always validate before rendering or presenting to a stakeholder:
```bash
python3 cli/map.py validate my-epic.json
python3 cli/map.py render my-epic.json --format html --theme default --out my-epic.html
```

Useful CLI flags:
- `--theme default` *(default)* | `paper` | `dark` | `/path/to/custom-theme.json`
- `--format html` *(interactive click-to-expand, zero external dependencies)* | `svg` *(byte-identical static vector)*
- `--no-pills` (hide `INTERACTIVE`/`DETERMINISTIC` badges)
- `--no-title` (embed cleanly inside another page)
- `python3 cli/map.py convert old-v1.yaml --out new-v3.json` (upgrades v1 YAML/JSON or v2 JSON to `epic-map-v3`)
- `python3 cli/map.py check-theme default` (verifies theme tokens & WCAG ≥ 4.5 badge contrast)

See `references/visual-spec.md` for visual standards and theme tokens.

---

## Step 6: Revision Loop (mandatory)

A first render is a **draft for discussion**, never the final map. Iterative human revision is a required part of this skill:

1. **Present & invite targeted feedback.** Show the rendered HTML (and the JSON) to the human stakeholder and explicitly ask for targeted feedback, for example:
   - Should any slice be **split** or **merged**?
   - Should any demo's **classification** (DETERMINISTIC / INTERACTIVE) change?
   - Are the **dependencies / edges** right (missing, wrong direction, wrong intent)?
   - Should any **value statement**, walkthrough, sample output or acceptance criteria be reworded?
   - Are the **shared contract** entries correct and complete?
2. **Patch only what changed.** Apply the feedback to the existing JSON, editing ONLY the affected slices, demos, edges, contracts or text. Preserve every untouched slice, demo and ID exactly as it was (do not renumber or rename stable `id`s).
3. **Re-derive when dependencies change.** If edges, lanes or demo placement changed, run
   ```bash
   python3 cli/map.py derive my-epic.json --out my-epic.json
   ```
   so front-loaded phases and phase-ordered demo numbers stay accurate.
4. **Bump the revision.** Increment the top-level `version` by 1. If `approval.state` was `approved`, reset it to `proposed` — any change reopens review.
5. **Re-validate and re-render.**
   ```bash
   python3 cli/map.py validate my-epic.json
   python3 cli/map.py render my-epic.json --format html --theme default --out my-epic.html
   ```
   Fix every validation error before showing the map again.
6. **Repeat** steps 1–5 until the human explicitly approves the map. Summarize what changed in each revision (which slices/demos/edges/contracts) so the stakeholder can review just the delta.

See `references/breakdown-rules.md` for the revision checklist.
