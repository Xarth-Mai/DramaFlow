---
name: dramaflow-bgm-scoring
description: DramaFlow 短剧共享 BGM 素材库选曲、情绪与节拍布局、人声频带侧链闪避混音基准及配乐质量核查规范。在短剧剪辑配乐与成片混音时加载。
---

# DramaFlow 短剧共享 BGM 与自动配乐规范

本 Skill 定义短剧使用共享清权 BGM 曲库与原生剪辑时间线进行自动配乐的标准方法，完整 Spotting 模式、曲目分类与混音参数见 [references/bgm-scoring.md](references/bgm-scoring.md)。

## 快速执行步骤

1. **先读剧与时间线**：读取本集正式脚本与当前时间线（`get_timeline(view="detail")`），先查看项目已有配乐（`get_timeline(view="bgm")`），跨集延续主角、悬疑、反转、温情等核心主题曲。
2. **检索清权曲库**：调用 `browse_shared_bgm` 按分类（`suspense` / `reversal` / `sadness` / `warmth` / `comedy` / `romance` / `guofeng_pastoral` / `epic_action` / `calm_narrative` / `cliffhanger`）、情绪、强度与关键词筛选；需交付剪映草稿时传 `jianying_required: true`。严禁将来源或授权不明的音频纳入商业交付。
3. **幂等硬链接登记**：调用 `register_shared_bgm(shared_ids=[...])` 将选中曲目登记至项目，再用返回的 `bgm_id` 通过 `edit_timeline` 摆放。
4. **按剧情节拍布点与留白**：单段音乐跨镜头覆盖完整戏剧节拍，只在明确转折点切曲；高冲击、悲痛重场或喜剧冷场保留刻意留白；若历史素材已含原声配乐，绝不静音含对白的素材，改为缩短或避让时间线 BGM。
5. **混音基准与质量核查**：
   - 系统已对曲目做 −16 LUFS 响度归一，成片导出自动启用 250–3200 Hz 人声频带侧链闪避（开口自动下压 6–8 dB）与 −1.8 dBFS 限幅（保障 True Peak ≤ −1 dBTP）。
   - 常规对白段 `volume` 设 `0.40–0.50`，无对白高潮/钩子 `0.55–0.70`，轻声低语段 `0.30–0.38`，淡入淡出 `0.3–1.0` 秒且避免同轨非预期重叠。
   - 导出后核查音频完整性、响度、True Peak、异常静音与听感契合度，发现问题直接通过 `edit_timeline` 局部调整并重导出。
