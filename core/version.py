"""The Intent Map skill version, kept in one place (v0.14.0)."""
from __future__ import annotations

SKILL_VERSION = "0.14.0"


def version_footer_text() -> str:
    """Footer text naming the skill version that rendered a map."""
    return f"Rendered with Intent Map v{SKILL_VERSION}"
