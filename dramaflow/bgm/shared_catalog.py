"""共享 BGM 素材库索引、检索与路径解析。

默认位于数据根 ``global_assets/bgm/``（可用环境变量 ``ARCREEL_SHARED_BGM_DIR`` 覆盖）：
- ``catalog.json``：结构化曲目与语义元数据、客观响度与授权清单
- ``tracks/<id><ext>``：去重后的原始音频文件，不随代码入库
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lib.infra.data_root_layout import DataRootLayout
from lib.infra.path_safety import PathTraversalError, safe_join

SHARED_BGM_DIR_ENV = "ARCREEL_SHARED_BGM_DIR"
SHARED_BGM_CATALOG_FILENAME = "catalog.json"


class SharedBgmSegment(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    description: str = Field(min_length=1)


class SharedBgmTransition(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    time: float = Field(ge=0.0)
    description: str = Field(min_length=1)


class SharedBgmSource(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    provider: str = Field(min_length=1)
    url: str = ""
    download_url: str = ""
    isrc: str | None = None
    license_type: str = Field(min_length=1)
    license_url: str = ""
    commercial_allowed: bool = False
    jianying_draft_allowed: bool = False
    content_id_risk: str = "unknown"
    attribution_required: bool = False
    attribution_text: str = ""


class SharedBgmTrack(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    artist: str = ""
    category: str = Field(min_length=1)
    file: str = Field(min_length=1)
    duration_us: int = Field(gt=0, strict=True)
    duration_seconds: float = Field(gt=0.0)
    content_digest: str = Field(min_length=1)
    file_size_bytes: int = Field(default=0, ge=0)
    sample_rate: int = Field(default=44100, gt=0)
    channels: int = Field(default=2, gt=0)
    bitrate_kbps: int = Field(default=0, ge=0)
    integrated_lufs: float
    gain_db: float
    loudness_range_lu: float = 0.0
    true_peak_dbtp: float = 0.0
    moods: tuple[str, ...] = ()
    intensity: int = Field(ge=1, le=5)
    bpm: int | None = None
    style: tuple[str, ...] = ()
    instruments: tuple[str, ...] = ()
    description: str = ""
    suitable_scenes: tuple[str, ...] = ()
    unsuitable_scenes: tuple[str, ...] = ()
    recommended_usage: str = ""
    energy_curve: str = ""
    has_vocals: bool | None = None
    dialogue_friendly: bool | None = None
    loop_range: tuple[float, float] | None = None
    semantic_status: Literal["confirmed", "unconfirmed"] = "confirmed"
    segments: tuple[SharedBgmSegment, ...] = ()
    key_transitions: tuple[SharedBgmTransition, ...] = ()
    source: SharedBgmSource


class SharedBgmCatalog(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    schema_version: int = 1
    generated_at: str = ""
    target_loudness_lufs: float = -16.0
    track_count: int = 0
    tracks: tuple[SharedBgmTrack, ...] = ()

    def get(self, shared_id: str) -> SharedBgmTrack | None:
        for track in self.tracks:
            if track.id == shared_id:
                return track
        return None


def shared_bgm_dir(override: Path | None = None) -> Path:
    """解析共享 BGM 根目录：显式参数 > ``ARCREEL_SHARED_BGM_DIR`` > ``<data_root>/global_assets/bgm``。"""
    if override is not None:
        return override
    env = os.environ.get(SHARED_BGM_DIR_ENV, "").strip()
    if env:
        return Path(env)
    return DataRootLayout.current().global_assets_dir / "bgm"


def load_shared_bgm_catalog(root: Path | None = None) -> SharedBgmCatalog:
    """读取共享 BGM 目录的 ``catalog.json``；目录或索引不存在时返回空目录。"""
    base = shared_bgm_dir(root)
    catalog_path = base / SHARED_BGM_CATALOG_FILENAME
    if not catalog_path.is_file():
        return SharedBgmCatalog()
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    return SharedBgmCatalog.model_validate(raw)


def resolve_shared_bgm_file(track: SharedBgmTrack, root: Path | None = None) -> Path | None:
    """安全解析共享曲目的原始音频文件路径；越界或缺失时返回 None。"""
    base = shared_bgm_dir(root)
    try:
        candidate = safe_join(base, track.file)
    except PathTraversalError:
        return None
    return candidate if candidate.is_file() else None


def validate_shared_bgm_track(track: SharedBgmTrack) -> tuple[str, ...]:
    """Validate structural integrity of a shared BGM track's timestamps, digest, and ranges."""
    errors: list[str] = []
    if len(track.content_digest) < 16 or not all(c in "0123456789abcdefABCDEF" for c in track.content_digest):
        errors.append(f"invalid content_digest: {track.content_digest!r}")
    limit_s = track.duration_seconds + 0.25
    for idx, seg in enumerate(track.segments):
        if seg.end <= seg.start:
            errors.append(f"segment[{idx}] end ({seg.end}s) <= start ({seg.start}s)")
        if seg.end > limit_s:
            errors.append(f"segment[{idx}] end ({seg.end}s) exceeds duration ({track.duration_seconds}s)")
    for idx, tr in enumerate(track.key_transitions):
        if tr.time > limit_s:
            errors.append(f"key_transition[{idx}] time ({tr.time}s) exceeds duration ({track.duration_seconds}s)")
    if track.loop_range is not None:
        l_start, l_end = track.loop_range
        if l_start < 0 or l_end <= l_start or l_end > limit_s:
            errors.append(f"invalid loop_range {track.loop_range!r} for duration {track.duration_seconds}s")
    return tuple(errors)


def _matches_query(track: SharedBgmTrack, terms: Sequence[str]) -> bool:
    haystack = " ".join(
        (
            track.id,
            track.title,
            track.artist,
            track.category,
            " ".join(track.moods),
            " ".join(track.style),
            " ".join(track.instruments),
            track.description,
            " ".join(track.suitable_scenes),
            track.recommended_usage,
        )
    ).lower()
    return all(term in haystack for term in terms)


def score_shared_bgm_track(
    track: SharedBgmTrack,
    *,
    category: str | None = None,
    mood: str | None = None,
    intensity_min: int | None = None,
    intensity_max: int | None = None,
    query: str | None = None,
    target_duration_seconds: float | None = None,
    dialogue_heavy: bool = False,
) -> float:
    """Deterministic, explainable relevance score for ranking matching shared BGM tracks."""
    score = 0.0
    cat_norm = category.strip().lower() if category else None
    mood_norm = mood.strip().lower() if mood else None
    terms = [t for t in (query or "").strip().lower().split() if t]

    if cat_norm and track.category.lower() == cat_norm:
        score += 20.0
    if mood_norm:
        lower_moods = [m.lower() for m in track.moods]
        if mood_norm in lower_moods:
            score += 18.0
        elif any(mood_norm in m for m in lower_moods):
            score += 10.0

    if intensity_min is not None or intensity_max is not None:
        lo = intensity_min if intensity_min is not None else 1
        hi = intensity_max if intensity_max is not None else 5
        target_intensity = (lo + hi) / 2.0
        score += max(0.0, 10.0 - abs(track.intensity - target_intensity) * 3.0)

    if terms:
        scenes_text = " ".join(track.suitable_scenes).lower()
        usage_text = track.recommended_usage.lower()
        moods_text = " ".join(track.moods).lower()
        style_text = " ".join((*track.style, *track.instruments)).lower()
        desc_text = f"{track.title} {track.description}".lower()
        for term in terms:
            if term in scenes_text:
                score += 10.0
            if term in usage_text:
                score += 8.0
            if term in moods_text:
                score += 8.0
            if term in style_text:
                score += 5.0
            if term in desc_text:
                score += 4.0

    if dialogue_heavy:
        if track.has_vocals is True:
            score -= 15.0
        elif track.has_vocals is False:
            score += 4.0
        if track.dialogue_friendly is True:
            score += 8.0
        elif track.dialogue_friendly is False:
            score -= 8.0
        if track.intensity <= 3:
            score += 3.0

    if target_duration_seconds is not None and target_duration_seconds > 0:
        if any((seg.end - seg.start) >= target_duration_seconds for seg in track.segments):
            score += 10.0
        elif track.duration_seconds >= target_duration_seconds:
            score += 5.0
        else:
            shortfall = (target_duration_seconds - track.duration_seconds) / target_duration_seconds
            score -= min(10.0, shortfall * 10.0)

    if track.segments:
        score += 2.0
    if track.key_transitions:
        score += 1.5
    if track.semantic_status == "confirmed":
        score += 4.0
    return round(score, 4)


def search_shared_bgm(
    catalog: SharedBgmCatalog,
    *,
    category: str | None = None,
    mood: str | None = None,
    intensity_min: int | None = None,
    intensity_max: int | None = None,
    query: str | None = None,
    jianying_required: bool = False,
    target_duration_seconds: float | None = None,
    dialogue_heavy: bool = False,
    limit: int = 20,
) -> tuple[SharedBgmTrack, ...]:
    """Filter and deterministically rank shared BGM tracks by narrative and technical fit."""
    cat_norm = category.strip().lower() if category else None
    mood_norm = mood.strip().lower() if mood else None
    terms = [t for t in (query or "").strip().lower().split() if t]
    scored: list[tuple[float, str, SharedBgmTrack]] = []
    for track in catalog.tracks:
        if not track.source.commercial_allowed:
            continue
        if jianying_required and not track.source.jianying_draft_allowed:
            continue
        if validate_shared_bgm_track(track):
            continue
        if cat_norm and track.category.lower() != cat_norm:
            continue
        if mood_norm and not any(mood_norm in m.lower() for m in track.moods):
            continue
        if intensity_min is not None and track.intensity < intensity_min:
            continue
        if intensity_max is not None and track.intensity > intensity_max:
            continue
        if terms and not _matches_query(track, terms):
            continue
        rank_score = score_shared_bgm_track(
            track,
            category=category,
            mood=mood,
            intensity_min=intensity_min,
            intensity_max=intensity_max,
            query=query,
            target_duration_seconds=target_duration_seconds,
            dialogue_heavy=dialogue_heavy,
        )
        scored.append((-rank_score, track.id, track))
    scored.sort(key=lambda row: (row[0], row[1]))
    return tuple(track for _, _, track in scored[:limit])


__all__ = [
    "SHARED_BGM_CATALOG_FILENAME",
    "SHARED_BGM_DIR_ENV",
    "SharedBgmCatalog",
    "SharedBgmSegment",
    "SharedBgmSource",
    "SharedBgmTrack",
    "SharedBgmTransition",
    "load_shared_bgm_catalog",
    "resolve_shared_bgm_file",
    "score_shared_bgm_track",
    "search_shared_bgm",
    "shared_bgm_dir",
    "validate_shared_bgm_track",
]
