# Claude / Claude Code Adapter

Requires Python 3.10 or newer.

Install the **Intent Map** skill (`intent-map`, from `BeerCanLabs/intent-map`) into your Claude skills directory:
```bash
mkdir -p ~/.claude/skills/intent-map
tar -xzf intent-map.tar.gz -C ~/.claude/skills/intent-map --strip-components=1
```

Then invoke naturally in Claude Code:
> "Use the Intent Map skill to turn this PRD into a validated epic map and render the HTML."

Claude reads `SKILL.md`, drafts the `epic-map-v3` JSON, runs `python3 ~/.claude/skills/intent-map/cli/map.py validate`, and renders the interactive HTML.

Classify each demo action with `user_facing`: `true` (User-facing) when someone using the product normally would see or experience the result, otherwise `false` (System). Neither label pauses work or requires human approval.

Mark every new Epic Map with `"handoff": "v1"`, give each demo a concrete `sample_output`, and run the cold-read check (`references/cold-read.md`) before approval.
