# GitHub Issues Adapter

This thin adapter describes how to use the portable **Intent Map** skill (`intent-map`) with GitHub issues, without forking any validation or rendering logic.

## Installation
1. Unpack `intent-map/` into a skills directory of the repository or tool that manages your issues:
   ```bash
   mkdir -p skills/intent-map && tar -xzf intent-map.tar.gz -C skills/intent-map --strip-components=1
   ```
2. Verify it works with Python 3.10 or newer (zero external dependencies):
   ```bash
   python3 skills/intent-map/cli/map.py validate skills/intent-map/examples/webhook-delivery.json
   ```
3. **Workflow & approval gate:**
   - **Epic Maps (`epic-map-v4` or legacy `epic-map-v1` YAML via converter):** write the structured map data file, validate with `python3 skills/intent-map/cli/map.py validate <file>`, render deterministic HTML/SVG with `python3 skills/intent-map/cli/map.py render <file> --theme default --out <file>.html`, post the map on the epic issue with label `epic-map:proposed`, and wait for a human on the product team to apply `epic-map:approved` before slice work starts.
   - **Initiative Maps (`initiative-map-v1`):** Informational only (`approval.required: false`). Never gate work on an initiative map; each child epic is approved on its own epic map.

The labels `epic-map:proposed` and `epic-map:approved` are kept for backward compatibility with existing issue workflows.

Classify each demo action with `user_facing`: `true` (User-facing) when someone using the product normally would see or experience the result, otherwise `false` (System). Neither label pauses work or requires human approval.

Mark every new Epic Map with `"handoff": "v1"`, give each demo a concrete `sample_output`, and run the cold-read check (`references/cold-read.md`) before approval.
