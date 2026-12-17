# DramaFlow

DramaFlow 是 ArcReel 增强版的唯一下游研发主仓库，采用「ArcReel 官方固定版本源码 + DramaFlow 独立增强包 + 最小必要补丁集」架构，不再长期同步维护完整定制 Fork

- 上游版本锁定：[upstream.lock](upstream.lock)（当前固定 `ArcReel/ArcReel` `75bdd0c91f51b90033cf9b85dcf260b6277de2a4`）
- 独立 Python 增强包：`dramaflow/`（`providers`、`director`、`speech`、`bgm`、`management`）
- 独立影视制作 Skills：`skills/`（`dramaflow-directing`、`dramaflow-h3-production`、`dramaflow-bgm-scoring`、`dramaflow-delivery-qc`，装配进上游 `agent_runtime_profile/.agents/skills/` 由原生 `profile_manifest` 自动物化）
- 最小必要模板覆写与预设：`prompts/`、[drama_short.json](presets/drama_short.json)
- 外部制作管理 Agent：[Hermes/](Hermes/README.md)（Arc 喵，使用原生 `get_pending_items` 与 `production_manager` 令牌）
- 有序上游补丁集：[patches/README.md](patches/README.md)（8 个最小接入补丁，严格 `git apply --check` 校验）
- 构建与更新工具：[scripts/arcreel_build.py](scripts/arcreel_build.py)（支持 `prepare`、`check-patches`、`test`、`build-image`、`upstream-check`）
- 部署、迁移与回滚说明：[deploy/arcreel/README.md](deploy/arcreel/README.md)
- 架构 Spec 与历史研发资料：[arcreel-native-decoupling-refactor.md](docs/implemented/arcreel-native-decoupling-refactor.md)、[research/README.md](research/README.md)
- [影视专业制作升级与验收记录](docs/proposed/dramaflow-cinematic-production-upgrade.md)

## 短剧创作

原生 Codex 负责整集导演、分批写入正式剧本、审片与剪辑，DeepSeek Flash 处理项目文本任务。普通单元用确认资产直出 H3 多镜头视频，复杂调度可用单元关键帧或实际视频取帧。已有整段故事板项目保留原模式

[原生工作流与兼容性](docs/implemented/arcreel-native-decoupling-refactor.md) · [配置迁移](deploy/arcreel/README.md#历史文本模型迁移)

## 常用命令

```sh
# 校验上游锁版本、8 个补丁、独立 Skills 与 Prompt 装配兼容性
python3 scripts/arcreel_build.py check-patches

# 从干净临时工作树装配并运行 DramaFlow + ArcReel 补丁边界回归测试
python3 scripts/arcreel_build.py test

# 从干净临时工作树构建可追踪标签的 Podman 生产镜像
python3 scripts/arcreel_build.py build-image --tag localhost/dramaflow-arcreel:latest

# 对任意候选上游提交执行非破坏性补丁兼容性演练
python3 scripts/arcreel_build.py upstream-check --commit <upstream_sha>
```

旧定制 Fork `Xarth-Mai/ArcReel` 的 `feat/arcreel-native` 分支（`d5df21b6`）已本地标记为 `archive/feat-arcreel-native-20261213` 留作历史归档，不再作为长期开发主线；旧版源码归档保留在同级目录 `DramaFlow-legacy-2026-12-03.3FPn4R/`
