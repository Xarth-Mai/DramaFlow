"""Unit tests for lightweight FunASR fa-zh subtitle alignment."""

from pathlib import Path

import numpy as np
import pytest

from dramaflow.speech.subtitle_alignment import (
    SubtitleAlignmentError,
    align_media_subtitles,
    build_aligned_cues,
    normalize_utterances_for_alignment,
    read_alignment_cache,
    spoken_text_digest,
    validate_and_clamp_token_timestamps,
)
from lib.edit_timeline.model import ClipTrim, EditClip, EditTimelineContent
from lib.jianying_draft.placement import UnitCue, UnitMaterial, place_timeline
from lib.speech.speech_artifact_provenance import SubtitleUtteranceEvidence
from lib.speech.speech_composition import SpeechOwner


def _utt(text: str, speaker: str = "王昭曦") -> SubtitleUtteranceEvidence:
    return SubtitleUtteranceEvidence(owner=SpeechOwner.CHARACTER, speaker=speaker, text=text)


def test_normalize_strips_stage_directions_and_converts_numbers_with_exact_spans() -> None:
    utterances = (_utt("（哭腔）2026年还有3个VIP，涨了50%。"),)
    normalized = normalize_utterances_for_alignment(utterances)
    tokens = [span.token for span in normalized.tokens]
    assert tokens == [
        "二",
        "零",
        "二",
        "六",
        "年",
        "还",
        "有",
        "三",
        "个",
        "vip",
        "涨",
        "了",
        "百",
        "分",
        "之",
        "五",
        "十",
    ]
    # All tokens generated from "2026" map back to the exact "2026" span in formal script text.
    original = utterances[0].text
    for span in normalized.tokens[:4]:
        assert original[span.char_start : span.char_end] == "2026"
    for span in normalized.tokens[-5:]:
        assert original[span.char_start : span.char_end] == "50%"


def test_validate_clamps_fa_zh_trailing_tail_and_rejects_invalid_outputs() -> None:
    # Mimics real fa-zh E2U8 output: "小" 1290->1530ms, "满" 1630->8335ms in 15s clip.
    validated = validate_and_clamp_token_timestamps(
        [(1290, 1530), (1630, 8335)],
        expected_count=2,
        boundary_microseconds=15_000_000,
    )
    assert validated == ((1_290_000, 1_530_000), (1_630_000, 1_990_000))

    with pytest.raises(SubtitleAlignmentError, match="mismatch"):
        validate_and_clamp_token_timestamps([(100, 200)], expected_count=2, boundary_microseconds=5_000_000)

    with pytest.raises(SubtitleAlignmentError, match="exceeds media boundary"):
        validate_and_clamp_token_timestamps([(6000, 6200)], expected_count=1, boundary_microseconds=5_000_000)

    with pytest.raises(SubtitleAlignmentError, match="compressed"):
        validate_and_clamp_token_timestamps(
            [(100, 110), (110, 120), (120, 130), (130, 140)],
            expected_count=4,
            boundary_microseconds=5_000_000,
        )


def test_build_aligned_cues_splits_on_real_pauses_and_preserves_formal_text() -> None:
    utterances = (_utt("山神爷显灵……把小满养胖，送回来了。", speaker="李大"),)
    normalized = normalize_utterances_for_alignment(utterances)
    # 5 chars ("山神爷显灵") end at 2010ms; 440ms pause; 5 chars ("把小满养胖") 2450..3390ms; 400ms pause; 4 chars ("送回来了") 3790..4510ms
    token_ts = (
        (1_010_000, 1_190_000),
        (1_190_000, 1_370_000),
        (1_370_000, 1_550_000),
        (1_550_000, 1_770_000),
        (1_770_000, 2_010_000),
        (2_450_000, 2_550_000),
        (2_550_000, 2_730_000),
        (2_730_000, 2_910_000),
        (2_910_000, 3_150_000),
        (3_150_000, 3_390_000),
        (3_790_000, 3_990_000),
        (3_990_000, 4_110_000),
        (4_110_000, 4_270_000),
        (4_270_000, 4_510_000),
    )
    cues = build_aligned_cues(utterances, normalized, token_ts, boundary_microseconds=11_000_000)
    assert [(c.text, c.start_microseconds, c.end_microseconds) for c in cues] == [
        ("山神爷显灵……", 1_010_000, 2_010_000),
        ("把小满养胖，", 2_450_000, 3_390_000),
        ("送回来了。", 3_790_000, 4_510_000),
    ]
    assert "".join(c.text for c in cues) == utterances[0].text


def test_align_media_subtitles_caches_results_invalidates_on_text_change_and_handles_failure(tmp_path: Path) -> None:
    calls = 0

    def fake_backend(audio: np.ndarray, model_text: str) -> list[tuple[int, int]]:
        nonlocal calls
        calls += 1
        tokens = model_text.split()
        return [(1000 + i * 200, 1200 + i * 200) for i in range(len(tokens))]

    def fake_audio(_path: Path) -> np.ndarray:
        return np.ones(16_000 * 5, dtype=np.float32)

    media = tmp_path / "E1U1.mp4"
    media.write_bytes(b"fake")
    digest_v1 = f"sha256-v1:{'a' * 64}"
    utterances = (_utt("爸爸。"),)

    # First run calls backend and caches.
    first = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest_v1,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        backend=fake_backend,
        audio_extractor=fake_audio,
    )
    assert first is not None
    assert first.status == "ok"
    assert calls == 1

    # Repeated call hits cache -> 0 backend calls.
    second = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest_v1,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        backend=fake_backend,
        audio_extractor=fake_audio,
    )
    assert second == first
    assert calls == 1

    # Script edit changes text_digest -> re-runs backend.
    edited = (_utt("爸爸！"),)
    third = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest_v1,
        utterances=edited,
        boundary_microseconds=5_000_000,
        backend=fake_backend,
        audio_extractor=fake_audio,
    )
    assert third is not None
    assert third.status == "ok"
    assert calls == 2

    # Failure is cached without raising; force=True allows local retry.
    def failing_backend(_audio: np.ndarray, _text: str) -> list[tuple[int, int]]:
        raise RuntimeError("broken audio")

    digest_v2 = f"sha256-v1:{'b' * 64}"
    failed = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest_v2,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        backend=failing_backend,
        audio_extractor=fake_audio,
    )
    assert failed is not None
    assert failed.status == "failed"
    cached_failed = read_alignment_cache(tmp_path, digest_v2, spoken_text_digest(utterances))
    assert cached_failed is not None
    assert cached_failed.status == "failed"

    retried = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest_v2,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        force=True,
        backend=fake_backend,
        audio_extractor=fake_audio,
    )
    assert retried is not None
    assert retried.status == "ok"
    assert calls == 3

    # Silent unit skips alignment completely.
    assert (
        align_media_subtitles(
            project_path=tmp_path,
            media_path=media,
            media_digest=digest_v2,
            utterances=(),
            boundary_microseconds=5_000_000,
            backend=fake_backend,
            audio_extractor=fake_audio,
        )
        is None
    )
    assert calls == 3


def test_timeline_placement_maps_and_trims_aligned_subtitles() -> None:
    content = EditTimelineContent(
        clips=(
            EditClip(
                id="c1",
                source={"kind": "shot", "unit_id": "E1U9"},
                source_volume=1.0,
                trim=ClipTrim(in_us=1_500_000, out_us=10_000_000, basis_version=1),
            ),
        )
    )
    units = {
        "E1U9": UnitMaterial(
            unit_id="E1U9",
            video_path="reference_videos/E1U9.mp4",
            video_version=1,
            video_duration_us=14_000_000,
            source_gain=1.0,
            subtitles=(
                UnitCue(start_us=1_710_000, duration_us=620_000, text="爸爸。"),
                UnitCue(start_us=9_230_000, duration_us=1_080_000, text="去莲花村。"),
            ),
        )
    }
    placed = place_timeline(content, units)
    assert [(s.start_us, s.end_us, s.text) for s in placed.subtitles] == [
        (210_000, 830_000, "爸爸。"),
        (7_730_000, 8_500_000, "去莲花村。"),
    ]


def test_transient_alignment_error_not_cached_and_legacy_cache_auto_invalidates(tmp_path: Path) -> None:
    from dramaflow.speech.subtitle_alignment import AlignmentCacheEntry, write_alignment_cache

    media = tmp_path / "E1U13.mp4"
    media.write_bytes(b"fake-media")
    utterances = (_utt("张远！"),)
    digest = f"sha256-v1:{'c' * 64}"
    text_digest = spoken_text_digest(utterances)

    # 1. Transient PermissionError during ffmpeg extraction must not be persisted as failed cache.
    def permission_denied_audio(_path: Path) -> np.ndarray:
        raise PermissionError(13, "Permission denied", "ffmpeg")

    failed = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        backend=lambda _a, _t: [(100, 300), (300, 500)],
        audio_extractor=permission_denied_audio,
    )
    assert failed is not None
    assert failed.status == "failed"
    assert read_alignment_cache(tmp_path, digest, text_digest) is None

    # 2. Legacy persisted failed cache with Permission denied auto-invalidates on read.
    write_alignment_cache(
        tmp_path,
        AlignmentCacheEntry(
            status="failed",
            aligner_version="fa-zh-v1",
            media_digest=digest,
            text_digest=text_digest,
            error="[Errno 13] Permission denied: 'ffmpeg'",
        ),
    )
    assert read_alignment_cache(tmp_path, digest, text_digest) is None

    # 3. Once environment recovers, alignment runs cleanly and caches ok.
    recovered = align_media_subtitles(
        project_path=tmp_path,
        media_path=media,
        media_digest=digest,
        utterances=utterances,
        boundary_microseconds=5_000_000,
        backend=lambda _a, _t: [(100, 300), (300, 500)],
        audio_extractor=lambda _p: np.zeros(16000, dtype=np.float32),
    )
    assert recovered is not None
    assert recovered.status == "ok"
    assert len(recovered.cues) == 1
