# ArcReel 漫剧工厂

在企业微信私聊或 `Drama` 群发小说 TXT，说明数量、优先级和目标。Hermes 登记工单并返回编号，后台 worker 通过 ArcReel MCP 推进分集、剧本、资产、视频和剪辑，聊天会话可以继续使用

## 生产标准

- [生产标准](../production/README.md)说明各阶段送入模型的指令、素材能力与成片检查。[standard.json](../production/standard.json)在接单时锁定版本、原生项目画风和阶段指令。批量接单自动采用当前标准，新版仅用于新工单
- 工厂使用竖屏 `9:16`，当前生产默认参考生视频，仓库候选 `dramaflow-1.2.8` 以分镜图生视频核对从分集到场面调度的顺序。每条根据剧情安排，实际申请时长最多 15 秒。保留对白、环境音和动作音效，剪辑时间线保持背景音乐轨为空
- [导演故事板](../production/README.md#导演故事板)包含人物与场景参考、俯视镜位图、三个至六个关键画面、独立镜头说明和制作信息。视频提交使用原始素材文件
- 工厂在原生项目创建请求中设置画风和生成方式，在分集、剧本规划、视觉编写的 MCP 请求中分别传入 `instructions`。内嵌 ArcReel Agent 通过 `ARCREEL_PROFILE_DIR` 加载外置 Profile，由原生 manifest 同步项目。2026-12-02 回读工厂和 Profile 的标准均为 `dramaflow-1.1.3`，两份文件的 SHA-256 一致。[线上标准快照](../production/releases/dramaflow-1.1.3.json) [Quadlet 挂载配置](../deploy/arcreel/40-dramaflow-profile.conf)
- [原生定制审计](../production/native-templates/README.md)记录 WebUI 和 API 模板能力、已验证的阶段插槽与升级行为。[H3 能力与路线验收](h3-routes.md)记录现有通道、原生替代和真实样片

## 调度与交付

值班人员可在 `papersite` 以 `arcreel-hermes` 身份操作。聊天、工单和 ArcReel 项目各有持久化目录

```bash
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory import --priority 10 novel-a.txt novel-b.txt
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory status
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory status JOB
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory cost JOB
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory pause JOB
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory resume JOB
sudo -u arcreel-hermes /srv/arcreel-hermes/factory/bin/factory cancel JOB
```

- 重复提交同一原文和生产配置时会返回原工单。暂停保留产物，已发出的供应商请求继续结算。取消尝试撤回尚未开始的原生批次，并停止后续派工
- `action_required` 中有报价或审阅摘要时，使用 `factory approve JOB DIGEST` 认可指定草稿。计费操作还须提供 `--max-cost AMOUNT --currency CODE`。图像预检展示原生资产范围和费用。遇到未定价项时附上可核对的供应商报价 `--quote-note`
- 预算绑定本次操作与报价。ArcReel 价格目录读数和用量记录用于排产与核对，实际结算以提供方账单为准。返回缺价的记录保留缺价状态
- 原生视频抽检记录版本、时长以及黑屏和静止信号。ArcReel 项目 Agent 结合接点画面、音轨和源剧本做语义审阅，Hermes 汇报审阅回执。可按单元使用 `factory rework JOB UNIT` 准备局部返工报价，保留其它单元和历史版本
- 完成的工单记录 ArcReel 时间线、成片版本和下载入口。交付前先实际查看画面并听审，再将链接与成本摘要交给团队

已有项目使用 ArcReel 原生项目会话接单。主管转发分集、范围、交付物和预算，按原生会话或任务批次跟踪；制作、审片与返工由 ArcReel 原生项目 Agent 执行

## 运维

- 工厂服务为 `arcreel-factory.service`，开机启动。安装文件在 `/srv/arcreel-hermes/factory/`，持久化队列位于 `/srv/arcreel-hermes/home/.factory-state/factory.db`，使用 SQLite 在线备份。ArcReel 持有项目及媒体，备份时同时保留二者
- 初始并发为两个项目。`factory concurrency N` 动态调整并发，`factory priority JOB N` 调整未派工记录的顺序。工厂通过 ArcReel 原生批次回执追踪任务。提交后回执不明确时，先从 ArcReel 核对原任务，避免重复提交
- `sudo systemctl status arcreel-factory --no-pager` 查看状态，`sudo journalctl -u arcreel-factory -n 80 --no-pager` 查看错误。独立重启 worker 不需要重启 ArcReel 或 Hermes Gateway

Git 保存工厂调度与安装源码、导演规范、Profile 打包器和生产标准。实际项目、媒体、时间线及供应商设置在 ArcReel 数据根，已安装的 Profile 和各集的实际运行快照随服务器备份。凭证、工单 SQLite 和生成回执以各自的运行目录为准。[目录和备份范围](production.md)

《奉天1988》第一集的 H3 Frames 素材上传是单次出片回退。它使用当次 ArcReel 视频提示词预览和已生成首帧，按供应商资产 ID 提交并把完成片段逐镜导回原生时间线。后台 worker 仍走 ArcReel 的原生视频生成工具，单次执行脚本与实际供应商回执分别来自临时工作区和服务器项目控制目录。[第一集制作记录](../production/README.md)

## 维护生产规范

团队可在 `Drama` 中给出成片、时间点和问题。Hermes 使用 `drama-factory-standards` 查询当前标准，在工作区保留带新版本的候选并核对原生模型输入

```bash
python3 /srv/arcreel-hermes/factory/production/standards.py show
python3 /srv/arcreel-hermes/factory/production/standards.py compare candidate.json
python3 /srv/arcreel-hermes/factory/production/standards.py verify candidate.json --project dramaflow-factory-test-example --episode 1 --stage generate_script_plan
```

`verify` 只接受独立验收项目，返回完整指令命中及原生 dry run 回执摘要。结合实际生成对比再发布。按 ArcReel 目标发行版重新打包外置 Profile，保留原版配置和项目自定义内容

## 运行验收

两个小说工单同时运行原生剧本与视觉提示词任务，随后进入各自已定价的资产阶段。用同一原文重复导入返回原编号，独立 worker 重启后保留工单与原生回执。两批并行时 Hermes 原生聊天 API 通过终端读取同一份数据库并返回当前状态。新建《雾灯》工单自动采用标准 `dramaflow-1.1.0`，项目 REST 回读确认画风已经持久化。付费成片使用单独的已批准样片，小说工单验收到资产阶段

全局 Profile 启用后通过 ArcReel 原生建项目入口验证了规则、Skills 与审片子智能体自动继承。九个测试项目进入 ArcReel 回收站，三个测试工单及其回执已归档。样片交付文件单独保留
