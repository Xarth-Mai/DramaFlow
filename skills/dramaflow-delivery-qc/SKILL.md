---
name: dramaflow-delivery-qc
description: DramaFlow 短剧审片、接缝边界核验、实音字幕核查、技术全量解码审计与 Word 审稿单规范。在视频验收、剪辑审片、返修定界与正式交付前加载。
---

# DramaFlow 审片与交付质检规范

本 Skill 定义短剧样本与整集正式交付的画面、动作连续性、声音字幕与技术解码验收标准。

- 深度审片标准（因果追踪、静止漂移、穿帮与报告格式）见 [references/footage-review-criteria.md](references/footage-review-criteria.md)。
- 导演与软件职责边界、审稿单规范与声源标记见 [references/production-delivery.md](references/production-delivery.md)。
- Word 提示词审稿单模板位于 [references/prompt-review-template.docx](references/prompt-review-template.docx)。

## 核心验收闭环

1. **先盲看理解，再对照脚本**：使用 `inspect_video_units` 审片时，先描述画面实际传达的动作、情绪和人物关系，再逐项对照正式脚本、镜号、原文台词与资产设定图。发现分格拼图、画中画、多头/变脸、未授权字幕或水印立即判为生成缺陷。
2. **关键接缝边界核验**：存在动作接力、姿态变化、换装或道具交接的相邻单元，按播放顺序调用 `inspect_video_units(unit_ids=[...], boundary_frames=true)` 对比前段末帧与后段首帧；对疑似穿帮、口型错配或切点争议使用 `at_seconds` 定点抽帧。
3. **实音字幕与声音核查**：
   - 成片默认采用内置 FunASR `fa-zh` 强制对齐的实音时间戳；若 `alignment_needs_check` 为真或发现字幕偏离发声，先排查实际音频内容，再通过局部重对齐接口或修正问题单元解决，不把估算时间戳当作实音验收通过。
   - 重点核听每句尾字是否被截断、说话人音色是否串线、画内非说话人是否错误开口。
4. **技术全量解码审计**：正式交付前运行媒体解码核查脚本：
   `python3 .agents/skills/dramaflow-delivery-qc/scripts/audit_media.py "$(command -v ffprobe)" "$(command -v ffmpeg)" <qc-input.json>`
   检查所有选中版本和成片的解码完整性、分辨率、帧率、音轨与时长容差。
5. **最小化精准返修**：能通过时间线精准裁切修复且保留完整叙事的接缝问题交给剪辑；属于动作/表演/对白/穿帮等源片缺陷的，定位到最早出错环节局部返修并复检相邻接缝。存在未解决剧情或对白缺陷的成片只能标为审阅版（review cut），不得标为正式可交付。
