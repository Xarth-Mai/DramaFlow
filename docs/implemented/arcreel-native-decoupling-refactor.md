# DramaFlow × ArcReel 原生化、解耦与轻量化重构

Status: implemented

## Background

现有研发模式长期维护 `Xarth-Mai/ArcReel` 的 `feat/arcreel-native` 定制分支（基线 `d5df21b6`），相对共同祖先 `78cdd396` 领先 42 个提交、改动 309 个文件（+14,016 / −1,762 行），同时落后最新上游 `ArcReel/ArcReel` `main`（`429caaf6`）105 个提交、814 个文件，其中 137 个文件存在重叠

上游 `78cdd396..429caaf6` 已退役旧版 `workflow_planner`、`script_plan` 与 `text_generation`，转向基于 `ScriptWriter` 逐批写正式脚本、`ScriptBatchEditor` 并发修订、`PendingItemsReader` 待处理清单、统一 `request_identity` 去重、`ToolRisk` 四级风险审批以及视频默认部分放行（`partial=True`）。继续在长期定制分支上人工合并将产生持续高额冲突

本次重构将体系迁移为 **ArcReel 官方固定版本源码 + DramaFlow 独立增强包 + 最小必要补丁集**，以 `DramaFlow` 作为唯一下游研发主仓库

## Design

### 架构边界与目录职责

- `upstream.lock`：固定已验证的上游仓库地址与完整 Commit SHA（`4dbdbc1ac9e2030d781b037d50b6966b4c4ab7b4`）
- `dramaflow/`（26 文件、4,259 行）：独立 Python 增强包，承载全部可抽离业务逻辑，以 uv workspace 成员 `packages/dramaflow` 标准导入接入，禁用运行时 Monkey Patching
  - `dramaflow/auth/`：ChatGPT 订阅 OAuth、CLI、Responses 文本后端适配与 FastAPI 路由
  - `dramaflow/providers/`：MiniMax Voice Design 后端注册辅助与 H3 Prism 策略参数
  - `dramaflow/director/`：整集导演构思上下文侧车持久化与 `ScriptWriter.prompt()` 注入、原文对白锁定、多镜头/时码/语速/V3 提示词确定性校验
  - `dramaflow/speech/`：原生短剧发声准入策略、FunASR `fa-zh` CPU 强制对齐引擎与对齐服务
  - `dramaflow/bgm/`：共享 BGM 目录检索、授权与成片音频 QC、同盘硬链接登记、Agent 工具声明（适配 `ToolRisk`）
  - `dramaflow/management/`：项目级生产暂停闸门、Hermes 远程制作管理工具（`get_production_status` / `manage_production`）
- `skills/`（12 文件、353 行）：独立影视专业知识 Skills（`dramaflow-directing`、`dramaflow-h3-production`、`dramaflow-bgm-scoring`、`dramaflow-delivery-qc`），装配至上游 `agent_runtime_profile/.agents/skills/`，由原生 `profile_manifest` 自动发现、物化并保留项目级修改
- `prompts/`（13 文件、353 行）：最小必要资产与分集提示词模板覆写（角色四视图、场景平面+四向视图、道具多视角、`episode_plan` 短剧规则、`reference_video/unit.md` 与独立 `director/episode_direction.md`）
- `presets/drama_short.json`：短剧生产预设
- `Hermes/`（5 文件、132 行）：外部制作管理 Agent 资产（`SOUL.md`、`skills/arcreel-manager/SKILL.md`、`config.example.yaml`、`run.sh`），已切至上游 `get_pending_items` 与 `get_episode_source`
- `patches/`（8 个有序补丁）：仅承担模块注册、函数调用、参数透传、协议修复与最小 UI 接入，详见 [patches/README.md](../../patches/README.md)
- `scripts/arcreel_build.py`（411 行）：可重复执行的上游获取、装配、补丁严格校验（`git apply --check`）、测试、镜像构建与上游更新演练工具
- `deploy/arcreel/`：锁定依赖 `uv.lock`（199 包，含 `dramaflow`、`funasr`、`torch+cpu`、`torchaudio+cpu`）、systemd 单元、发布与回滚文档，直接复用上游官方 `Dockerfile`

### 全量能力迁移矩阵（基于 `78cdd396..d5df21b6` 309 个文件与 `429caaf6` 对比）

| 能力领域 | 原实现规模与状态 | 目标形态 | 保留/删改理由 | 验证方式 |
| --- | --- | --- | --- | --- |
| 旧工作流状态机与两阶段脚本规划（`workflow_*`、`script_plan_*`、`text_generation.py`、`script_generator.py`） | 下游改动 2,500+ 行；上游 `429caaf6` 已整体删除 | **删除旧实现**，改用上游 `write_script` / `redo_script` / `patch_episode_script` / `get_pending_items` | 不恢复已退役旧基础设施；保留的是导演方法、上下文与校验能力 | 原生写稿、续写与并发修订测试 |
| 整集导演构思、对白锁定与多镜头/V3 确定性校验 | 原散落于 `text_generation_direction.py`、`production_context.py`、`source_dialogue.py`、`director_validation.py`、`draft_validation.py` | 抽离至 `dramaflow/director/`；通过 `030-director-and-h3.patch` 将导演上下文注入 `ScriptWriter.prompt()` 并在写入/准入边界执行校验 | 保持整集导演依据进入逐批写稿并防止原文丢失、错配和超长 | 单元测试 + 《小福宝》历史脚本回放 |
| 整段故事板（Segment Storyboard）与局部修图保活（`edit_parent_basis`） | 原散落于 `storyboard_sequence.py`、`generation_input.py`、`planner_assets.py`、`image_edit_tasks.py`、`request_projection.py` | 保留于 `030-director-and-h3.patch` 最小接入点 | 维持 H3 REF2VA 整板生产与局部修图不失效 | 故事板装配与局部返修回归测试 |
| 自动滚动生产与逐产物唤醒 | 原含 `workflow_planner` 滚动规划 + `wakeup_delivery` 逐产物唤醒 + `videos.py` `ready_only` | `videos.py` 采纳上游默认 `partial=True`；保留 `wakeup_delivery` `generation_progress` 与 `dramaflow-*` 滚动生产 Skills | 避免整批阻塞，删除冗余状态机 | 唤醒投递与批量部分放行测试 |
| 影视专业知识与 Agent Skills | 原改写全部 10 个原生 `SKILL.md` 为英文并内联专业知识（20 文件） | 原生 Skills 恢复上游 `429caaf6` 原版并在 `060-skills-and-frontend.patch` 仅做 10 行引用；影视方法论与脚本/模板抽离为 4 个独立 `dramaflow-*` Skills | 彻底解耦上游工具契约与影视制作知识；自动物化且保留项目级自定义 | `profile_manifest` 装配与容器内目录验证 |
| ChatGPT 订阅认证与 Responses 文本接入 | `lib/infra/chatgpt_subscription.py`、`scripts/chatgpt_subscription.py`、`video_runtime/text.py`、路由与前端 | 抽离至 `dramaflow/auth/`；上游留最小调用点与 `ChatGPTSubscriptionSection` 前端 | 集中维护 OAuth、SOCKS5、JWKS、刷新与登出，降低上游摩擦 | `test_chatgpt_subscription.py` 与容器路由实测 |
| 声明式供应商协议修复与 MiniMax 别名/Voice Design | 签名音频 `encoding: "url"`、`resume_video` 空输入修复、MiniMax 别名与 `trace_id`、`minimax-voice-design` | `MiniMaxVoiceDesignBackend` 与 H3 Prism 策略迁入 `dramaflow/providers/`；协议修复以 `010-provider-and-auth.patch` 保留；模型上限与单价沿用原生配置 | 线上 SparkCine H3 Prism 与 TokenHub Voice Design 强依赖，避免 422 与续跑崩溃 | 端点校验、签名中继、Voice Design 单测 |
| 剧情短剧声音策略与角色音色绑定 | `character_voice.py`、`audio_utils.py`、`narration_delivery.py`、`speech_composition`、`reference_video_tasks.py` | 核心准入策略迁入 `dramaflow/speech/narration_admission.py`；上游通过 `020-speech-and-subtitles.patch` 融合 `with_staged_reference_audio` 与新版 `utterances` | 维持 H3 默认参考音频、原生对白/心声归属与防漂移校验，保留其他模式 TTS | 声音策略、参考音频校验与角色绑定测试 |
| FunASR `fa-zh` CPU 强制字幕对齐 | `lib/speech/subtitle_alignment.py`（775 行）+ `speech_presentation.py` / `presentation_read_model.py` / `presentations.py` / `planner_media.py` / `generation_tasks.py` | 引擎与对齐服务抽离至 `dramaflow/speech/`；上游在 `020-speech-and-subtitles.patch` 保留最小调用点与 `/realign` 路由 | 保持剧本唯一文本源、实音对齐、缓存复用与显式降级标记 | `test_subtitle_alignment.py` + 《小福宝》E1U7 实音对齐与烧录验证 |
| 共享 BGM 素材库、QC 与人声频带侧链闪避 | `shared_catalog.py`、`qc.py`、`shared_bgm.py`、`ffmpeg_render.py` | 目录、QC、登记与 Agent 工具（适配 `ToolRisk`）抽离至 `dramaflow/bgm/`；上游在 `040-bgm-and-mixing.patch` 留 `shared_id`、工具挂接与混音参数 | 保持 80 首跨项目硬链接曲库、−1.8 dBFS 限幅与人声闪避 | `test_shared_catalog_and_qc.py` + EP01 成片渲染与音频 QC |
| Hermes 外部制作管理与 `api_key_purpose` | `Hermes/`、`bc5f7e290a41_api_key_purpose.py`、`production_pause.py`、`production_management.py`、`remote.py`、`auth.py` | `Hermes/` 迁至主仓顶层并切至 `get_pending_items`；工具与暂停逻辑迁入 `dramaflow/management/`；Alembic 新增空 merge revision `d8f1c3a4b9e2` 合流 `b44a905102ad` 与 `bc5f7e290a41` | 保护生产库迁移路径与 `production_manager` 令牌隔离 | 生产库只读副本 Alembic 升级与 Remote MCP 权限测试 |
| 前端与配置瘦身 | 下游改动 47 个 `frontend/src` 与 6 个 E2E 快照 | 删除旧工作流面板/脚本预览、无用 fixture、E2E 旧快照及已被上游覆盖的 `res.blocked`；在 `060-skills-and-frontend.patch` 仅保留订阅 UI、Voice Design UI、整段故事板入口、`recorded` 类型与 BGM 工具名 | 显著降低前端升级冲突，不另建第二套前端 | 前端 `tsc --noEmit` 与 `vite build`（5,075 模块） |

## Alternatives

1. 继续维护长期 `Xarth-Mai/ArcReel` 分支并手工 rebase/merge 上游 `429caaf6`：冲突面广（137 个重叠文件），未来每次上游重构都重复付出高额合并成本，不符合解耦目标
2. 运行时 Monkey Patching 注入增强：侵入私有实现，上游重构易静默失效且难以静态检查与测试，明确否决
3. 采用本方案（固定上游 + 独立 Python 包 + 原生 Skills + 最小 Git 补丁集）：边界清晰、可静态验证、冲突显式失败，且不依赖上游 PR

## Acceptance Criteria

- `DramaFlow` 仓库独立包含重建与运行增强版 ArcReel 所需的全部源码、Skills、Prompts、Hermes 资产、补丁与构建脚本
- `scripts/arcreel_build.py` 可从干净工作树基于 `upstream.lock`（`429caaf6`）完整装配、校验并应用全部补丁、安装依赖、通过测试并构建可启动的 Podman 生产镜像
- 生产数据库隔离副本（处于 `bc5f7e290a41`）成功升级至合流 head，历史项目（含《小福宝》）、任务、API Keys 与媒体引用完整可读
- 独立模块测试、上游兼容性测试、历史零付费回归测试与另选上游版本的更新演练全部通过
- 产出完整最终交付报告，并按 `spec-lifecycle` 将本 Spec 移入 `docs/implemented/`

## Implementation

- 历史基线冻结：旧定制分支本地标记 `archive/feat-arcreel-native-20261213`（指向 `d5df21b6`）
- 补丁与静态校验：`python3 scripts/arcreel_build.py check-patches` 通过（7 补丁、4 独立 Skills、12 Prompt 覆写）；`ruff check dramaflow scripts tests` 0 错误
- 全量单元测试：`python3 scripts/arcreel_build.py test` 通过 **359 项测试**（18 DramaFlow 测试 + 282 ArcReel 单元/集成测试 + 59 `arcreel-market-core` 测试）
- 生产数据库迁移演练（隔离副本 200 MB）：`alembic upgrade head` 从 `bc5f7e290a41` 执行 `b44a905102ad` 并合流至 `d8f1c3a4b9e2 (head)`，`PRAGMA integrity_check = ok`，`PRAGMA foreign_key_check = []`，完整保留 2 个 API Key、872 条任务、1,445 条调用记录、11 个 Agent 会话与 6,814 条消息、6 个自定义供应商及 41 个模型
- 历史项目零付费回放：生产项目 `proj-45853675`（《奉天1988》，18 集 / 11 单元）与本地《小福宝》（`fubao-ep01-native-replay-20261209`）均无错完成 v22 → v23 迁移；18 个 H3 单元渲染最大 5,911 字符且角色音频绑定完整；FunASR `fa-zh` 在 `E1U7` 实音对齐返回 `timing=recorded, cues=7, needs_check=False`；共享 BGM `bgm_002` 同盘硬链接 `same_inode=True`；`tl-d2f6b9f4`（75.32s、6 视频片段、4 段 BGM）`audit_timeline_bgm` 0 异常，真实 `FinalCutService.render(..., subtitles="burned_subtitles")` 导出 36.3 MB MP4，`audit_exported_audio` 通过（`-14.3 LUFS`、`True Peak -1.0 dBTP`、`LRA 10.7 LU`、0 异常静音）
- 上游更新演练：`upstream-check --commit b7d3c55fe7ee`（`main~1`）通过；`upstream-check --commit aa26c491ba33`（`main~5`）按预期 fail-fast 精准定位 `030-director-and-h3.patch` 在 `lib/script/script_writer.py` 的冲突
- 容器构建与运行验证：`scripts/arcreel_build.py build-image` 从干净工作树构建 `localhost/dramaflow-arcreel:429caaf6-refactor`（2.34 GB，含 `pnpm build` 与 199 锁定 Python 包）；在独立容器加载迁移后生产库副本启动，`/health` 返回 `status=ok` 与 `commit=429caaf6+df-4de81854`，`/api/v1/chatgpt-subscription`、`/api/v1/system/config`、前端 `/`（HTTP 200）及 `/mcp` 鉴权（HTTP 401）均正常
- 待授权后续项：真实付费全流程单集生成验收及 `papersite` 线上生产切换（需先获得付费与停机切换确认并执行线上快照备份）

## 2026-12-16 上游同步

- 从 `429caaf6f434` 更新至 `4dbdbc1ac9e2`，保留官方按镜头选模型、批次宫格和字幕改字流程。参考生视频项目仍用 `grid_storyboard` 控制整段故事板，剧集入口和 `generate-storyboard` 承接原分散的视频指导
- 交付审计通过 `EditTimelineStore.read_revision` 读取指定修订。分割时按源时间将后段人物介绍转移到新片段，恢复修订时比较浮层变更
- 旧版和新版均使用项目 v23，早期 v23 已完成原文迁移但仍内嵌时间线修订。对这类项目只执行上游剪辑迁移，保留现有 v2 时间线，不重复执行原文迁移。升级及回滚注意事项见[部署说明](../../deploy/arcreel/README.md)
- 本地验收使用 `scripts/arcreel_build.py` 的 `check-patches`、`test` 与迁移专项回归。合成 v22 和早期 v23 样本均能保留参考生视频开关、读取历史浮层并在二次启动跳过迁移。前端复用本地依赖完成类型检查、Vite 构建与设置及剪辑用例，未验证生产数据或付费生成

## 2026-12-16 订阅入口与网络

Agent 登录沿用上游各引擎的认证流程。项目文本订阅保留独立凭证和适配器，在原生供应商设置中显示本地连接状态，模型选择复用默认模型页面。能力检查不加载凭证，实际选择订阅模型时验证会话和模型目录。移除专用代理，由宿主机管理出站。订阅后端 3 项与设置页 6 项测试通过，未验证两类凭证互通
