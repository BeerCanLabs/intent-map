"""Portable epic map and initiative map core library (Python 3.10+ stdlib only)."""
from __future__ import annotations

from .classify import (
    CLASSIFICATION_RULES,
    EYES_RULE,
    GRAY_RULE,
    HARNESS_RULE,
    HUMAN_RULE,
    UI_RULE,
    classify_action,
    demo_execution,
    normalize_execution,
)
from .convert import load_map_file, normalize_epic_map, parse_simple_yaml, v1_to_v3, v2_to_v3, v3_to_v4
from .derive import derive_epic_schedule, derive_initiative_layers, longest_chain_depths
from .outputs import (
    DEFAULT_OUTPUT_HOME,
    OUTPUT_KIND_LABELS,
    OUTPUT_KINDS,
    is_placeholder_location,
    output_home_of,
    resolve_output_link,
)
from .validate import check_epic_map, check_initiative_map, check_map, outcome_problem

__all__ = [
    "CLASSIFICATION_RULES",
    "EYES_RULE",
    "GRAY_RULE",
    "HARNESS_RULE",
    "HUMAN_RULE",
    "UI_RULE",
    "check_epic_map",
    "check_initiative_map",
    "check_map",
    "classify_action",
    "demo_execution",
    "derive_epic_schedule",
    "derive_initiative_layers",
    "load_map_file",
    "longest_chain_depths",
    "normalize_epic_map",
    "normalize_execution",
    "outcome_problem",
    "parse_simple_yaml",
    "v1_to_v3",
    "v2_to_v3",
]
