# DramaFlow · Continuity & Script Supervision Upgrade

Status: archived
Baseline: DramaFlow `7682e7e0` / ArcReel `429caaf6`

## Background

DramaFlow 已在 `7682e7e0` 补齐了导演、镜头语言、表演、场记与后期精修知识，并拥有 `EpisodeDirectionContext`、跨批次 `ScriptWriter` 注入、同场景上一故事板参考与 `inspect_video_units(boundary_frames, at_seconds)`。本轮解决的核心缺口在于 **Execution** 与 **Grounding**：

- 导演上下文与跨集交接原以自由文本为主，缺少轻量稀疏结构化的 State + Delta 连续性事实与确定性校验
- `EpisodeDirectionContext`（`direction.json`）与正式脚本内 `direction` 存在双入口，缺少写稿前统一读写与同步契约
- 原先未区分 `Planned`（计划）、`Observed`（已生成版本实际观察）与 `Selected`（时间线裁切后最终保留）三层事实，素材重生成或修改剪辑切点后无法自动识别过期接缝依据
- 故事板、H3 连续生成与时间线交付缺少按接缝类型（`independent` / `same_scene` / `continuous_action` / `time_jump` / `scene_change`）驱动的确定性校验与闭环工具

## Implementation

- **P0 连续性基础设施**：
  - 新增 `dramaflow/director/continuity.py`：实现稀疏 State + Delta 模型（`CharacterProportion`、`SceneSpatialMap`、`CharacterActionState`、`PropState`、`ContinuityStateSnapshot`、`UnitContinuityContract`、`ObservedUnitState`、`SelectedUnitState`、`ContinuityFinding`、`EpisodeContinuityLedger`），复用 `episodes/ep_N/direction.json` 持久化，不建独立场记数据库
  - 更新 `dramaflow/director/episode_direction.py`：统一 `load_episode_direction()` 合并 `script["direction"]` 与 `direction.json`；升级 `summarize_prior_episode_closing()` 按 `Selected -> Observed -> Planned` 优先承接；为并发读改写增加 `fcntl.flock` 文件锁；修复 `validate_reference_video_units()` 调用 `validate_v3_storyboard_prompt()` 的签名不匹配
- **P1/P2/P3 原生工具与最小上游补丁**：
  - 新增 `dramaflow/director/tools.py`：注册 3 个原生 Agent 工具 `save_episode_direction`（`EDIT`）、`record_unit_observation`（`EDIT`）、`audit_episode_continuity`（`READ_ONLY`，自动纳入 `REVIEW_ROLE_TOOL_IDS`），覆盖 State + Delta 校验、视频版本失效检测与真实 `EditTimelineReadout` 切点（`source_in`/`source_out`/`basis_version`）审计
  - 更新 `patches/030-director-and-h3.patch`：仅在 `lib/script/script_writer.py` 传入当前 `script` 并在 `server/agent_toolset/toolset.py` 注册 `*CONTINUITY_TOOLS`（上游净增 7 行）
  - 核实生产端 `h3-video-prism` 为多图参考模式（`max_reference_images=9`，未暴露 `start_image` 精确首帧接口），将反累积漂移与 `seam_type` 调度写入英文版 Skills 与导演模板（`prompts/templates/director/episode_direction.md`、`skills/dramaflow-directing/SKILL.md`、`skills/dramaflow-h3-production/SKILL.md`、`skills/dramaflow-delivery-qc/SKILL.md`）

## Verification Evidence

- **11 类历史回归样本全覆盖**：新增 `tests/test_continuity_and_supervision.py`，零付费覆盖手镯抓握、趴伏转坐起、门外偷听、红盖变蓝盖、提前换装、对白人物乱动、角色声音错配、动作重复、上一集状态变化、素材重新生成、修改剪辑切点及原生工具注册
- **全量构建与测试**：`python3 scripts/arcreel_build.py check-patches` 通过（`commit=429caaf6f434 patches=8 skills=4 prompts=12`）；`python3 scripts/arcreel_build.py test` 全部通过（DramaFlow 39 passed + ArcReel 282 passed + `arcreel-market-core` 59 passed，共 380 passed）；`ruff check dramaflow scripts tests` 零告警
- **候选上游演练**：`python3 scripts/arcreel_build.py upstream-check --commit b7d3c55fe7ee` 返回 `status: "compatible_patches"`
- **历史真实素材零付费回放**：在 `tmp/xiaofubao_validation/projects/fubao-ep01-native-replay-20261209` 隔离副本上对第 1 集时间线 `tl-889b79d7`（6 clips，末镜 `E1U12` v1）执行 `audit_timeline_seams()` 与第 1→2 集跨集承接，结果 `findings=0`、`handoff_truth_level="selected"`
- **未执行项**：按零付费边界未发起新的真实 H3 付费视频生成，生产指标对比待授权单集实拍验收

## Archive Reason

计划、观察和剪辑状态已由正式剧本、实际版本和时间线承接，移除独立 State + Delta 写入和语义审查工具，见[当前决策](../implemented/arcreel-native-decoupling-refactor.md)
