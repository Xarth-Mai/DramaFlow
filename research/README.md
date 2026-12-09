# ArcReel 研发资料

研发基线为 ArcReel v0.39.0（01fe7fac5f88ce763e18ea6ebbc31cfb1335d2c8）。[能力清单](capabilities.md) [验收用例](acceptance.md) [恢复路线](../docs/proposed/arcreel-capability-recovery.md) [H3 Prism 单次多镜头实测](h3-prism-multishot-20261204.md) [详细提示词与分镜模板](h3-prism-production-prompts.md)
[MiniMax H3 官方资料、运镜与 Context-IR 对照](arcreel-h3-context-ir-20261209.md)

| 来源 | 本地归档位置（相对于 research/archive/） | 核验边界 |
| --- | --- | --- |
| S0 MiniMax H3 | sources/minimax-h3-199b7d0/；sources/h3-skills-完整包.zip | 官方固定 revision 199b7d0e1fd95e7b3eafa8c15eca692534142427。微信 ZIP 中两份指南与官方副本相同，主 Skill 文件有差异，额外的 h3-video-prompt 来源未确认为官方。[官方 Skill 和指南](https://github.com/MiniMax-AI/MiniMax-H3/tree/199b7d0e1fd95e7b3eafa8c15eca692534142427/.agents/skills/h3-prompt-writing) |
| S1 全量提示词 | handoff/sources/H3提示词原始全量(1).txt | 包含 12 个 TypeScript 段落。后补 TXT、旧归档副本和 ZIP 内原件 SHA-256 相同，均为 75232b065afe032adecce5f039ece1759eb804ff7ad050918e2bbd1b30c580e9 |
| S2 人物角色图仿版 | handoff/sources/人物角色图仿版.docx | 核对了 DOCX 中的人物正侧背加特写、道具七视角、场景八宫格、故事板与音色文字方案。独立 8K 3D CG 资料和出图待定位 |
| S3 社区流水线包 | sources/短剧视频流水线_打包.zip；samples/community-sop/ | 23 个文件，CRC 通过。两份微信原件、用户提供的网盘下载和交接清单的 SHA-256 相同，均为 f40107db00cab2bc2b09e5aad4aa2a814c0afffedea20e084fea7c1781c4c19b。已存图、WAV、15 秒视频及整包，SOP 提及的 75 条 optimizer 原始样本待定位 |
| S4 衔接经验包 | handoff/sources/衔接经验包.zip | 内有施工手册、运镜与声音规范、提示片段和研究工具，后补 ZIP 和包内原件 SHA-256 相同，均为 c45955585624a470fe7ff486c6c7b933f7ac7394b6480a42c36bcbf5158f655f。53 段《The Leash》原片待定位，当前证据为社区报告 |
| S5 12 月 3 日交接包 | sources/ArcReel-交接包-2026-12-03.zip；handoff/ | 两份附件逐字节一致，各 4,745,054 字节、20 个文件，CRC 通过，SHA-256 为 e732ad64ef5c7ed70e1c57296e6a78e0acf13d35624d993af92b8aaa1047054b。入口 START_HERE.md，docs/08 有 14 项取舍，docs/06 有 9 项用例，六张截图原样保存。ZIP 缺少清单中的 S3，匹配的 S3 已独立存档 |
| S6 团队旧工作区及 Codex 交付 | reports/legacy/、reports/visualizations/ 和 inputs/visualizations/ | 对读旧工作树、历史 Codex 记录和交付目录。报告包含失败、回执、费用、版本和旧实现索引。原始交付目录标识 2026/12/01/01a2302b-4485-72a3-ae61-9a7c21b736af |
| S7 历史原片 | samples/fengtian-multishot/、samples/ferry-detail/、samples/visualizations/ | 两段多镜头原片、两段开盖后切镜重拍、四段详略对照已重新检测切点。其余媒体的人工审片状态见能力表 |
| S8 新版原生核对 | v0.39.0 的 ArcReel/ checkout 及上线记录 | 官方源码、模拟测试与历史线上回执分别记录。公网原生 Prism 单段真实完成。[上线记录](../docs/proposed/arcreel-restart.md) |
| S9 甲方最新聊天与 U84 样稿 | client-u84-20261204/originals/ 下两张截图及 The_Real_Queen_of_the_Sea_EP01_H3_U84_CONTINUITY.docx | 当前生产口径以聊天为准。DOCX 内有 7 个可独立使用的 Clip、7 张附件表和 20 个嵌入媒体文件；用其组织方式形成《奉天1988》分镜执行样稿 |
| S10 参考生视频工作台 | [工作台参考.jpg](archive/client-u84-20261204/originals/工作台参考.jpg) | 截图展示文案、人物场景物品、视频描述词和视频产物四列，逐段重启段内时间轴。界面显示 Seedance 2.5 配置及空视频预览，证据范围限于工作台与规划方式 |
| S11 甲方前三步 | [分镜.docx](archive/client-u84-20261204/originals/分镜.docx) [固定资产与音色](archive/client-u84-20261204/originals/第一步固定资产与音色.jpg) [故事板格式](archive/client-u84-20261204/originals/故事板格式参考.jpg) | 按最新要求先分镜，再汇总全剧资产清单并出图，最后按镜序制作故事板。照片为六镜排布示例 |
| S12 第四步提示词参考 | [H3 V3 Narrative Continuity](archive/client-u84-20261204/originals/The_Real_Queen_of_the_Sea_EP01_H3_V3_NARRATIVE_CONTINUITY.docx) | 7 个独立 Clip、7 份附件表、42 个镜头和 24 条标记发声。用于参考提示词的组织、连续性和原文核对 |
| S13 最新三份甲方制作规范 | [落地记录](arcreel-client-production-standards-20261207.md) | 归档经 SHA-256 核验，含真实出图和请求重放证据 |
| S14 岗位规范及声音专项 | [落地记录](arcreel-voice-and-production-roles.md) | 原件、角色绑定、实音时间与八个专业岗位的原生入口 |
| S15 剧本编剧分析与 AI 视频步骤 | [落地与回放](arcreel-production-methods-20261209.md) | 原件校验、甲方工作稿取舍、现有专业能力映射与第六、七集离线对照 |

| 实验 | 原始报告及交付映射 |
| --- | --- |
| 奉天1988 单次多镜头 | reports/visualizations/fengtian1988-stall-h3-multishot-report.md；samples/fengtian-multishot/E1S03.mp4、E1S04.mp4、barrel-cuts.png；历史时间线 tl-5a5cc904 |
| 同场 A 单图、B 宫格、C 多参音色 | reports/visualizations/fengtian1988-stall-abc-report.md；samples/visualizations/fengtian1988-stall-abc-[a-c]-36s.mp4；C 使用旧 h3-video/multimodal_reference 路由 |
| 开盖重拍及雨夜修理铺 | reports/visualizations/fengtian1988-barrel-state-report.md；samples/fengtian-multishot/result.mp4、reaction.mp4；samples/visualizations/rainy-workshop-h3-directing-26s.mp4、rainy-workshop-grid-audit.jpg；历史时间线 tl-4bb3e0ca |
| 末班船之前整集、返工及详略 | reports/visualizations/last-ferry-acceptance.md、reports/legacy/shot-coverage-production.md、reports/legacy/ferry-h3-detail-prompts.md；samples/visualizations/last-ferry-native-episode.mp4、ferry-1224-episode*.mp4 及 samples/ferry-detail/[A-D].mp4；原文在 inputs/visualizations/ |
| 炉边的钥匙和后续导演对照 | reports/legacy/cinematic-storyboarding-guide.md；samples/visualizations/tailor-key-ab-*.mp4 与 inputs/visualizations/ 下的原文和草稿；各段成片表现待复核 |

## 资料归属与维护

- 研究结论、来源和验收定义保存在 research/。原始附件、历史全量提示词、研究工具、截图和媒体保存在本地 research/archive/，由 Git 忽略，历史首批收集 124 个文件，含 40 条 MP4；本轮原生 H3 实验追加到 h3-multishot-20261204/。校验归档可运行 `(cd research/archive && sha256sum -c SHA256SUMS)`
- 生产提示词以 ArcReel/lib/prompts/prompt_templates/ 和实际项目配置为准。未来获准的模板改动随 Fork 版本管理。自动回归放在相应的 ArcReel 测试目录，优先使用小型合成数据和获准样本
- 每轮实验引用能力和用例编号，记录问题、当前提交、原文及资产哈希、模型和模式、原生预览与脱敏实发请求、供应商回执、产物哈希、费用、用时、失败环节及人工介入。并存首次结果、失败和返工版，按相同闸门验收
