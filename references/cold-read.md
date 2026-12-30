# Cold-Read Check

Before a newly authored Epic Map (`"handoff": "v1"`) is approved, a reader who has no other context reads **only the map** and lists what it would have to guess about the **end result**. The author then closes each gap.

## 1. Run the read

```bash
python3 cli/map.py cold-read my-epic.json > cold-read-prompt.md
```

This prints the reader prompt below followed by the map JSON, with any earlier `cold_read` removed. Give that output, and nothing else, to the reader.

- **Preferred:** a separate fresh agent or subagent that has not seen the PRD, the conversation, or the repository (`mode: "fresh_agent"`).
- **No second agent:** start a separate fresh session of the same tool, with no memory or prior context, and give it only the prompt and map (`mode: "fresh_session"`).
- **Truly impossible:** record that honestly with `--unavailable "<reason>"`. Never present your own review as a fresh read. The map shows that no fresh reader was available and why.

## 2. Record the result

Save the reader's JSON array as `guesses.json`, then:

```bash
python3 cli/map.py cold-read my-epic.json --record guesses.json --reader "Fresh reviewer agent"
python3 cli/map.py cold-read my-epic.json --record guesses.json --reader "Separate session" --mode fresh_session
python3 cli/map.py cold-read my-epic.json --unavailable "This environment cannot start another agent or session"
```

`--record` stores `cold_read` with `map_version` set to the map's current `version` and `at` set to today's UTC date (override with `--at`).

## 3. Resolve every guess

| Kind of gap | What to do | `resolution_kind` |
|---|---|---|
| Mechanical: the answer is already known from the source material or follows from what is on the map | Write it into the map (`sample_output`, `acceptance_criteria`, `defined_terms`, `edge_cases`, `shared_contract`) and say where | `resolved` |
| Needs the stakeholder's judgment | Add an `upfront_decisions[]` entry and point to it with `decision` | `decision` |
| Genuinely the builder's choice | Say why it does not change the result the stakeholder cares about | `left_to_builder` |

```bash
python3 cli/map.py cold-read my-epic.json --resolve 1 --resolution "Added an edge case: day 30 is eligible."
python3 cli/map.py cold-read my-epic.json --resolve 2 --decision D2
python3 cli/map.py cold-read my-epic.json --resolve 3 --kind left_to_builder --resolution "Any file naming works; only the fields matter."
```

A guess turned into a decision still blocks approval until that decision is answered. Fold the answer into the affected sample outputs and acceptance criteria.

## 4. Versions

`cold_read.map_version` names the map version the read covered. Folding the resolutions into **that same draft** does not bump `version`, so the cold read stays current. Any later revision bumps `version` and makes the cold read stale: run a new one before approval. Do not edit `map_version` by hand to reuse an old read.

On a marked map that is `approved`, `validate` fails when `cold_read` is missing, stale, or has an unresolved guess. While the map is `proposed`, the same problems are warnings.

## Reader prompt

<!-- prompt:start -->
You are cold-reading an Intent Map. The map below is the only context you have. Imagine you were handed this map and asked to build it.

List every place where you would have to guess what the END RESULT should be. Look for:
- a structure, record, file, or manifest whose contents or format are not shown
- a sample_output that is missing, vague, or does not show the actual result
- a change to a screen, message, report, or diagram that does not say what appears and where
- a term that has no precise test for whether something counts
- a rule with an unclear boundary, exclusion, or partial match
- an acceptance criterion that only restates a decision instead of describing a checkable result
- a shared contract that is only a summary when a builder would need the full schema
- two parts of the map that contradict each other
- demos stacked in parallel in the same lane and phase whose independent_because does not say why each can be shown without the others finished

Do NOT list implementation choices the builder is free to make, such as libraries, internal code structure, algorithms, or storage, unless the map itself makes them part of the result.

For each guess, give one specific question and where it arises: a demo id (such as d2) or a section name (epic, upfront_decisions, shared_contract, defined_terms, edge_cases, closure, lanes, phases, edges, or map). Do not answer the questions yourself.

Reply with only a JSON array, empty if nothing needs guessing:
[{"question": "Is day 30 inside or outside the refund window?", "where": "d1"}]
<!-- prompt:end -->
