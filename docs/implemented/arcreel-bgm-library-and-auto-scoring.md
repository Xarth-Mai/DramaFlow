# ArcReel 短剧共享 BGM 素材库与自动配乐改造

- Status: implemented
- Scope: 共享 BGM 素材库、原生项目硬链接登记、人声频带侧链闪避、程序化音频 QC、Agent 工具与配乐 Skill、《小福宝》历史成片实测验证

## 架构与原生复用

本次改造沿用 ArcReel 原生项目级 BGM 库（`lib/bgm/`）、剪辑时间线 BGM 轨（`lib/edit_timeline/bgm.py`）、FFmpeg 整集混音（`lib/final_cut/ffmpeg_render.py`）、在线预览（`server/services/presentation/timeline_preview.py`）与剪映草稿导出（`lib/jianying_draft/archive.py`），不新增付费音乐模型、向量库或独立音频服务

- 共享曲库默认位于数据根 `global_assets/bgm/`（可用 `ARCREEL_SHARED_BGM_DIR` 覆盖），包含 `catalog.json` 语义与授权索引及 `tracks/bgm_001.mp3`–`bgm_080.mp3` 去重源音频，音视频文件不进入 Git 仓库
- 新增 `lib/bgm/shared_catalog.py` 提供共享目录解析、结构化 Pydantic 校验与多维筛选（分类、情绪、强度、关键词、剪映草稿分发授权）
- `lib/bgm/library.py` 为 `BgmTrack` 增加向后兼容的可选字段 `shared_id`，`lib/bgm/service.py` 新增 `BgmLibraryService.register_shared()`，优先以同盘硬链接将共享曲目登记到项目 `bgm/<bgm_id><ext>`（跨卷回退复制），按 `shared_id` 或 `content_digest` 幂等复用并直接沿用已测响度参数，不重复落盘也不重复测响度
- `lib/final_cut/ffmpeg_render.py` 在前景人声（有声视频片段或旁白）与 BGM 同时存在时，增加 250–3200 Hz 人声主频带侧链闪避（`sidechaincompress=threshold=0.04:ratio=4:attack=25:release=320:makeup=1:knee=4`，开口自动下压约 6–8 dB、停顿平滑回升），配合短剧适中偏饱满的 BGM 基准音量（常规对白段 `0.40–0.50`、无对白情绪高潮/钩子 `0.55–0.70`、轻声低语段 `0.30–0.38`），并将限幅器上限调整为 `0.812831`（约 −1.8 dBFS）以吸收 AAC 帧间峰值过冲，保证成片 True Peak ≤ −1 dBTP
- 新增 `lib/bgm/qc.py` 提供时间线 BGM 程序化核查（存在性、区间越界、重叠、商业与剪映分发授权）及成片音频核查（音视频流完整性、EBU R128 积分响度、True Peak、异常静音）
- 新增 Agent 工具 `browse_shared_bgm` 与 `register_shared_bgm`（`server/services/presentation/shared_bgm.py`、`server/agent_toolset/edit_timelines.py` 及前端四语工具名），升级 `edit-video` Skill（`SKILL.md` + `references/bgm-scoring.md`）并收紧 H3 提示词模板 `reference_video_prompt_authoring.md` 默认禁用视频模型自生成持续 BGM

## 首批 80 首共享曲库与授权

首批共享曲库共 80 首纯器乐影视配乐（总计 452.2 MB，全部通过 `ffprobe` 解码、FFmpeg `ebur128` 响度测量、4 秒窗口 RMS 能量分段提取及 SHA-256 去重），全部来自 Incompetech（Kevin MacLeod），统一采用 **CC BY 4.0** 授权：允许商业短剧发行、允许剪映草稿打包原始 MP3 文件、无 Content ID 风险、仅需标准署名（完整署名文本与 ISRC 已记录在每首曲目的 `source` 字段中）

| 分类 (`category`) | 数量 | 适用剧情 |
| --- | --- | --- |
| `suspense`（悬疑、危机、压迫） | 12 | 阴谋布局、反派暗算、心理博弈、危机逼近 |
| `reversal`（逆袭、反转、打脸） | 10 | 身份揭晓、强势反击、绝地翻盘、当众打脸 |
| `sadness`（悲伤、委屈、虐心） | 10 | 离别独白、古装受屈、误解心寒、隐忍牺牲 |
| `warmth`（温馨、亲情、治愈） | 8 | 萌娃日常、家庭团聚、长辈关爱、雨过天晴 |
| `comedy`（轻松、搞笑、尴尬） | 8 | 萌娃耍宝、偷听墙角、打小算盘、尴尬冷场 |
| `romance`（甜宠、浪漫、心动） | 8 | 温柔告白、初遇心动、古风月夜、甜蜜发糖 |
| `guofeng_pastoral`（古风、田园、日常） | 8 | 古装集市、乡村种田、古风院落、清晨空镜 |
| `epic_action`（高燃、战斗、史诗） | 6 | 激烈打斗、紧急追逃、拔剑对峙、大场面决胜 |
| `calm_narrative`（平静、叙事、铺垫） | 6 | 背景交代、古装叙事、人物沉思、情绪过渡 |
| `cliffhanger`（悬念、结尾、卡点） | 4 | 集末钩子、突发反转、卡点定格、重磅悬念 |
| 合计 | 80 | 全部为纯器乐、商业授权清晰、可随剪映草稿交付 |

## 验收证据

- 回归测试：ArcReel 后端 BGM / 时间线 / 成片渲染 / 剪映草稿 / Agent 工具契约测试共 65 项全部通过，`ruff check` 零告警
- 《小福宝》历史成片实测（基于 `fubao-ep01-native-replay-20261209` 隔离副本，零新增付费视频生成任务）：
  - 第 1 集《手镯一烫，千金掉进荒年》（75.333s，4 段跨镜头 BGM + 留白 + 集末钩子）：配乐前 −13.2 LUFS / +0.2 dBTP / LRA 16.3 LU；配乐后 −13.4 LUFS / −1.2 dBTP / LRA 14.1 LU，0 异常静音，剪映草稿 4/4 首引用完整，QC 零告警通过
  - 第 2 集《我不是小满》（75.000s，4 段跨镜头 BGM，跨集复用第 1 集悬疑主题 `bgm_002` -> `bgm-73c076f8`）：配乐前 −14.8 LUFS / −0.7 dBTP / LRA 20.6 LU；配乐后 −15.8 LUFS / −1.5 dBTP / LRA 18.1 LU，0 异常静音，剪映草稿 4/4 首引用完整，QC 零告警通过
  - 7 首登记曲目全部同盘硬链接（`st_ino` 一致，零额外磁盘占用），重复登记与重复导出均直接复用已有曲目与配乐方案

## 生产部署与曲库维护

1. 同步共享曲库到生产宿主机数据根（权限与 `arcreel-native` 一致，与 `projects/` 同文件系统以启用硬链接）：
   `rsync -avz tmp/shared_bgm/ papersite:/var/lib/arcreel-native/global_assets/bgm/`
2. 随下一次 ArcReel 镜像发布一并上线代码改动（容器已挂载 `/var/lib/arcreel-native`，无需额外挂载卷，也无需新增环境变量）
3. 后续扩充曲库时：核验商用与剪映交付授权后，将纯器乐文件放入 `global_assets/bgm/tracks/`，用 FFmpeg 提取 `duration_us`、`integrated_lufs`、`gain_db`、`content_digest` 与能量分段写入 `catalog.json`，并通过 `lib/bgm/shared_catalog.py` 校验即可立即被 Agent 检索使用
