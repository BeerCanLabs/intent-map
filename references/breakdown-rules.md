# Breakdown Rules: Outcome → Demonstrations

## 1. Client-Facing Outcome
Every Epic Map starts with a single `outcome` sentence describing the observable capability delivered to a real user, adopter, or operator.

**Good:**
> "An adopting team installs the SDLC packages, registers their own product team and role authority in the Product Portal, and packs clean skills with zero vendor or personal hardcoding."

**Bad (rejected by validator):**
> "Refactor repository layout and wire up portal authority hooks."

### Naming the Epic or Initiative
Give the Epic Map a sentence-case title that names its outcome and starts with a verb, in 3–7 words and at most 50 characters: "Notify members when library holds arrive". Give an Initiative Map a short noun phrase for the bigger outcome, in 2–7 words and at most 50 characters: "Self-serve service catalog". Leave version numbers, ticket numbers or IDs, and dates out of both. Name one outcome rather than a list. See `references/data-contract.md` for which findings are errors and which are warnings.

## 2. Demonstrations, Not Tasks
Each node on an Epic Map is a **Demonstration** — an observable proof that a slice of value works.

| Internal Task (Avoid) | Demonstration (Use) |
|---|---|
| "Add SQL migration for roles table" | "Register team and route authority" |
| "Write allowlist parser" | "Define the ship boundary" |
| "Update unit tests" | "Neutralize test fixtures & pass full suite" |

## 2b. A Demo Shows Work Done; It Is Not Where Work Is Done
A demo is **not** the place where work is done; it is where completed work is **demonstrated as done**. Its `actions[]` are the checks that prove the finished outcome. Human touchpoints look similar but mean different things. The map has four layers: `upfront_decisions[]` (answered before the map is approved), `human_steps[]` (stop-the-line gates and fallbacks during execution), `actions[]` (proof of completed work), and `closure` (final check and sign-off). The touchpoints below map onto those layers:

1. **Demonstrating a result people see** — the finished result is something people see or experience in normal use. This is a demo action: put it in `actions[]` with `user_facing: true`, which makes the demo User-facing. It does not pause work.
2. **Final sign-off on the completed epic** — a stakeholder confirms the whole epic after reading the verification summary. This belongs in `closure.confirm`. Do not repeat it as a trailing "show the stakeholder the results" action in the last demo.
3. **Approval to start work, or a human decision during execution** — a person gives the go-ahead before risky or irreversible work runs, or makes a call that comes up while the work runs. Record it in the demo's `human_steps[]` with `kind: "approval"` or `kind: "decision"`.
   - **Upfront decisions** are different: a plan-level coordination or policy decision that must be answered *before the map is approved*, such as agreeing a freeze or maintenance window, choosing a fallback identity policy, or fixing a scope boundary. Record it in the root-level `upfront_decisions[]`. Never place such a decision as a Phase 1 stop-gate on a read-only demo. A decision whose required input comes from a prior demo's output is not an upfront decision either: record it as an in-line `human_steps[]` decision (`when: "before"`, or `"if-needed"` if conditional) on the demo that needs it.
5. **Acceptance** — a person signs off that a result is acceptable before work moves on. Record it in `human_steps[]` with `kind: "acceptance"`. It is a stop-gate by default; set `skippable: true` with `risk_acknowledged` only when the stakeholder accepts continuing without that sign-off. Never add one just because a demo is User-facing.
4. **Human action required where agents cannot act** — an elevated or UI-only confirmation, a missing permission scope, or a step in an external system. Record it in `human_steps[]` with `kind: "manual-action"`.

A user-facing result (1) and the final epic sign-off (2) are not the same as human approval to do work (3) or human intervention required where agents cannot act (4). Every human requirement is a work stoppage, so it is never drawn as a casual badge inside a demo card: `before` steps render as bold hard-stop gates on the flow line just before the demo, and `if-needed` steps render as dashed markers below the card. `human_steps[]` never changes the `USER_FACING` / `SYSTEM` classification, which comes from `actions[]` only.

Example, from a fictional payment-service cutover:

| Instead of putting this in `actions[]` | Record it as |
|---|---|
| "Get explicit approval to transfer ledger ownership" | `human_steps[]`: `kind: "approval"`, `when: "before"` |
| "Agree the maintenance window with the support team" (must be settled before the plan is approved) | `upfront_decisions[]`: a question with optional `options` and `owner` |
| "Confirm the transfer in the admin console if an elevated confirmation is required" | `human_steps[]`: `kind: "manual-action"`, `when: "if-needed"` |
| "Show the stakeholder the verification results and runbook" (last demo) | Nothing new: covered by `closure.confirm` |
| "Recent receipts appear in the merchant portal" | Stays in `actions[]` with `user_facing: true` (`USER_FACING`) |

## 3. Required Demo Fields
- `title`: 3–6 words, scannable on a card
- `value_statement`: Why this demo matters to the user/adopter
- `demo_line`: One-sentence summary
- `observable`: **One plain sentence** saying what the person sees in **what you should expect from this demo**. For User-facing demos, name what a person sees or experiences and where (screen, email, notification, command-line tool, and so on). Keep it short, at most 250 characters, and put the detail (steps, data, edge cases, pass/fail conditions) in `acceptance_criteria`, or in `sample_output` when it shows the end result. `validate` warns when `observable` is longer than 250 characters. On a newly authored map (`"handoff": "v1"`) it refuses the map when `observable` is longer than 1,000 characters; maps without the marker only get a warning, so existing maps keep validating.
- `actions[]`: Concrete list of action objects: `{ id, summary, user_facing, user_sees?, execution }` (`user_facing`: boolean; `user_sees`: what a person sees, only when `user_facing` is true; `execution`: `USER_FACING` | `SYSTEM`). See `references/classification.md`.
- `sample_output` (required on new maps marked `"handoff": "v1"`): a concrete example of the end result, such as example data, a record, a manifest, or a step-by-step screen walkthrough. Empty and placeholder values are rejected.
- Recommended: `acceptance_criteria[]` that describe the checkable result rather than restate a decision.
- `independent_because` (required on new maps marked `"handoff": "v1"` for each demo stacked in parallel with another demo in the same lane and phase, unless a dependency arrow joins them): one line, 15 to 240 characters, saying why this demo can be shown without the others in the stack finished. See section 4d.
- Optional: `human_steps[]`, a list of `{ id, kind, when, summary, reason?, owner? }` entries for approvals, decisions and manual actions around the demo (see section 2b). `id`s must be unique within the demo.

## 4. Behavioral Edges & Shared Contracts
- Every edge has `label` (short noun phrase) and `intent` (why the downstream demo depends on the upstream demo's behavior).
- When two parallel slices share a filename, JSON schema, route, or symbol name, record it in `shared_contract[]` with `owner_slice` and `consumers[]`.
- Keep `value_or_signature` as a short summary and put the full contract in `schema` (JSON or text such as YAML, SQL, or protobuf) or link it with `schema_url`. Never shorten a contract to fit the drawing.
- Record terms that could be read more than one way in `defined_terms[]`, with definitions precise enough to apply. Record boundaries, exclusions, and partial matches in `edge_cases[]`.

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

## 4d. Parallel Demos in the Same Lane and Phase (v0.9.0)
- A **parallel stack** is a `(lane, phase)` cell with 2 or more demos. They are drawn stacked vertically in that lane's row and phase column.
- Each demo in a stack must either have a dependency arrow to or from another demo in the same stack, or declare `independent_because`: one line saying why it can be shown without the other demos in the stack finished.
- Because phases are front-loaded from the edges, an arrow between two demos puts the dependent demo in a later phase, so after `derive` the two are no longer stacked. In practice a stack is resolved either by adding the missing dependency or by giving each demo its reason.
- If a demo needs another demo in its stack finished before it can be shown, add the edge. Do not write a reason that hides a real dependency.
- Shared files, shared modules, or possible merge conflicts do not make one demo depend on another; a reason may say so.
- Demos in the same phase in different lanes are not a stack. Slices remain independent of each other and coordinate through the Shared Contract.
- On maps with `"handoff": "v1"`, a stacked demo with neither an arrow nor a valid reason is a validation error. On maps without the marker it is a warning naming the uncovered demos.
- A malformed `independent_because` (not a string, empty, whitespace-only, multi-line, over 240 characters, a placeholder, too short, or a copy of the demo's name or `demo_line`) is an error on every map.

## 5. Revision Loop Checklist (mandatory)
Present every rendered map to the human stakeholder and invite targeted feedback. For each round of feedback:
- [ ] Patch ONLY the affected slices, demos, edges, shared-contract entries or text in the existing JSON; keep untouched slices and all stable `id`s unchanged.
- [ ] If dependencies changed, re-run `python3 cli/map.py derive <file> --out <file>`.
- [ ] Bump top-level `version` by 1; if `approval.state` was `approved`, set it back to `proposed`. Recording or clearing demo progress (`demos[].completed`, `demos[].progress`, `demos[].sign_off`) is progress, not a plan change: leave `version` and `approval.state` unchanged.
- [ ] Re-run `python3 cli/map.py validate <file>` (0 errors) and re-render HTML/SVG.
- [ ] Before approval of a new map, run a cold read of the current `version` and resolve every guess in that same draft without bumping `version` (see `references/cold-read.md`).
- [ ] Tell the stakeholder exactly what changed, then repeat until they approve.

Typical feedback and the minimal patch:
| Feedback | Patch only |
|---|---|
| "Split Slice 2" / "Merge slices 2 and 3" | The affected `lanes` and the `lane_id` of their demos; edges only if dependencies change |
| "Demo 4 should be User-facing" | That demo's `actions[]` `user_facing`, `user_sees`, and `execution` |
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
- [ ] A new Epic Map carries `"handoff": "v1"` and every demo has a concrete `sample_output`.
- [ ] Every demo stacked in parallel with another in the same lane and phase has a dependency arrow within the stack or a one-line `independent_because`.
- [ ] Ambiguous terms are in `defined_terms[]` and boundary, exclusion, and partial-match cases are in `edge_cases[]`.
