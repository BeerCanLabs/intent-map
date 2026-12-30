# Lanes, Front-Loaded Phases & Initiatives

## 1. Slices & the Post-Merge Slice
- **Slice (`kind: "slice"`):** A dependency-bounded vertical lane that an independent agent team can build in parallel with other slices.
- **Post-merge slice (`kind: "merge"`):** The next slice after the merge points, holding only work that genuinely needs 2+ slices finished (integration, cutover, release verification). It is drawn and labelled as a regular slice continuing the numbering (e.g. `SLICE 4`). Do not add one just because slices share contracts.
  - Set `span: [1, k]` where `k` is the last phase before the merge demo lands, and `span_label` (e.g. `"Wait for Slice 1 & Slice 2 to finish"`).
  - Every `slice` lane with demos must feed (directly or via a later demo in that slice) into at least one Merge demo when a Merge lane exists (enforced as a hard error by `validate`), and `span_label` must match the actual incoming slice dependencies.

- **A slice is independent from other slices — that is its defining character.** Every `slice` lane starts in **Phase 1** and runs in parallel with all other slices, coordinated up front by the **Shared Contract** (agreed file schemas, API contracts, manifest fields, env vars) — NOT by waiting on another slice to finish.
- Cross-slice edges (`slice-A -> slice-B`) and `merge -> slice` edges are **illegal** and rejected by `validate` as hard errors; a `slice` lane that starts after Phase 1 is also a hard error. Allowed: `slice-X -> slice-X`, `slice-X -> merge-Y`, `merge-Y -> merge-Z`.
- If you are tempted to draw a waterfall / Gantt-chart staircase from Slice 1 → Slice 2 → Slice 3 → Slice 4, **stop**: either those demos belong in one slice, or define the Shared Contract so each slice can build and demo independently in Phase 1 against fixtures/stubs and then converge in a **post-merge slice**.
- **Initiative Map tracks are different:** on an Initiative Map, cross-track dependencies between epics are valid and expected, because epics in one cohesive initiative converge toward one shared outcome.

## 2. Front-Loaded (ASAP) Phase Scheduling
Phases are computed deterministically from the dependency graph (`core/derive.py`):
- A demo with **no incoming edges** has `phase = 1`.
- Otherwise, `phase = 1 + max(dep.phase for dep in incoming_edges)`.
- No cycles are allowed (DAG).
- Demos are numbered `1..N` in strict phase order: sorted by `(phase, lane_index, id)`.
- **Strict axis rule:** X = phase/layer (every phase column is strictly 1 card wide) and Y = parallelism. Whenever a `(lane, phase)` cell contains 2+ parallel demos, they stack vertically within that column and the lane grows taller.
- **Per-Target Merge Points:** Each feeding slice band extends to enclose every demo that belongs to that slice, including Phase 2+ demos, and the post-merge lane band starts at `P_merge`, vertically centered on the feeding lanes. Dependencies converge per target: a card with one incoming dependency gets a direct curved arrow; a card with 2+ incoming dependencies gets one small join dot just left of it where exactly those lines meet, followed by one arrow into the card. Post-merge lanes (`kind: "merge"`) are labelled as regular slices continuing the numbering.

## 3. Epic Map vs. Initiative Map
| Aspect | Epic Map (`epic-map-v3`) | Initiative Map (`initiative-map-v1`) |
|---|---|---|
| Scope | 1 epic, 1 client-facing outcome | 2+ epics sharing a broader initiative |
| Rows | `lanes` (`slice` + `merge`) | `tracks` (parallel capability tracks) |
| Columns | `Phase 1..N` | `Layer 1..N` |
| Cards | Demonstrations (`Demo N`) | Epics (`Epic #N`) with optional `approval_state` |
| Approval gate | Yes (a human approves the epic map) | **No** (`approval.required: false` — informational only) |
| Handoff rules | New maps carry `"handoff": "v1"`, sample outputs, and a cold read | Not used; each epic's own Epic Map carries them |

## 4. One Cohesive Outcome per Initiative Map & Backlog Triage
- **One Cohesive Outcome per Initiative Map:** An Initiative Map models **one cohesive multi-epic initiative** whose tracks converge toward a single shared outcome (with real cross-layer or cross-track dependencies).
- **Never dump an entire repository backlog into one Initiative Map:** When triaging a large backlog spanning multiple distinct product areas or programs (for example: Installers & Landing Zones, Console & Channels, Agents & Memory, Platform APIs), **split each cohesive area into its own separate Initiative Map**. Stuffing 15–20 unrelated epics into a single Layer-1 stack hides dependencies and turns every track into an unreadable vertical column. `core/validate.py` emits a warning when an Initiative Map looks like a whole-backlog dump.
- **Workstreams (`kind: "workstream"`):** When triaging ungrouped backlog issues that lack an umbrella epic, group related issues into a workstream card with `"kind": "workstream"` and optional `"child_issues": ["#101", "#102"]`. Workstreams render cleanly as `Workstream · #N` or `Workstream · N issues` instead of fake `Epic #N` labels or raw slug IDs.
