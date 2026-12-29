# Gemini CLI Adapter

Unpack the **Intent Map** package `intent-map.tar.gz` into your Gemini extensions/skills folder (or any project directory):
```bash
mkdir -p ~/.gemini/skills/intent-map
tar -xzf intent-map.tar.gz -C ~/.gemini/skills/intent-map --strip-components=1
```

Point Gemini at `SKILL.md` (via `GEMINI.md` or prompt context) and let it run `python3 ~/.gemini/skills/intent-map/cli/map.py validate` and `render`.

Classify each demo action with `user_facing`: `true` (User-facing) when someone using the product normally would see or experience the result, otherwise `false` (System). Neither label pauses work or requires human approval.
