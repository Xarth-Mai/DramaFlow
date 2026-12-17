# DramaFlow 专业配乐与人物登场字幕增强计划

Status: implemented
Baseline: DramaFlow `67f7b824` / ArcReel `429caaf6`

## Background

本轮针对 DramaFlow × ArcReel 短剧后期制作，在不改动 H3 视频生产流程、不引入重型常驻服务、不恢复定制 Fork 的前提下，完整实现了固定 BGM 离线分析与授权完整性、叙事配乐排序与跨集语义复用、实音发声窗口动态 Ducking、原生人物初登场 Lower-Third 身份字幕层及统一后期交付准入。

## Implemented Architecture

### 1. 固定 BGM 离线分析、排序与授权完整性
- [shared_catalog.py](../../dramaflow/bgm/shared_catalog.py)：将 `SharedBgmSource` 商用与剪映分发权限默认值改为 fail-closed（`False`），新增 `semantic_status`/`energy_curve`/`has_vocals`/`dialogue_friendly`/`unsuitable_scenes`/`loop_range` 向后兼容字段、`validate_shared_bgm_track()` 区间与指纹校验，以及 `score_shared_bgm_track()` / `search_shared_bgm()` 确定性适配度排序（支持 `target_duration_seconds` 与 `dialogue_heavy`）
- [analysis.py](../../dramaflow/bgm/analysis.py) 与 [analyze_bgm.py](../../scripts/analyze_bgm.py)：基于 FFmpeg 与轻量 CPU 音频分析实现批量离线入库，按 SHA-256 指纹一次分析长期复用，不可变目录存储，未人工/试听确认语义的曲目显式标为 `semantic_status="unconfirmed"` 且默认未授权
- [shared_bgm_service.py](../../dramaflow/bgm/shared_bgm_service.py) 与 [040-bgm-and-mixing.patch](../../patches/040-bgm-and-mixing.patch)：`register_shared` 登记前强制核验商用授权、元数据合法性与 SHA-256 内容指纹（不匹配直接拒），并在 `update_project` 锁内按 `content_digest` 完成并发去重；`get_timeline(view="bgm")` 透传已登记共享曲目的完整语义档案与署名信息

### 2. 实音发声窗口动态 Ducking 与混音稳定性
- [character_intro.py](../../dramaflow/postproduction/character_intro.py) 与 [040-bgm-and-mixing.patch](../../patches/040-bgm-and-mixing.patch)：复用 FunASR `fa-zh` 已缓存的 `timing == "recorded"` 发声时间窗口生成平滑 `volume=eval=frame` 动态 Ducking（提前 120ms 压低、结束 350ms 回升）；无可靠对齐结果时回退 250–3200 Hz 人声频带侧链并将侧链信号 `apad` 补齐至全片长度，根治对白提前结束截断 BGM 尾部的 FFmpeg 隐患

### 3. 原生人物初登场身份字幕（Timeline Overlays）
- [character_intro.py](../../dramaflow/postproduction/character_intro.py) 与 [080-timeline-overlays.patch](../../patches/080-timeline-overlays.patch)：
  - `EditTimelineContent` 新增向后兼容的 `overlays: tuple[OverlayClip, ...] = ()`（首期 `kind="character_intro"`）与 `next_overlay_number` 单调递增分配器，旧时间线 JSON 零迁移无缝读取
  - `edit_timeline` 支持 `insert_overlay` / `set_overlay` / `delete_overlay` 原子批量提交（`delete_overlay` 标为 `DESTRUCTIVE`），绑定 `clip_id + source_start_us`，片段移动自动跟随、裁切自动重算可见区间、失联/越界/缺字通过 `EditTimelineReadout.issues` 明确告警，完整支持 `copy` 与 `restore`
  - 统一呈现链路：Web 预览（`EditTimelinePlayer.tsx` 舞台 Lower-Third 叠层 + `EditTimelineTracks.tsx` `Intro` 轨道）、MP4 成片（同一次 FFmpeg `subtitles` 滤镜渲染独立 `IntroTitleL/R` 与 `IntroSubL/R` ASS 样式，支持 `burned_subtitles` / `overlays_only` / `no_subtitles` 三种独立缓存产物，保留 `burn_subtitles=false` 纯净画面语义）、剪映草稿（独立 `人物介绍` 文本轨）

### 4. 后期交付准入与 Skills 升级
- [qc.py](../../dramaflow/bgm/qc.py)：使用真实时间线时长替换占位时长，仅在项目要求配乐且传入 `allow_no_bgm=False` 时要求存在有效落在 `[0, duration_us)` 内的 BGM 片段，`allow_no_bgm=True` 不跳过已使用曲目的完整性/指纹/授权核查，区分含对白单元呈现缺失与静音单元，并统一覆盖 Agent `render_final_cut`、HTTP `POST .../final-cut` 及剪映草稿 `TimelineJianyingDraftService._checked()`（`require_jianying_license=True`）
- [dramaflow-bgm-scoring](../../skills/dramaflow-bgm-scoring/SKILL.md)、[bgm-scoring.md](../../skills/dramaflow-bgm-scoring/references/bgm-scoring.md)、[dramaflow-delivery-qc](../../skills/dramaflow-delivery-qc/SKILL.md) 与 [character-intro.md](../../skills/dramaflow-delivery-qc/references/character-intro.md) 全部更新为英文专业规范

## Verification Evidence

- `python3 scripts/arcreel_build.py check-patches`：`OK: commit=429caaf6f434 patches=8 skills=4 prompts=12`
- `python3 scripts/arcreel_build.py test`：**367 项全部通过**（26 DramaFlow 含 [test_postproduction_and_overlays.py](../../tests/test_postproduction_and_overlays.py) + 282 ArcReel + 59 `arcreel-market-core`）
- `ruff check dramaflow scripts tests`：0 errors
- `python3 scripts/arcreel_build.py upstream-check --commit b7d3c55fe7ee`：`status: compatible_patches`（8 个补丁全部兼容）
- 前端与生产镜像构建：`tsc --noEmit && tsc --noEmit -p e2e && vite build` 0 errors，完整生产镜像经非 root（`985:978`）启动冒烟测试通过
- 《小福宝》第 1 集隔离副本真实素材验收（`tl-d2f6b9f4`，75.32s，零 H3 付费）：
  - `burned_subtitles`：`34.64 MB`（`11.0s`），`LUFS=-14.2`, `TP=-1.1 dBTP`, `LRA=10.6 LU`, `silences=0`, `passed=True`
  - `overlays_only`：`34.55 MB`（`11.07s`），`LUFS=-14.2`, `TP=-1.1 dBTP`, `LRA=10.6 LU`, `silences=0`, `passed=True`
  - `no_subtitles`：`34.53 MB`（`11.48s`），`LUFS=-14.2`, `TP=-1.1 dBTP`, `LRA=10.6 LU`, `silences=0`, `passed=True`
  - 剪映草稿：`0.39s`，导出独立 4 轨 `['video', '字幕', '人物介绍', 'BGM']` 且通过剪映分发授权检查
