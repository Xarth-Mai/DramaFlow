"""Host-neutral shared BGM library tools: browse/filter catalog and register into a project."""

import asyncio
from lib.material.materials import find_bgm_material
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt
from pydantic.json_schema import SkipJsonSchema

from dramaflow.bgm.shared_catalog import SharedBgmTrack, load_shared_bgm_catalog, search_shared_bgm
from lib.bgm.service import BgmError, BgmLibraryService
from server.services.runtime import (
    CallerContext,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolRequest,
    json_value,
    tool_error,
    tool_problem,
)


class BrowseSharedBgmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: str | SkipJsonSchema[None] = Field(
        default=None,
        description=(
            "按分类筛选：suspense / reversal / sadness / warmth / comedy / romance / "
            "guofeng_pastoral / epic_action / calm_narrative / cliffhanger；省略返回全部"
        ),
    )
    mood: str | SkipJsonSchema[None] = Field(default=None, description="按情绪标签筛选，如 warm / sneaky / guofeng")
    intensity_min: StrictInt | SkipJsonSchema[None] = Field(default=None, ge=1, le=5, description="最低情绪强度 1–5")
    intensity_max: StrictInt | SkipJsonSchema[None] = Field(default=None, ge=1, le=5, description="最高情绪强度 1–5")
    query: str | SkipJsonSchema[None] = Field(default=None, description="关键词搜索（匹配曲名、乐器、听感、适用剧情）")
    jianying_required: bool = Field(default=False, description="仅返回允许随剪映草稿分发原始音频的曲目")
    target_duration_seconds: float | SkipJsonSchema[None] = Field(
        default=None,
        gt=0.0,
        description="目标配乐段落时长（秒），用于优先排序具有匹配可用区间的曲目",
    )
    dialogue_heavy: bool = Field(
        default=False,
        description="是否为对白密集段落（优先排序无主唱人声、适合压低铺底的曲目）",
    )
    limit: StrictInt = Field(default=20, ge=1, le=100, description="最多返回条数（1–100，默认 20）")


class RegisterSharedBgmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    shared_ids: list[str] = Field(
        min_length=1,
        max_length=10,
        description="要登记到当前项目的共享 BGM ID 列表（如 ['bgm_001']，取自 browse_shared_bgm）",
    )


class SharedBgmItemView(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    artist: str
    category: str
    duration: float
    moods: tuple[str, ...]
    intensity: int
    bpm: int | None
    style: tuple[str, ...]
    instruments: tuple[str, ...]
    description: str
    suitable_scenes: tuple[str, ...]
    unsuitable_scenes: tuple[str, ...] = ()
    recommended_usage: str
    energy_curve: str = ""
    has_vocals: bool | None = None
    dialogue_friendly: bool | None = None
    semantic_status: str = "confirmed"
    segments: tuple[dict[str, Any], ...]
    key_transitions: tuple[dict[str, Any], ...]
    license_type: str
    attribution_required: bool
    attribution_text: str = ""
    jianying_draft_allowed: bool


class RegisteredBgmItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    shared_id: str
    bgm_id: str
    material_id: str
    name: str
    duration: float
    reused: bool


@dataclass(frozen=True, slots=True)
class BrowseSharedBgmResult:
    total_catalog: int
    items: tuple[SharedBgmItemView, ...]


@dataclass(frozen=True, slots=True)
class RegisterSharedBgmResult:
    registered: tuple[RegisteredBgmItem, ...]


def _to_view(track: SharedBgmTrack) -> SharedBgmItemView:
    return SharedBgmItemView(
        id=track.id,
        title=track.title,
        artist=track.artist,
        category=track.category,
        duration=track.duration_seconds,
        moods=track.moods,
        intensity=track.intensity,
        bpm=track.bpm,
        style=track.style,
        instruments=track.instruments,
        description=track.description,
        suitable_scenes=track.suitable_scenes,
        unsuitable_scenes=track.unsuitable_scenes,
        recommended_usage=track.recommended_usage,
        energy_curve=track.energy_curve,
        has_vocals=track.has_vocals,
        dialogue_friendly=track.dialogue_friendly,
        semantic_status=track.semantic_status,
        segments=tuple(seg.model_dump(mode="json") for seg in track.segments),
        key_transitions=tuple(tr.model_dump(mode="json") for tr in track.key_transitions),
        license_type=track.source.license_type,
        attribution_required=track.source.attribution_required,
        attribution_text=track.source.attribution_text,
        jianying_draft_allowed=track.source.jianying_draft_allowed,
    )


async def browse_shared_bgm(
    request: ToolRequest[BrowseSharedBgmRequest],
    _scope: ProjectScope,
    _caller: CallerContext,
    _services: Services,
) -> ToolOutcome[BrowseSharedBgmResult]:
    value = request.value
    try:
        catalog = await asyncio.to_thread(load_shared_bgm_catalog)
        matched = search_shared_bgm(
            catalog,
            category=value.category,
            mood=value.mood,
            intensity_min=value.intensity_min,
            intensity_max=value.intensity_max,
            query=value.query,
            jianying_required=value.jianying_required,
            target_duration_seconds=value.target_duration_seconds,
            dialogue_heavy=value.dialogue_heavy,
            limit=value.limit,
        )
        return ToolOutcome(
            value=BrowseSharedBgmResult(
                total_catalog=len(catalog.tracks),
                items=tuple(_to_view(track) for track in matched),
            )
        )
    except Exception as exc:
        return tool_error("browse_shared_bgm", exc)


async def register_shared_bgm(
    request: ToolRequest[RegisterSharedBgmRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome[RegisterSharedBgmResult]:
    service = BgmLibraryService(services.projects)
    registered: list[RegisteredBgmItem] = []
    try:
        for shared_id in dict.fromkeys(request.value.shared_ids):
            track, reused = await service.register_shared(scope.project_name, shared_id)
            material = await asyncio.to_thread(find_bgm_material, services.projects.get_project_path(scope.project_name), track.id)
            registered.append(
                RegisteredBgmItem(
                    shared_id=shared_id,
                    bgm_id=track.id,
                    material_id=material.id,
                    name=track.name,
                    duration=track.duration,
                    reused=reused,
                )
            )
        return ToolOutcome(value=RegisterSharedBgmResult(registered=tuple(registered)))
    except BgmError as exc:
        return tool_problem(str(exc), code=exc.code, params=exc.params or None)
    except Exception as exc:
        return tool_error("register_shared_bgm", exc)


def browse_shared_bgm_projection(result: BrowseSharedBgmResult) -> dict[str, Any]:
    return {"total_catalog": result.total_catalog, "tracks": json_value(result.items)}


def browse_shared_bgm_summary(result: BrowseSharedBgmResult) -> str:
    if result.total_catalog == 0:
        return "共享 BGM 库尚未配置或为空"
    if not result.items:
        return f"共享 BGM 库共 {result.total_catalog} 首，当前筛选条件无匹配曲目"
    lines = [f"匹配 {len(result.items)} 首共享 BGM（曲库共 {result.total_catalog} 首）："]
    for item in result.items:
        segs = "；".join(f"{s['start']}–{s['end']}s {s['description']}" for s in item.segments[:3])
        lines.append(
            f"- {item.id}「{item.title}」[{item.category}|强度{item.intensity}|{item.duration}s] "
            f"{item.description}（适用：{'、'.join(item.suitable_scenes[:4])}；区间：{segs}）"
        )
    return "\n".join(lines)


def register_shared_bgm_projection(result: RegisterSharedBgmResult) -> dict[str, Any]:
    return {"registered": json_value(result.registered)}


def register_shared_bgm_summary(result: RegisterSharedBgmResult) -> str:
    lines = []
    for item in result.registered:
        tag = "复用已有" if item.reused else "新登记"
        lines.append(f"- {item.shared_id} -> {item.material_id}「{item.name}」{item.duration}s（{tag}）")
    return "\n".join(lines)


__all__ = [
    "BrowseSharedBgmRequest",
    "BrowseSharedBgmResult",
    "RegisterSharedBgmRequest",
    "RegisterSharedBgmResult",
    "RegisteredBgmItem",
    "SharedBgmItemView",
    "browse_shared_bgm",
    "browse_shared_bgm_projection",
    "browse_shared_bgm_summary",
    "register_shared_bgm",
    "register_shared_bgm_projection",
    "register_shared_bgm_summary",
]
