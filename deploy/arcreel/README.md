# ArcReel 生产发布

papersite 的 ArcReel 使用 Podman 镜像，运行数据保存在宿主机的 `/var/lib/arcreel-native`。进程沿用 `arcreel-native` 的 UID/GID。容器绑定回环端口 `1241` 并使用宿主网络，保留反代入口。容器关闭宿主代理环境变量透传，出站遵循宿主网络路由。现有 `runtime.env` 由服务器维护

## 构建、更新与发布

生产镜像直接从 DramaFlow 主仓库基于 [upstream.lock](../../upstream.lock) 和锁定依赖 [uv.lock](uv.lock) 从干净临时工作树构建，复用上游官方 `Dockerfile`，并在镜像标签记录 `org.dramaflow.upstream_commit`、`org.dramaflow.commit` 与 `org.dramaflow.build_id`

```sh
# 1. 校验补丁与测试
python3 scripts/arcreel_build.py check-patches
python3 scripts/arcreel_build.py test

# 2. 构建生产镜像（自动写入 BUILD_COMMIT 与 OCI Labels）
python3 scripts/arcreel_build.py build-image --tag localhost/dramaflow-arcreel:<release_tag>

# 3. 升级上游前对候选提交执行非生产兼容性演练
python3 scripts/arcreel_build.py upstream-check --commit <candidate_sha>
```

装载镜像后先在独立数据副本和回环端口验证数据库 Alembic 迁移、已有项目和 Agent。生产启动前保留一致性的 SQLite 数据库与项目快照（例如 `sqlite3 /var/lib/arcreel-native/arcreel.db ".backup ..."`），确认队列空闲，再切换至 `arcreel-podman.service`。`/etc/arcreel-native/podman-release.env` 指定 `ARCREEL_IMAGE` 和完整 `ARCREEL_BUILD_COMMIT`

## 回滚与数据库兼容性

从 `429caaf6f434` 升级到 `4dbdbc1ac9e2` 时，项目已为 v23 也可能包含 v1 时间线。新版会将内嵌修订拆入历史存储，主文件保留最新修订。先在副本验证旧修订、人物介绍和整段故事板开关，检查迁移报告的 `timeline_range_unknown`，无法还原入出点的片段需重新确认。回滚时恢复升级前配套的项目目录、历史存储和数据库快照

原 `arcreel-native.service`、旧镜像（如 `localhost/dramaflow-arcreel:d5df21b`）及其数据快照保留供回滚。由于新架构引入 Alembic 合流迁移 `d8f1c3a4b9e2`（合流上游 `b44a905102ad` 与下游 `bc5f7e290a41`），新增 `agent_session_inputs` 表与 `batches.origin_input_command` 列，且历史项目目录在首次读取时由 v22 迁移至 v23，不可逆迁移禁止仅切回旧镜像。回滚必须先停止容器，保全切换后新增内容，恢复发布前一致的数据库与项目目录快照，再启动旧镜像并核对服务健康与任务状态。只有一个实例可以写生产数据。发布后核验健康提交号、原生工作流、MCP 和 Agent 运行时

## 上线通知

每次 ArcReel 更新完成线上部署并通过发布后核验后，由发布执行人通过 DramaFlow Hermes 向对应的企微群发送一条 Markdown 更新日志

- 标题用 `# 🚀 ArcReel 更新日志 · YYYY.MM.DD`，下一段用 `**版本周期：起始日期 → 截止日期**`
- 按实际改动用带 emoji 的二级标题分组，每项改动写成一条项目符号。用「🟢 当前生产进展」记录已核实的上线和验收结果，末尾可用一段 🐾 小结
- 在 `ssh papersite` 上使用 DramaFlow 的 `arcreel-hermes.service` 对应的机器人 `Drama`。通过 `runuser -u arcreel-hermes -- /srv/arcreel-hermes/bin/hermes send --list wecom` 核对企微目标，并在 `/srv/arcreel-hermes/data/channel_directory.json` 确认其为群聊
- 使用 `runuser -u arcreel-hermes -- /srv/arcreel-hermes/bin/hermes send --json --to "wecom:$chat_id" --file - < changelog.md` 发送，核对回执中的 `success: true` 和 `message_id`

生产 Agent 通过 `CLAUDE_CODE_AUTO_COMPACT_WINDOW=256000` 设置 Claude Code 自动压缩窗口。此值随 systemd 服务传入容器和 Claude Code 进程

## SparkCine 模型限制与计价

以下为 2026-12-08 在生产设置页对应的原生模型 API 上核对的配置和人民币账本单价。迁移时在各模型的「供应商设置」输入附件能力覆盖，在「模型信息」维护单价。保留原有端点、启用状态及倍率

| 供应商模型 | 素材及执行限制 | 人民币单价 |
| --- | --- | --- |
| `img-2-5f`、`img-2-5s` | 每次出图最多 8 张参考图，包含实际装入请求的前序故事板等参考 | ¥0.02/输出张；图像输出 token 费率为 0 |
| `h3-video` | 4–30 秒；最多 9 张参考图、3 段音频，音频合计 15 秒；正文 7,000 字符 | 480p ¥0.015/秒；720p 和已登记的 768p ¥0.025/秒 |
| `h3-video-prism` | 4–30 秒；最多 9 张参考图、3 段音频，音频合计 15 秒；正文 7,000 字符 | 480p ¥0.015/秒；720p ¥0.025/秒 |
| `h3-video-flex` | 仍为停用状态；现有 OpenAI 兼容端点仅实现 1 张图片输入、4/8 秒档及无参考音频 | 按同组价目登记，480p ¥0.015/秒；720p ¥0.025/秒 |
| `h3-video-frames` | 旧 `sparkcine-frames` 调用端点在当前发布中不可解析，模型列表不暴露该项；目录仍记录首尾帧和 480p | 目录已有 480p ¥0.015/秒 |

Image 2.5 的 8 张上限依据本账号出图记录：Sunburst 的 9 张请求 24 次均被拒，8 张有 29 次成功。Flare 按用户确认采用同组上限和价格。Prism 撤销将音频数量放宽到 5 的设置，恢复端点声明的 3。Image 2.5 单价来自现有 Sunburst 账本，H3 单价沿用现有模型价目。单价用于 ArcReel 预估与记账，实际供应商扣费另以回执为准

此次改动重用当前出图和视频请求的预检。保留独立型号 `img-2` 及其他供应商的原有设置；修复 Frames 接入需单独确认其实际提交、素材上传和轮询协议

## 实音字幕

ArcReel 内置 FunASR `fa-zh`（38M、FP32 CPU）本地强制对齐，以正式剧本为唯一字幕文本来源、实际单元音频为时间戳依据，不再依赖外部 Faster Whisper 子进程。默认使用 2 个推理线程、单任务推理并发，权重按需加载并在进程内复用，持久化存放在 `ARCREEL_SUBTITLE_MODEL_DIR`（缺省为 `$ARCREEL_DATA_DIR/models/funasr`，容器更新不重复下载）。可用 `ARCREEL_SUBTITLE_THREADS` 调整线程数，或设 `ARCREEL_SUBTITLE_ALIGNMENT=off` 关闭自动对齐。对齐结果按媒体内容指纹、发声文本指纹与模型版本缓存于 `subtitles/timing/`，重复导出、改样式或调 BGM 不再重复推理；对齐失败时自动回退原生估算字幕并标记待检查，可通过 `/api/v1/projects/{project_name}/presentations/{resource_type}/{resource_id}/realign` 局部重跑

## 历史文本模型迁移

仅在获得生产变更授权后安排停写和切换。先排空任务、确认没有在途 Agent、备份完整数据根和 SQLite 数据库，验证可恢复性。在装配目录对隔离副本运行下列命令，参数分别指向数据库文件与数据根内的 projects 子目录

```sh
uv run python -m dramaflow.migrate_text /copy/arcreel.db /copy/projects
uv run python -m dramaflow.migrate_text /copy/arcreel.db /copy/projects --apply
uv run python -m dramaflow.migrate_text /copy/arcreel.db /copy/projects
```

默认只读。复核旧供应商引用、原生 Codex 连接和 DeepSeek Flash 可用性，再执行第二条。仅替换全局及项目三个文本设置中指向 chatgpt-subscription 的值，保留其他显式选择、历史会话、调用与计费记录。遇到旧 Agent 供应商引用先核对原生连接。每个项目独立原子写入，跨项目与数据库无统一事务，失败后丢弃副本重新复制或修复后重跑，末次结果应无待迁移项

核对旧启动脚本、环境变量和凭证挂载已无调用方后再单独撤销旧凭证。原生 Codex 在 ArcReel 设置登录，旧订阅凭证不导入、不复用。回滚恢复匹配的旧镜像和整套数据快照

## 36ab53c08 升级注意事项

从 `75bdd0c91` 升级时，原生 Agent 迁入 `agents`，会话改用 `agent_id`，全局素材与任务范围同步升级。下游保留已有 `d8f1c3a4b9e2` 历史，使用 `df19ab51fd34` 合流上游 `ab51fd34a922`。在隔离副本核验数据库完整性、会话与任务数量、历史时间线 v3 读取和素材绑定后，再按授权执行生产切换。恢复旧版需使用切换前的数据库和数据目录
