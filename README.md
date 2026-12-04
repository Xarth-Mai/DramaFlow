# DramaFlow

DramaFlow 管理 ArcReel 的原生部署和重启验收。`ArcReel/` 是独立 Git 检出，顶层由 DramaFlow 管理

- ArcReel Fork 为 `Xarth-Mai/ArcReel`，首个部署基线为 `v0.39.0`，上游为 `ArcReel/ArcReel`。[ArcReel 重启方案](docs/proposed/arcreel-restart.md)
- `deploy/arcreel/` 保存原生 systemd 单元和旧 API 供应商配置迁移脚本。[systemd 单元](deploy/arcreel/arcreel-native.service) [迁移脚本](deploy/arcreel/migrate-provider-config.py)
- 历史实验、资料归档、能力差距和回归用例从 [ArcReel 研发资料](research/README.md) 进入。分阶段恢复计划见 [历史能力恢复路线](docs/proposed/arcreel-capability-recovery.md)

旧版源码、文档和未提交文件已移出本目录，保存在同级私有归档 `DramaFlow-legacy-2026-12-03.3FPn4R/`
