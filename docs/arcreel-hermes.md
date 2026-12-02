# ArcReel Hermes 部署与使用

ArcReel Hermes 是漫剧组的车间主管，负责接单、排产、质量抽检、异常处理和交付。后台工厂通过 ArcReel 原生 MCP 推进生产，文件和终端操作在专属系统账号及工作区内执行。批量生产见[漫剧工厂](factory.md)

## 生产部署

| 项目 | 配置 |
| --- | --- |
| 生产机 | `ssh papersite` |
| 服务 | 宿主机 systemd `arcreel-hermes.service`，系统账号 `arcreel-hermes`，独立 Gateway |
| Hermes | 官方原生 `v0.23.5`（`a428f5344f77`），源码、工具和 Python 3.14.9 依赖独立安装在 `/srv/arcreel-hermes/native/v0.23.5/` |
| 连接 | [ArcReel 官方 MCP](https://arc.lunwen.pro/mcp)，使用专用永久 Key |
| Hermes 模型 | 腾讯 TokenHub `hy4-flash`，也用于图像审阅 |
| 企业微信 | Hermes 自带 WeCom 长连接适配器，机器人 `Drama`，私聊配对，群聊按群和发送账号放行 |

- `/srv/arcreel-hermes/data` 指向 `native/v0.23.5/data`，保存配置、Skills、会话和 Memory。`data/.env` 为服务器上的私有凭证文件
- `/srv/arcreel-hermes/workspace/` 保存制作辅助文件、导出物以及官方 Skill 所需的工作区连接配置。备份时和 `data/` 一并处理
- [systemd 单元](../deploy/arcreel-hermes/arcreel-hermes.service)、[Hermes 配置](../deploy/arcreel-hermes/config.yaml)及[主管角色](../deploy/arcreel-hermes/SOUL.md)保存于本仓库。Gateway API 仅监听生产机回环 `127.0.0.1:18642`
- [ArcReel 官方 Skills](https://github.com/ArcReel/skills/tree/b6f4efa40b6e6780992f547fb07c9f3181dfff60)的部署版本为 `b6f4efa`，包括 `setup-arcreel-skills`、`video-workflow` 和 `adapt-custom-endpoint`

运行配置使用简体中文、`Asia/Shanghai` 和注入模型上下文的消息时间戳。运行中收到新消息时默认使用 `steer`，其确认回执单独关闭

`Drama` 群的长任务先发一句接单回复，再运行工具。企业微信使用 Hermes 原生中间回复通道发布这句话

已有项目用 ArcReel 原生项目会话派工。ArcReel 执行制作和审片，Hermes 跟踪项目会话、批次与交付回执。已取得批次时可由现有 `factory wait-batch PROJECT BATCH` 在后台等待

## 聊天与制作

在企业微信私聊 `Drama` 可检查 `/status` 或开始制作对话。首次配对时将机器人返回的配对码交给管理人员，在服务器上用 Hermes 原生配对命令批准。`Drama` 群已设为默认群，群内消息只接受白名单里的发送账号。管理人员也可从 SSH 进入同一 Agent 的 CLI

```bash
ssh -t papersite 'runuser -u arcreel-hermes -- /srv/arcreel-hermes/bin/hermes chat'
ssh papersite 'systemctl status arcreel-hermes --no-pager'
```

可以说「先查项目和分集状态，给这场戏做导演故事板。重点检查人物站位、对白时间和相邻单元的动作接点」。制作时给出项目名、分集范围、目标交付物和可改动范围。视频单元按剧情节拍切分，单条最长 15 秒，全程只用对白、环境音和动作音效

计费生成按 ArcReel 返回的计划确认后提交。审阅或局部返工时提供单元编号和时间点，保留已验收画面

## 小范围验收

使用单独的虚构项目 `dramaflow-hermes-smoke-20261201`。已验证 MCP 项目列表、原文读取与局部修改、资产写入回读、文本剧本规划完成，以及首个单元的画面描述修改并回读。故事板样例在 `/srv/arcreel-hermes/workspace/dramaflow-hermes-smoke-storyboard.md`，包含两段带构图草图的 H3 提示词。两句对白逐字保留，两段都设置 `non_diegetic_music: N/A`

企业微信实机已收到私聊配对提示与 `Drama` 群的 `/sethome` 成功回执。新片生成、实际声音与跨段接缝仍需用真实视频验收
