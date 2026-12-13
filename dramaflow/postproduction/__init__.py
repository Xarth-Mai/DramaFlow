"""DramaFlow post-production utilities: speech-window ducking and character intro overlays."""

from dramaflow.postproduction.character_intro import (
    DEFAULT_INTRO_DURATION_US,
    OVERLAY_ID_PATTERN,
    OverlayPosition,
    PlacedCharacterIntro,
    build_speech_window_duck_filter,
    character_intro_ass_events,
    character_intro_ass_styles,
    introduced_characters_from_timelines,
    jianying_overlay_transform,
    merge_speech_windows,
    resolve_overlay_placement,
)

__all__ = [
    "DEFAULT_INTRO_DURATION_US",
    "OVERLAY_ID_PATTERN",
    "OverlayPosition",
    "PlacedCharacterIntro",
    "build_speech_window_duck_filter",
    "character_intro_ass_events",
    "character_intro_ass_styles",
    "introduced_characters_from_timelines",
    "jianying_overlay_transform",
    "merge_speech_windows",
    "resolve_overlay_placement",
]
