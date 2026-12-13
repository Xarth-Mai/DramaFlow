"""H3 Video Prism model policy and attachment constraints."""

from __future__ import annotations

H3_PRISM_MODEL_ID = "h3-video-prism"
PRISM_MIN_REFERENCE_SHORT_EDGE_PX = 720
SEGMENT_PROMPT_CHAR_LIMIT = 7000


def is_h3_prism_model(model_id: str | None) -> bool:
    return (model_id or "").strip() == H3_PRISM_MODEL_ID
