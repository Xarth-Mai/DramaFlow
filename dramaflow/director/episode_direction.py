"""Lightweight episode direction context and ScriptWriter prompt injection.

Preserves whole-episode directing intent across incremental upstream ScriptWriter
batches without introducing a separate blocking workflow stage.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from dramaflow.director.director_validation import validate_v3_storyboard_prompt
from dramaflow.director.source_dialogue import source_quotations
from dramaflow.director.v3_validation import (
    DraftViolation,
    DraftViolations,
    validate_dialogue_load,
    validate_source_text_anchor,
    validate_unit_text,
)
from lib.project.source_language import project_source_language
from lib.script.storyboard_sequence import segment_storyboards_enabled
from lib.speech.character_voice import uses_native_drama_audio
from lib.speech.speech_rate import project_speech_rate_override


class EpisodeDirectionContext(BaseModel):
    """Stable creative basis shared across writing batches, units, and episodes."""

    model_config = ConfigDict(extra="allow")

    narrative_goal: str = ""
    coverage_scope: str = ""
    space_and_lighting: list[str] = Field(default_factory=list)
    character_states: list[str] = Field(default_factory=list)
    key_action_handoffs: list[str] = Field(default_factory=list)
    dialogue_rules: list[str] = Field(default_factory=list)
    continuity_notes: str = ""
    scenes: list[dict[str, Any]] = Field(default_factory=list)
    coverage: list[dict[str, Any]] = Field(default_factory=list)


def direction_context_path(project_path: Path, episode: int) -> Path:
    return project_path / "episodes" / f"ep_{episode}" / "direction.json"


def save_episode_direction(project_path: Path, episode: int, direction: EpisodeDirectionContext | Mapping[str, Any]) -> Path:
    payload = (
        direction.model_dump(mode="json", exclude_none=True)
        if isinstance(direction, EpisodeDirectionContext)
        else dict(direction)
    )
    target = direction_context_path(project_path, episode)
    target.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".direction.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


def load_episode_direction(
    project_path: Path,
    episode: int,
    *,
    script: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    path = direction_context_path(project_path, episode)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return loaded
        except (OSError, json.JSONDecodeError):
            pass
    if isinstance(script, Mapping) and isinstance(script.get("direction"), Mapping):
        return dict(script["direction"])
    return None


def summarize_prior_episode_closing(pm: Any, project_name: str, project: Mapping[str, Any], episode: int) -> str:
    """Summarize the closing state of the previous episode's formal script for cross-episode continuity."""
    if episode <= 1:
        return ""
    episodes = project.get("episodes")
    if not isinstance(episodes, list):
        return ""
    prior = next(
        (ep for ep in episodes if isinstance(ep, Mapping) and ep.get("episode") == episode - 1),
        None,
    )
    if prior is None or not isinstance(prior.get("script_file"), str) or not prior["script_file"]:
        return ""
    try:
        prior_script = pm.load_script(project_name, prior["script_file"])
    except Exception:
        return ""
    units = prior_script.get("video_units") or prior_script.get("scenes") or prior_script.get("segments")
    if not isinstance(units, list) or not units:
        return ""
    tail = units[-1]
    if not isinstance(tail, Mapping):
        return ""
    tail_id = tail.get("unit_id") or tail.get("scene_id") or tail.get("segment_id") or ""
    excerpt = str(tail.get("source_text") or tail.get("novel_text") or "").strip()[:160]
    body = str(tail.get("text") or tail.get("video_prompt") or "").strip()
    tail_lines = [line.strip() for line in body.splitlines() if line.strip()][-4:]
    summary = {"episode": episode - 1, "last_unit": tail_id, "source_tail": excerpt, "visual_tail": tail_lines}
    return json.dumps(summary, ensure_ascii=False)


def build_script_writer_director_context(
    pm: Any,
    project_name: str,
    project: Mapping[str, Any],
    episode: int,
    source_text: str,
    *,
    script: Mapping[str, Any] | None = None,
) -> str:
    """Build compact directing context injected into ArcReel's native ScriptWriter.prompt()."""
    chunks: list[str] = []
    project_path = pm.get_project_path(project_name)
    direction = load_episode_direction(project_path, episode, script=script)
    if direction:
        chunks.append(
            "Episode directing context (share the same space, character states, and narrative coverage across all batches): "
            + json.dumps(direction, ensure_ascii=False)
        )

    prior_closing = summarize_prior_episode_closing(pm, project_name, project, episode)
    if prior_closing:
        chunks.append(f"Previous episode closing handoff state: {prior_closing}")

    quotes = source_quotations(source_text)
    if quotes:
        locked = [q.text for q in quotes[:40]]
        chunks.append(
            "Locked source quotations for this episode (preserve verbatim, assign exact speakers, and keep source order): "
            + json.dumps(locked, ensure_ascii=False)
        )

    if uses_native_drama_audio(project):
        chunks.append(
            "Drama native audio & continuous speech cadence: use @[Character]{exact words} for on-screen dialogue, "
            "[Native inner monologue] @[Character]{exact words} for private thoughts, "
            "[Off-screen dialogue] @[Character]{exact words} for live off-screen speech, "
            "[Flashback voice] @[Character]{exact words} for remembered lines, and "
            "[Character voice-over] @[Protagonist]{exact words} for first-person protagonist narration. "
            "Never use unattributed generic narration. Keep vocal pacing continuous with minimal dead air: bridge "
            "non-dialogue story beats, transitions, and reveals with concise first-person protagonist [Character voice-over]. "
            "When off-screen or background speech overlaps (such as someone knocking or shouting outside a door), "
            "explicitly direct vocal layering in English: keep protagonist voice-over clear in the foreground over "
            "muffled/lowered background speech, dip or pause voice-over when cutting to crisp foreground dialogue, "
            "then cut cleanly back to foreground protagonist voice-over."
        )
    if segment_storyboards_enabled(project):
        chunks.append(
            "Segment storyboard & prompt language standard: write all camera, framing, staging, action, performance, "
            "continuity, and soundscape instructions in clear English; keep spoken dialogue, protagonist voice-over, "
            "registered asset names, and story-required visible text verbatim in the source language. "
            "Track start/end poses, camera axis, costume state, and prop custody; register a character derivative "
            "for lasting wardrobe or age changes."
        )
    if not chunks:
        return ""
    return "\n".join(chunks) + "\n"


def validate_reference_video_units(
    project: dict[str, Any],
    units: list[Mapping[str, Any]],
    *,
    source_text: str | None = None,
    max_refs: int | None = None,
    max_speakers: int | None = None,
) -> list[dict[str, Any]]:
    """Run deterministic DramaFlow checks on reference-video units and return structured problems."""
    problems: list[dict[str, Any]] = []
    language = project_source_language(project)
    speech_rate = project_speech_rate_override(project)
    segment_boards = segment_storyboards_enabled(project)
    for idx, unit in enumerate(units):
        unit_id = str(unit.get("unit_id") or f"unit-{idx + 1}")
        label = f"unit {unit_id}"
        text = str(unit.get("text") or "")
        duration = unit.get("duration_seconds")
        try:
            if source_text is not None and isinstance(unit.get("source_text"), str):
                validate_source_text_anchor(label, unit["source_text"], source_text)
            validate_unit_text(
                label,
                text,
                project,
                unit_id=unit_id,
                max_refs=max_refs,
                max_speakers=max_speakers,
            )
            if isinstance(duration, int) and duration > 0:
                validate_dialogue_load(label, text, duration, language, speech_rate)
            if segment_boards and isinstance(duration, int) and duration > 0:
                validate_v3_storyboard_prompt(
                    label,
                    text,
                    duration,
                    storyboard_plan=unit.get("storyboard_plan") if isinstance(unit.get("storyboard_plan"), str) else None,
                    language=language,
                    speech_rate_override=speech_rate,
                )
        except DraftViolations as exc:
            problems.extend(v.to_dict() for v in exc.violations)
        except DraftViolation as exc:
            problems.append(exc.to_dict())
    return problems
