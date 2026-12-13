"""DramaFlow directing context, source dialogue fidelity, and V3/H3 deterministic validation."""

from dramaflow.director.director_validation import (
    canonicalize_v3_shot_headings,
    validate_v3_storyboard_prompt,
)
from dramaflow.director.episode_direction import (
    EpisodeDirectionContext,
    build_script_writer_director_context,
    direction_context_path,
    load_episode_direction,
    save_episode_direction,
    summarize_prior_episode_closing,
    validate_reference_video_units,
)
from dramaflow.director.source_dialogue import (
    SourceQuotation,
    render_locked_dialogue,
    source_quotations,
    trace_locked_dialogue,
)
from dramaflow.director.v3_validation import (
    DraftViolation,
    DraftViolations,
    assert_dialogue_preserved,
    dialogue_speakers,
    dialogue_spoken_seconds,
    format_dialogue_line,
    is_verbatim_source_anchor,
    normative_lines,
    validate_dialogue_load,
    validate_native_drama_speech,
    validate_source_text_anchor,
    validate_unit_text,
)

__all__ = [
    "DraftViolation",
    "DraftViolations",
    "EpisodeDirectionContext",
    "SourceQuotation",
    "assert_dialogue_preserved",
    "build_script_writer_director_context",
    "canonicalize_v3_shot_headings",
    "dialogue_speakers",
    "dialogue_spoken_seconds",
    "direction_context_path",
    "format_dialogue_line",
    "is_verbatim_source_anchor",
    "load_episode_direction",
    "normative_lines",
    "render_locked_dialogue",
    "save_episode_direction",
    "source_quotations",
    "summarize_prior_episode_closing",
    "trace_locked_dialogue",
    "validate_dialogue_load",
    "validate_native_drama_speech",
    "validate_reference_video_units",
    "validate_source_text_anchor",
    "validate_unit_text",
    "validate_v3_storyboard_prompt",
]
