# ArcReel 最小补丁集

每个补丁按编号顺序通过 `git apply --check` 严格校验后应用（无模糊匹配，冲突即失败）。独立业务逻辑位于 `dramaflow/`，补丁仅保留注册、调用点、参数透传、上游协议修复与最小 UI 接入。当前共 8 个补丁，按实际装配结果核对


| 补丁 | 改动规模 | 存在理由与接入边界 | 对应回归验证 |
| --- | --- | --- | --- |
| `010-provider-and-auth.patch` | 24 文件（+288 / −82） | 声明式视频 `resume_video` 空输入修复、参考音频 `encoding: "url"` 签名中继、MiniMax TTS 别名与 `trace_id` 修复、`MiniMaxVoiceDesignBackend` 与 `ChatGPT` 订阅注册挂载、`RefRole.DETAIL` 保真阶梯 | `test_chatgpt_subscription.py`、`test_minimax_voice_design.py`、`test_minimax_audio_backend.py`、`test_endpoint_definition_validator.py` |
| `020-speech-and-subtitles.patch` | 29 文件（+841 / −273） | 剧情短剧原生人声默认策略、角色克隆音色绑定校验、FunASR `fa-zh` 强制对齐挂载点（`speech_presentation` / `presentation_read_model` / `planner_media` / `generation_tasks` / `/realign` 路由） | `test_subtitle_alignment.py`、`test_speech_presentation.py`、`test_speech_rate.py`、`test_subtitle_sentences.py` |
| `030-director-and-h3.patch` | 43 文件（+1,404 / −182） | 向原生 `ScriptWriter.prompt()` 注入 `dramaflow.director` 整集导演上下文与锁定原文对白、H3/V3 渲染与 7000 字/720px/音频绑定预检、保留 v22 整段故事板开关、补迁早期 v23 内嵌时间线、整段故事板与 `edit_parent_basis` 局部修图保活、视频定点/首尾帧审查 | `test_director_and_profile.py`、`test_script_models.py`、`test_reference_video_prompt_render.py`、`test_reference_unit_request_projection.py` |
| `040-bgm-and-mixing.patch` | 6 文件（+278 / −28） | `BgmTrack.shared_id` 字段、`register_shared` 硬链接登记、共享 BGM 工具挂接、FFmpeg 250–3200Hz 人声频带侧链闪避与 −1.8 dBFS 限幅 | `test_shared_catalog_and_qc.py`、`test_timeline_final_cut.py` |
| `050-management-and-hermes.patch` | 19 文件（+285 / −33） | `api_keys.purpose` 令牌隔离、Alembic 双头合流迁移（`b44a905102ad` + `bc5f7e290a41` -> `d8f1c3a4b9e2`）、`production_pause` 暂停闸门、Hermes 远程制作管理工具（切至 `get_pending_items`）与单产物滚动唤醒 | `test_remote_mcp.py`、`test_wakeup_delivery.py`、`test_assistant_routes.py` + 生产库副本 Alembic 升级验证 |
| `060-skills-and-frontend.patch` | 44 文件（+474 / −44） | 新版剧集入口和原生 Skills 的阶段指引（指向独立 `dramaflow-*` Skills）+ 瘦身后最小前端（ChatGPT 订阅 UI、Voice Design UI、整段故事板开关、`recorded` 字幕类型与共享 BGM 工具名） | Agent Profile 物化检查 + 前端 `tsc` / `pnpm build` |
| `070-packaging-deps.patch` | 2 文件（+23 / −1） | `pyproject.toml` 将 `packages/dramaflow` 纳入 uv workspace、声明 CPU 版 FunASR/PyTorch 依赖与 `NOTICE` 署名 | 干净工作树 `uv sync --locked` 与 Podman 镜像构建 |
| `080-timeline-overlays.patch` | 18 文件（+543 / −22） | 时间线人物介绍、分割与恢复、Studio 轨道预览、导出与对白窗口闪避 | `test_postproduction_and_overlays.py`、`test_timeline_final_cut.py` |
