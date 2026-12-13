"""共享 BGM 素材库索引、检索与路径解析。

默认位于数据根 ``global_assets/bgm/``（可用环境变量 ``ARCREEL_SHARED_BGM_DIR`` 覆盖）：
- ``catalog.json``：结构化曲目与语义元数据、客观响度与授权清单
- ``tracks/<id><ext>``：去重后的原始音频文件，不随代码入库
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path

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
    commercial_allowed: bool = True
    jianying_draft_allowed: bool = True
    content_id_risk: str = "none"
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
    recommended_usage: str = ""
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


def search_shared_bgm(
    catalog: SharedBgmCatalog,
    *,
    category: str | None = None,
    mood: str | None = None,
    intensity_min: int | None = None,
    intensity_max: int | None = None,
    query: str | None = None,
    jianying_required: bool = False,
    limit: int = 20,
) -> tuple[SharedBgmTrack, ...]:
    """按分类、情绪、强度、关键词和授权条件筛选共享 BGM。"""
    cat_norm = category.strip().lower() if category else None
    mood_norm = mood.strip().lower() if mood else None
    terms = [t for t in (query or "").strip().lower().split() if t]
    matched: list[SharedBgmTrack] = []
    for track in catalog.tracks:
        if not track.source.commercial_allowed:
            continue
        if jianying_required and not track.source.jianying_draft_allowed:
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
        matched.append(track)
        if len(matched) >= limit:
            break
    return tuple(matched)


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
    "search_shared_bgm",
    "shared_bgm_dir",
]
