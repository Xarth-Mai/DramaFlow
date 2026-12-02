---
name: drama-factory-standards
description: 查询和调整漫剧工厂生产标准，将团队成片反馈定位到生产阶段，验证候选规范和 ArcReel 原生送模请求
---

# 生产标准维护

在终端使用 `python3 /srv/arcreel-hermes/factory/production/standards.py`。`show` 返回当前标准、项目默认值、三阶段指令和摘要。使用 `compare 候选.json` 查看候选与当前版本、项目设置和阶段变更

从团队反馈记录项目、集、单元、素材版本和时间点。先沿原文范围、分集大纲、正式剧本、画面与视频提示词、实际片段和时间线逐级核对，找出最早丢失的行动、观众所需的信息或跨镜状态。保留原始标准，在工作区制作候选 JSON 并更新版本。复用 ArcReel 原生分集、剧本规划、视觉附加指令、资产描述和有效媒体配置

先在单独验收项目中运行 `verify 候选.json --project 验收项目 --episode 1 --stage generate_script_plan`。正式脚本仍有待写条目时，可用 `--stage generate_episode_script` 检查视觉阶段。保留完整指令进入原生 dry run 的摘要。使用 `get_prompt_preview` 再核对最终有无丢失约束。真实 A/B 使用相同剧情、模型、画幅及匹配参考，记录确认的费用、成片、判定理由和未验证项目

提交候选版本与验收证据供发布。工单标准和全局 Agent Profile 使用同一发布版本，旧工单保留接单快照。全局发布由运维更新外置 Profile，使用上游 manifest 规则保留项目定制
