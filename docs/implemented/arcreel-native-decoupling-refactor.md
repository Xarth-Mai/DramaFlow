# DramaFlow × ArcReel 原生化、解耦与轻量化重构

Status: implemented

## Background

现有研发模式长期维护 `Xarth-Mai/ArcReel` 的 `feat/arcreel-native` 定制分支（基线 `d5df21b6`），相对共同祖先 `78cdd396` 领先 42 个提交、改动 309 个文件（+14,016 / −1,762 行），同时落后最新上游 `ArcReel/ArcReel` `main`（`429caaf6`）105 个提交、814 个文件，其中 137 个文件存在重叠

上游 `78cdd396..429caaf6` 已退役旧版 `workflow_planner`、`script_plan` 与 `text_generation`，转向基于 `ScriptWriter` 逐批写正式脚本、`ScriptBatchEditor` 并发修订、`PendingItemsReader` 待处理清单、统一 `request_identity` 去重、`ToolRisk` 四级风险审批以及视频默认部分放行（`partial=True`）。继续在长期定制分支上人工合并将产生持续高额冲突

本次重构将体系迁移为 **ArcReel 官方固定版本源码 + DramaFlow 独立增强包 + 最小必要补丁集**，以 `DramaFlow` 作为唯一下游研发主仓库

## Design

### 架构边界与目录职责

- `upstream.lock`：固定已验证的上游仓库地址与完整 Commit SHA（`36ab53c080e1481294b6f2b24610db80268dc92e`）
- `dramaflow/`：独立 Python 增强包，承载全部可抽离业务逻辑，以 uv workspace 成员 `packages/dramaflow` 标准导入接入，禁用运行时 Monkey Patching
  - `dramaflow/providers/`：MiniMax Voice Design 后端注册辅助与 H3 Prism 策略参数
  - `dramaflow/director/` 管理发声预算和临时参考帧，导演判断见专业 Skills
  - `dramaflow/speech/`：原生短剧发声准入策略、FunASR `fa-zh` CPU 强制对齐引擎与对齐服务
  - `dramaflow/bgm/`：共享 BGM 目录检索、授权与成片音频 QC、同盘硬链接登记、Agent 工具声明（适配 `ToolRisk`）
  - `dramaflow/management/`：项目级生产暂停闸门、Hermes 远程制作管理工具（`get_production_status` / `manage_production`）
- `skills/`：独立影视专业知识 Skills（`dramaflow-directing`、`dramaflow-h3-production`、`dramaflow-bgm-scoring`、`dramaflow-delivery-qc`），装配至上游 `agent_runtime_profile/.agents/skills/`，由原生 `profile_manifest` 自动发现、物化并保留项目级修改
- `prompts/` 覆写分集、资产、画风与参考生视频模板
- `presets/drama_short.json`：短剧生产预设
- `Hermes/`：外部制作管理 Agent 资产（`SOUL.md`、`skills/arcreel-manager/SKILL.md`、`config.example.yaml`、`run.sh`），已切至上游 `get_pending_items` 与 `get_episode_source`
- `patches/`（8 个有序补丁）：仅承担模块注册、函数调用、参数透传、协议修复与最小 UI 接入，详见 [patches/README.md](../../patches/README.md)
- `scripts/arcreel_build.py`：可重复执行的上游获取、装配、补丁严格校验（`git apply --check`）、测试、镜像构建与上游更新演练工具
- `deploy/arcreel/`：锁定依赖 `uv.lock`（199 包，含 `dramaflow`、`funasr`、`torch+cpu`、`torchaudio+cpu`）、systemd 单元、发布与回滚文档，直接复用上游官方 `Dockerfile`

### 历史迁移矩阵（基于 `78cdd396..d5df21b6` 309 个文件与 `429caaf6` 对比）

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
| FunASR `fa-zh` CPU 强制字幕对齐 | `lib/speech/subtitle_alignment.py`+ `speech_presentation.py` / `presentation_read_model.py` / `presentations.py` / `planner_media.py` / `generation_tasks.py` | 引擎与对齐服务抽离至 `dramaflow/speech/`；上游在 `020-speech-and-subtitles.patch` 保留最小调用点与 `/realign` 路由 | 保持剧本唯一文本源、实音对齐、缓存复用与显式降级标记 | `test_subtitle_alignment.py` + 《小福宝》E1U7 实音对齐与烧录验证 |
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

## 原生 Agent 与稀疏参考

2026-12-17 以 DramaFlow `5f3fa103` 和 ArcReel `75bdd0c91` 为基线。优先采用 Agent 判断、原生能力、专业知识和最小必要代码。历史迁移矩阵记录此前验收范围，本节覆盖订阅、导演场记和默认故事板的旧决策

- Studio 默认剧情参考生视频，Hermes 通过 drama_short 创建项目。DeepSeek Flash 是默认文本模型，媒体预设按已启用的原生供应商及模型唯一匹配，否则沿用全局设置。外部首次开工从调用者连接中选择原生 Codex，缺失或歧义时返回问题，已有会话保持原引擎
- 创作使用 manage_episode、get_episode_script 和 patch_episode_script 的原子写入与修订冲突处理。编剧按授权区分小说和定稿。通过 delegate_task 异步派发独立工作，审片角色受原生只读工具限制。委派、模型消费及发布分别遵循授权范围
- 正式剧本是单元依据。普通单元直接引用已确认资产。正文单独一行 `[Keyframe] 描述` 使用原生分镜图任务为该单元生成一幅构图，独立调度。已有图片用 `[Keyframe: 文件名] 用途`，仅访问项目 keyframes 下的图片。extract_reference_frame 从当前版本提取指定帧，以来源单元、版本及实际微秒命名，过期版本不能再次解析。低分辨率参考按比例缩放至 Prism 最小短边，语义参考不保证精确首尾帧
- 默认不生成整板，旧项目保留 grid_storyboard 及原模式、历史版本和剪辑数据。原生图生视频和首尾帧另走既有路径。角色和对白通过原生标记、绑定、发声预算和实际预览核对，不把小说引号自动锁为对白
- 保留角色音色、字幕实音对齐、共享音乐授权、自动闪避及人物介绍。配乐按剧情决定，已放置的音乐始终核验。未完成事项随审片版说明，正式交付以实际音画、剧情与项目要求验收

装配及回归入口为 `scripts/arcreel_build.py`，专项用例见 [test_agent_first.py](../../tests/test_agent_first.py)。[历史模型迁移](../../deploy/arcreel/README.md#历史文本模型迁移)仅在隔离副本验证，实际生产质量和额度消耗留待正常授权后的制作观察

### 2026-12-17 离线验收

- 上游从 `4dbdbc1a` 前进 5 次提交，覆盖多轨剪辑、会话审批、资产库、大厅和设置。执行 `python3 scripts/arcreel_build.py upstream-check` 核对官方 main，返回 `compatible_patches`，装配 8 个补丁、4 个 Skills 和 13 个模板
- [补丁统计](../../patches/README.md)按应用到上游的行数计算，从新增 4,136、删除 665 变为新增 3,903、删除 655。030 增加了按单元引用与取帧接入，同时维持旧整板路径，新增行从 1,404 变为 1,447。主要精简发生在独立增强包，删除订阅认证、导演侧车、State + Delta 和格式准入
- `python3 scripts/arcreel_build.py test --workdir tmp/df17-qa` 通过下游 29 项、原生回归 353 项和端点契约 59 项。初次发现旧整板未绑定，限定稀疏模式后重新装配通过。追加 33 项原生项目、部分放行和能力检查，以及 2 项正式剧本修订冲突、稀疏任务和 Hermes 连接选择测试
- Studio 的 StudioLobby、StudioProjectSettings、VoiceSampleButton 和 EditTracks 共 40 项 Vitest 通过。使用构建镜像中的生产前端构建检查交付包
- 历史样本 `research/fengtian-stall-script-plan.json` 两个多镜头单元通过渲染，复核两句对白、两位角色音频顺序和无对白段。音频路径为模拟数据，取帧用合成视频，版本与迁移检查采用隔离样本。覆盖字幕对齐缓存、音乐授权和 FFmpeg 混音，未跑真实历史媒体、生产数据库、线上认证、实际付费生成或完整成片验收
- 原生 Studio 继承用户的引擎连接。首次由 Hermes 启动才按预设选择 Codex。切换前需核对原生登录、DeepSeek 和媒体模型配置，备份数据库与项目目录，处理旧路由，另行授权迁移。保留历史账单和调用标识，未触碰生产凭证
- 本地镜像 `localhost/dramaflow-arcreel:agent-first-75bdd0c9-verified` 的 ID 为 `dc8c01d4e1fa918d5e1527cad07c9bd5b780f7f63e2020a56908793b4b718f49`。断网且无宿主挂载的临时容器通过预设和工具注册断言，Uvicorn 启动后 `/health` 返回 ok，Studio 首页返回 HTTP 200 并包含 HTML。Podman 的 OCI 格式忽略 Dockerfile 的 HEALTHCHECK，托管环境需单独核对探针。工作区未提交，构建标记 `75bdd0c9+df-5f3fa103-dirty` 不能唯一识别镜像

### 2026-12-19 上游统一 Agent 和素材库

- 固定上游 `36ab53c08`。Hermes 首次开工以调用者的原生 Agent 列表和默认项选择 Codex，通过 `agent_id` 交给会话服务。保留会话、管理令牌范围和暂停检查
- 使用 `submit_generation`、`inspect_media` 与 `timestamps_seconds`，删除旧审片工具补丁。按单元提取参考帧仍通过 `extract_reference_frame`
- 时间线 v3 使用素材 ID 和 `audio_clips`，保留人物介绍、历史 BGM 授权审计与字幕对齐。音乐应用闪避，其他音轨保留各自用途，混音起点按采样点计算
- 干净装配后下游 31 项、原生 360 项、端点契约 59 项、编辑与准入专项 58 项通过。Studio 5 个测试文件 48 项通过。验证未启动实际模型生成
