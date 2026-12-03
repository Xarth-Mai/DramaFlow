# DramaFlow

DramaFlow 管理 ArcReel 的原生部署和重启验收。`ArcReel/` 是独立 Git 检出，顶层由 DramaFlow 管理

- ArcReel Fork 为 `Xarth-Mai/ArcReel`，首个部署基线为 `v0.39.0`，上游为 `ArcReel/ArcReel`。[ArcReel 重启方案](docs/proposed/arcreel-restart.md)
- `deploy/arcreel/` 保存原生 systemd 单元和旧 API 供应商配置迁移脚本。[systemd 单元](deploy/arcreel/arcreel-native.service) [迁移脚本](deploy/arcreel/migrate-provider-config.py)

旧版源码、文档和未提交文件已移出本目录，保存在同级私有归档 `DramaFlow-legacy-2026-12-03.3FPn4R/`
