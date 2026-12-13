"""Forced-alignment runtime scheduling and timing selection for ArcReel presentations."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from dramaflow.speech.subtitle_alignment import (
    align_media_subtitles,
    alignment_enabled,
    raw_utterances_from_preparation,
    read_alignment_cache,
    spoken_text_digest,
)
from lib.speech.narration_delivery import POST_PRODUCTION
from lib.speech.speech_artifact_provenance import RenditionVariant, SelectedMediaEvidence
from lib.speech.speech_composition import SpeechPreparation
from lib.speech.speech_presentation import MICROSECONDS_PER_SECOND, RecordedSpeechTiming

logger = logging.getLogger(__name__)

_SUBTITLE_ALIGNMENT_SLOT = asyncio.Semaphore(1)
_BACKGROUND_ALIGNMENT_TASKS: dict[tuple[str, str, str], asyncio.Task[None]] = {}


async def select_speech_timing(
    project_path: Path,
    media_path: Path,
    evidence: SelectedMediaEvidence,
    preparation: SpeechPreparation,
    *,
    force_realign: bool = False,
) -> tuple[RecordedSpeechTiming | None, bool]:
    """Return ``(timing, alignment_needs_check)`` for one selected media artifact."""
    utterances = raw_utterances_from_preparation(preparation)
    if not utterances:
        return None, False
    text_digest = spoken_text_digest(utterances)
    if not force_realign:
        cached = await asyncio.to_thread(read_alignment_cache, project_path, evidence.content_digest, text_digest)
        if cached is not None:
            if cached.status == "ok" and cached.cues:
                return RecordedSpeechTiming(cues=cached.cues, aligner_version=cached.aligner_version), False
            return None, True
        if not alignment_enabled():
            return None, False

    async with _SUBTITLE_ALIGNMENT_SLOT:
        if not force_realign:
            cached = await asyncio.to_thread(read_alignment_cache, project_path, evidence.content_digest, text_digest)
            if cached is not None:
                if cached.status == "ok" and cached.cues:
                    return RecordedSpeechTiming(cues=cached.cues, aligner_version=cached.aligner_version), False
                return None, True
        boundary_us = round(evidence.actual_duration_seconds * MICROSECONDS_PER_SECOND)
        entry = await asyncio.to_thread(
            align_media_subtitles,
            project_path=project_path,
            media_path=media_path,
            media_digest=evidence.content_digest,
            utterances=utterances,
            boundary_microseconds=boundary_us,
            force=force_realign,
        )
        if entry is None:
            return None, False
        if entry.status == "ok" and entry.cues:
            return RecordedSpeechTiming(cues=entry.cues, aligner_version=entry.aligner_version), False
        return None, True


def schedule_unit_subtitle_alignment(
    project_manager: Any,
    *,
    project_name: str,
    resource_type: str,
    resource_id: str,
    variant: RenditionVariant = POST_PRODUCTION,
) -> asyncio.Task[None] | None:
    """Kick off background forced-alignment right after a video or TTS unit completes."""
    if not alignment_enabled() or resource_type not in {"videos", "reference_videos"}:
        return None
    key = (project_name, resource_type, resource_id)
    existing = _BACKGROUND_ALIGNMENT_TASKS.get(key)
    if existing is not None and not existing.done():
        return existing

    async def _run() -> None:
        try:
            from server.services.presentation.presentation_read_model import PresentationReadModelService

            await PresentationReadModelService(project_manager).materialize_unit(
                project_name=project_name,
                resource_type=resource_type,
                resource_id=resource_id,
                variant=variant,
            )
        except Exception:
            logger.warning(
                "background subtitle alignment skipped/failed project=%s %s/%s",
                project_name,
                resource_type,
                resource_id,
                exc_info=True,
            )
        finally:
            if _BACKGROUND_ALIGNMENT_TASKS.get(key) is asyncio.current_task():
                _BACKGROUND_ALIGNMENT_TASKS.pop(key, None)

    task = asyncio.create_task(_run(), name=f"subtitle-align:{project_name}:{resource_id}")
    _BACKGROUND_ALIGNMENT_TASKS[key] = task
    return task
