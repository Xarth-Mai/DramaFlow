"""Agent tool declarations for DramaFlow's shared BGM library."""

from __future__ import annotations

from dramaflow.bgm.shared_bgm_service import (
    BrowseSharedBgmRequest,
    RegisterSharedBgmRequest,
    browse_shared_bgm,
    browse_shared_bgm_projection,
    browse_shared_bgm_summary,
    register_shared_bgm,
    register_shared_bgm_projection,
    register_shared_bgm_summary,
)
from server.agent_toolset.declaration import BLOCKED, ToolDeclaration, ToolRisk

BROWSE_SHARED_BGM = ToolDeclaration(
    name="browse_shared_bgm",
    risk=ToolRisk.READ_ONLY,
    description=(
        "检索跨项目共享清权 BGM 曲库（仅返回已确认商用授权且元数据有效的曲目，按匹配度确定性排序），"
        "可按 category、mood、intensity_min/intensity_max、query、target_duration_seconds、dialogue_heavy、"
        "jianying_required 筛选，返回曲目摘要、情绪标签、响度、可用片段区间与转折点。"
    ),
    request_model=BrowseSharedBgmRequest,
    migration=BLOCKED,
    domain_key="shared_bgm_browse",
    handler=browse_shared_bgm,
    summary=browse_shared_bgm_summary,
    projection=browse_shared_bgm_projection,
)

REGISTER_SHARED_BGM = ToolDeclaration(
    name="register_shared_bgm",
    risk=ToolRisk.EDIT,
    description=(
        "将共享曲库中指定的 shared_ids 幂等登记到当前项目 BGM 库（同盘硬链接、不重复测响度），"
        "返回可在 edit_timeline 中使用的项目 bgm_id。"
    ),
    request_model=RegisterSharedBgmRequest,
    migration=BLOCKED,
    domain_key="shared_bgm_register",
    handler=register_shared_bgm,
    summary=register_shared_bgm_summary,
    projection=register_shared_bgm_projection,
)

SHARED_BGM_TOOLS = (BROWSE_SHARED_BGM, REGISTER_SHARED_BGM)

__all__ = ["BROWSE_SHARED_BGM", "REGISTER_SHARED_BGM", "SHARED_BGM_TOOLS"]
