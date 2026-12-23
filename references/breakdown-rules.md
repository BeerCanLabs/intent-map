# Breakdown Rules: Outcome → Demonstrations

## 1. Client-Facing Outcome
Every Epic Map starts with a single `outcome` sentence describing the observable capability delivered to a real user, adopter, or operator.

**Good:**
> "An adopting team installs the SDLC packages, registers their own product team and role authority in the Product Portal, and packs clean skills with zero vendor or personal hardcoding."

**Bad (rejected by validator):**
> "Refactor repository layout and wire up portal authority hooks."

## 2. Demonstrations, Not Tasks
Each node on an Epic Map is a **Demonstration** — an observable proof that a slice of value works.

| Internal Task (Avoid) | Demonstration (Use) |
|---|---|
| "Add SQL migration for roles table" | "Register team and route authority" |
| "Write allowlist parser" | "Define the ship boundary" |
| "Update unit tests" | "Neutralize test fixtures & pass full suite" |

## 3. Required Demo Fields
- `title`: 3–6 words, scannable on a card
- `value_statement`: Why this demo matters to the user/adopter
- `demo_line`: One-sentence summary
- `observable`: Step-by-step description of **what you should expect from this demo**. For `INTERACTIVE` demos, explicitly name the **human action** (click, type, open) and the **screen/UI surface**.
- `actions[]`: Concrete list of 6-field action objects: `{ id, summary, driver, execution, surfaces, intervention }` (`driver`: `harness-driven` | `human-driven`; `execution`: `DETERMINISTIC` | `INTERACTIVE`; `surfaces`: subset of `api`, `config`, `ui`, `console`, `badge`, `message`, `display`; `intervention`: `none` | `person`; optional `ambiguous`, `human_eyes`).
- Optional but strongly recommended: `sample_output` (verbatim CLI output, API JSON, or UI state walkthrough) and `acceptance_criteria[]`.

## 4. Behavioral Edges & Shared Contracts
- Every edge has `label` (short noun phrase) and `intent` (why the downstream demo depends on the upstream demo's behavior).
- When two parallel slices share a filename, JSON schema, route, or symbol name, record it in `shared_contract[]` with `owner_slice` and `consumers[]`.

## 4b. Slice Consolidation Rules (2–5 Parallel Slices, Never 1-Demo-Per-Story)
- A **Slice** is an independent **parallel agent-team lane**, not a wrapper around a single story.
- Target **2–5 parallel `slice` lanes** plus **1 optional post-merge slice** (a lane with `kind: "merge"`, rendered and labelled as the next numbered slice) where slices converge.
- When an epic has **10–15 stories**, group sequential or tightly coupled stories into the same slice across Phases 1..N (e.g., Slice 1: Auth & Core API, Slice 2: CLI & Release Bundle, Slice 3: CDN & Hosting, Merge 1: Cutover & Verification).
- **Anti-pattern:** Creating 12–15 lanes with 1 demo each produces a giant diagonal staircase with no real parallel team boundaries. `core/validate.py` emits a warning when an Epic Map has >6 slices or mostly 1-demo slices.

## 4c. Slice Independence (Hard Validation Rule)
- **A slice is independent from other slices — that is its defining character.**
- Every `slice` lane starts in **Phase 1** and runs in parallel with all other slices, coordinated up front by the **Shared Contract** (agreed file schemas, API contracts, manifest fields, env vars) — NOT by waiting on another slice to finish.
- Cross-slice edges (`slice-A -> slice-B`) and `merge -> slice` edges are **illegal**; `core/validate.py` rejects them as **hard errors**, and also rejects any `slice` lane whose first demo is in Phase > 1.
- Allowed edges: `slice-X -> slice-X` (serial chain within one independent slice), `slice-X -> merge-Y` (slices converging into the post-merge slice), `merge-Y -> merge-Z`.
- If you are tempted to draw a waterfall / Gantt-chart staircase (Slice 1 in Phase 1 → Slice 2 in Phase 2 → Slice 3 in Phase 3 …), **stop**: either those demos belong in one slice, or define the Shared Contract so each slice can build and demo independently in Phase 1 against fixtures/stubs, then converge in a **post-merge slice**.
- Consolidating slices must never turn independent slices into a sequence: 2–5 consolidated slices still each start in Phase 1.
- **Merge integration rule:** While parallel slices build independently against the Shared Contract, Merge cutover/verification demos MUST carry explicit dependency edges from every slice they integrate (an orphan slice with no path to Merge is a hard validation error), and `span_label` must accurately match the actual incoming slice dependencies.

## 5. Revision Loop Checklist (mandatory)
Present every rendered map to the human stakeholder and invite targeted feedback. For each round of feedback:
- [ ] Patch ONLY the affected slices, demos, edges, shared-contract entries or text in the existing JSON; keep untouched slices and all stable `id`s unchanged.
- [ ] If dependencies changed, re-run `python3 cli/map.py derive <file> --out <file>`.
- [ ] Bump top-level `version` by 1; if `approval.state` was `approved`, set it back to `proposed`.
- [ ] Re-run `python3 cli/map.py validate <file>` (0 errors) and re-render HTML/SVG.
- [ ] Tell the stakeholder exactly what changed, then repeat until they approve.

Typical feedback and the minimal patch:
| Feedback | Patch only |
|---|---|
| "Split Slice 2" / "Merge slices 2 and 3" | The affected `lanes` and the `lane_id` of their demos; edges only if dependencies change |
| "Demo 4 should be Interactive" | That demo's `actions[]` driver/surfaces (classification is derived from actions) |
| "Demo 5 also needs Demo 3" | Add/adjust that one edge (`label` + `intent`), then derive |
| "Reword the value statement" | That demo's `value_statement` |
| "Add the shared tier key" | One `shared_contract[]` entry |

## 6. Deterministic Breakdown Decisions

The agent owns the breakdown; these rules make two agents reach the same map from the same input. Apply them in the order given in `SKILL.md` section 0b.

### 6.1 Shared input: Shared Contract entry or dependency edge?
Ask: *Can the consuming slice build and demo its work against an agreed interface, schema, config, or artifact contract, using fixtures or stubs, without the producing slice being finished?*
- **Yes** → record the shared input in `shared_contract[]` (`name`, `kind`, `value_or_signature`, `owner_slice`, `consumers[]`). **No edge.**
- **No**, because the consuming demo needs the producing demo's actual running result → the two demos are one chain: put them in the **same slice** and add an edge inside that slice.
- **No**, because the consuming demo is integration/cutover/end-to-end verification that needs several slices finished → it belongs in the post-merge slice, with edges from each slice it integrates.

A dependency edge is only for a demo that cannot be shown until another demo in the **same slice** is done, or for feeding a post-merge demo. Encoding shared inputs as cross-slice edges is wrong: it forces extra merge bands and breaks slice independence.

### 6.2 Slice boundaries
- A slice is a **dependency-bounded chain** that one agent team can carry independently.
- Split into separate slices when chains can proceed in parallel against contracts.
- Keep demos in one slice when each needs the previous demo's result.
- Tie-breaker: when unsure, separate the demos if an agreed contract is enough for the later one; otherwise keep them together.

### 6.3 Post-merge slice
- Only work that genuinely requires several slices to be finished goes after the merge point, as the next slice.
- Do not create a post-merge slice just because slices share contracts.
- A demo that depends only on its own slice's chain stays in that slice, even if it looks like a final check.

### 6.4 One Epic Map vs Initiative Map
- One cohesive outcome = one Epic Map.
- Use an Initiative Map only when the work is genuinely several epics that together deliver a larger outcome.
- Do not split one epic into an initiative just because it has several parallel slices or touches several components. Tie-breaker: when unsure, keep one Epic Map.

### 6.5 Phases
- Longest dependency chain within a slice: `phase = 1` with no incoming edges, else `1 + max(dependency phases)`.
- Independent work is front-loaded to Phase 1.

### 6.6 Self-check before rendering
- [ ] No cross-slice edges except into the post-merge slice.
- [ ] Every shared input used by another slice appears in `shared_contract[]`.
- [ ] Parallel slices start in Phase 1 unless their own chain says otherwise.
- [ ] The post-merge slice holds only demos that need several slices finished.
- [ ] One cohesive outcome is one Epic Map.
