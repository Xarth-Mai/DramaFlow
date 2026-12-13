"""Lightweight episode direction context and ScriptWriter prompt injection.

Preserves whole-episode directing intent across incremental upstream ScriptWriter
batches without introducing a separate blocking workflow stage.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from dramaflow.director.continuity import (
    ContinuityFinding,
    EpisodeContinuityLedger,
    ObservedUnitState,
    SelectedUnitState,
    TruthLevel,
    resolve_episode_continuity_states,
)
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
    continuity: EpisodeContinuityLedger | None = None


def direction_context_path(project_path: Path, episode: int) -> Path:
    return project_path / "episodes" / f"ep_{episode}" / "direction.json"


@contextmanager
def _direction_lock(project_path: Path, episode: int) -> Iterator[None]:
    lock_path = direction_context_path(project_path, episode).with_suffix(".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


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
    """Load unified episode directing context by merging script['direction'] with direction.json.

    Formal script direction provides base arc/scenes/coverage; direction.json overlays
    DramaFlow creative context and structured continuity ledger without duplicating data.
    """
    merged: dict[str, Any] = {}
    if isinstance(script, Mapping) and isinstance(script.get("direction"), Mapping):
        merged.update(dict(script["direction"]))
    path = direction_context_path(project_path, episode)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key, value in loaded.items():
                    if value is not None and (value != [] or key not in merged) and (value != "" or key not in merged):
                        merged[key] = value
        except (OSError, json.JSONDecodeError):
            pass
    return merged or None


def extract_episode_continuity_ledger(direction: Mapping[str, Any] | None) -> EpisodeContinuityLedger:
    if isinstance(direction, Mapping) and isinstance(direction.get("continuity"), Mapping):
        return EpisodeContinuityLedger.model_validate(direction["continuity"])
    return EpisodeContinuityLedger()


def record_unit_observation_in_direction(
    project_path: Path,
    episode: int,
    observation: ObservedUnitState,
    *,
    selected_closing: SelectedUnitState | None = None,
) -> tuple[Path, EpisodeContinuityLedger]:
    """Persist an ObservedUnitState (and optional Selected closing state) into direction.json."""
    with _direction_lock(project_path, episode):
        existing = load_episode_direction(project_path, episode) or {}
        ledger = extract_episode_continuity_ledger(existing)
        ledger.observations[observation.unit_id] = observation
        if selected_closing is not None:
            ledger.selected_closing = selected_closing
        existing["continuity"] = ledger.model_dump(mode="json", exclude_none=True)
        path = save_episode_direction(project_path, episode, existing)
        return path, ledger


def _current_video_versions(project_path: Path, unit_ids: list[str]) -> dict[str, int]:
    if not unit_ids:
        return {}
    try:
        from lib.artifacts.version_manager import VersionManager

        vm = VersionManager(project_path)
        return {uid: vm.get_current_version("reference_videos", uid) for uid in unit_ids}
    except Exception:
        return {}


def summarize_prior_episode_closing(pm: Any, project_name: str, project: Mapping[str, Any], episode: int) -> str:
    """Summarize the closing state of the previous episode for cross-episode continuity.

    Prefers confirmed Selected (timeline) -> Observed (matching current video version) ->
    Planned structured continuity state, while keeping script tail excerpts for context.
    """
    if episode <= 1:
        return ""
    episodes = project.get("episodes")
    if not isinstance(episodes, list):
        return ""
    prior = next(
        (ep for ep in episodes if isinstance(ep, Mapping) and ep.get("episode") == episode - 1),
        None,
    )
    if prior is None:
        return ""
    project_path = pm.get_project_path(project_name)
    prior_script: Mapping[str, Any] | None = None
    if isinstance(prior.get("script_file"), str) and prior["script_file"]:
        try:
            prior_script = pm.load_script(project_name, prior["script_file"])
        except Exception:
            prior_script = None

    units = (
        prior_script.get("video_units") or prior_script.get("scenes") or prior_script.get("segments")
        if isinstance(prior_script, Mapping)
        else None
    )
    tail = units[-1] if isinstance(units, list) and units and isinstance(units[-1], Mapping) else None
    tail_id = str((tail.get("unit_id") or tail.get("scene_id") or tail.get("segment_id") or "") if tail else "")

    prior_dir = load_episode_direction(project_path, episode - 1, script=prior_script)
    ledger = extract_episode_continuity_ledger(prior_dir)
    unit_ids = [
        str(u.get("unit_id") or "")
        for u in (units if isinstance(units, list) else [])
        if isinstance(u, Mapping) and u.get("unit_id")
    ]
    if not unit_ids:
        unit_ids = [c.unit_id for c in ledger.unit_contracts]
    versions = _current_video_versions(project_path, unit_ids)

    truth_level: TruthLevel = "planned"
    closing_state: dict[str, Any] | None = None
    if ledger.selected_closing is not None:
        sel = ledger.selected_closing
        cur_ver = versions.get(sel.unit_id, 0)
        if sel.truth_level == "selected" and (cur_ver == 0 or sel.video_version == cur_ver):
            truth_level = "selected"
            closing_state = sel.exit_state.model_dump(mode="json", exclude_none=True)
            tail_id = sel.unit_id or tail_id

    if closing_state is None:
        resolved, _ = resolve_episode_continuity_states(ledger, project=project, current_video_versions=versions)
        candidate_id = tail_id or (ledger.unit_contracts[-1].unit_id if ledger.unit_contracts else "")
        if candidate_id and candidate_id in ledger.observations:
            obs = ledger.observations[candidate_id]
            cur_ver = versions.get(candidate_id, 0)
            if cur_ver == 0 or obs.video_version == cur_ver:
                truth_level = "observed"
                snap = resolved.get(candidate_id) or obs.state
                closing_state = snap.model_dump(mode="json", exclude_none=True)
        if closing_state is None and candidate_id and candidate_id in resolved:
            truth_level = "planned"
            closing_state = resolved[candidate_id].model_dump(mode="json", exclude_none=True)

    if tail is None and closing_state is None:
        return ""
    excerpt = str((tail.get("source_text") or tail.get("novel_text") or "") if tail else "").strip()[:160]
    body = str((tail.get("text") or tail.get("video_prompt") or "") if tail else "").strip()
    tail_lines = [line.strip() for line in body.splitlines() if line.strip()][-4:]
    summary: dict[str, Any] = {
        "episode": episode - 1,
        "last_unit": tail_id,
        "truth_level": truth_level,
        "source_tail": excerpt,
        "visual_tail": tail_lines,
    }
    if closing_state:
        summary["closing_state"] = closing_state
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
            "Drama native audio & vocal layering: use @[Character]{exact words} for on-screen dialogue, "
            "[Native inner monologue] @[Character]{exact words} for private thoughts, "
            "[Off-screen dialogue] @[Character]{exact words} for live off-screen speech, "
            "[Flashback voice] @[Character]{exact words} for remembered lines, and "
            "[Character voice-over] @[Protagonist]{exact words} for first-person protagonist narration. "
            "Stage each turn around a goal and obstacle. Show what the viewpoint character can perceive "
            "before the reaction and carry the outcome into the next shot. Hold a stable frame unless "
            "movement reveals new evidence or follows action. "
            "Never use unattributed generic narration. Preserve required speech and listening pauses. "
            "Where adaptation permits, bridge unseen information with protagonist voice-over. "
            "Let visible reactions play without redundant speech. State foreground handoffs in English, "
            "lower distant voices under thought and dip thought before decisive live dialogue."
        )
    if segment_storyboards_enabled(project):
        chunks.append(
            "Segment storyboard & prompt language standard: write all camera, framing, staging, action, performance, "
            "continuity, and soundscape instructions in clear English; keep spoken dialogue, protagonist voice-over, "
            "registered asset names, and story-required visible text verbatim in the source language. "
            "Track start/end poses, anatomical left/right hand contact, camera axis, costume state, prop custody, "
            "and completed actions; inherit unchanged facts across units and register a character derivative "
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
    direction: Mapping[str, Any] | None = None,
    current_video_versions: Mapping[str, int] | None = None,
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
            if segment_boards and isinstance(duration, int) and duration > 0 and "SHOT EXECUTION" in text:
                validate_v3_storyboard_prompt(label, text, duration, project=project)
        except DraftViolations as exc:
            problems.extend(v.to_dict() for v in exc.violations)
        except DraftViolation as exc:
            problems.append(exc.to_dict())

    if direction is not None:
        ledger = extract_episode_continuity_ledger(direction)
        if ledger.unit_contracts or ledger.observations:
            _, findings = resolve_episode_continuity_states(
                ledger,
                project=project,
                units=units,
                current_video_versions=current_video_versions,
            )
            problems.extend(_finding_to_problem(f) for f in findings)
    return problems


def _finding_to_problem(finding: ContinuityFinding) -> dict[str, Any]:
    return {
        "code": finding.code,
        "severity": finding.severity,
        "unit_id": finding.unit_id,
        "detail": finding.detail,
        "repair_stage": finding.repair_stage,
        "params": dict(finding.params),
    }
