# ArcReel 原生部署重启与 ChatGPT 订阅接入

Status: proposed
Decision: open

原生基线之后的研发归档与能力恢复按单独路线推进。[历史能力恢复路线](arcreel-capability-recovery.md)

## 目标与基线

在 DramaFlow 顶层的 `ArcReel/` 放置独立 Git 检出，顶层运维和技术 Spec 继续由 DramaFlow 管理。以 `v0.39.0`（`01fe7fac5f88ce763e18ea6ebbc31cfb1335d2c8`）为首个验收基线，`Xarth-Mai/ArcReel` 为 `origin`，官方仓库为 `upstream`。以干净检出为起点，单独记录原生部署、ChatGPT 订阅 Text Provider 及无 Agent 实测发现的必要修正。[官方发布](https://github.com/ArcReel/ArcReel/releases/tag/v0.39.0) [GitHub Fork](https://github.com/Xarth-Mai/ArcReel)

第一阶段唯一新增功能为 ChatGPT 订阅登录和文本模型调用。生产从原生工作台和任务队列发起，保留小说解析与自动分集、角色和场景资产、剧本、分镜与视觉提示词、图片、视频、音频、成片和项目状态。沿用官方工作流、提示词、模型分工和生产规范，保留内置 Agent 源码，第一阶段不配置 Agent Provider。旧业务代码、历史补丁、提示词、Hermes、工厂和外部调度均不进入 Fork。[官方生产流程](https://docs.arc-reel.com/guide/workflows/)

## 旧配置迁移与退役

只迁移旧版内置和自定义生成 API 供应商配置。范围包括凭证和激活状态、Base URL、连接协议、模型清单、调用端点和模型覆盖项，以及恢复全局供应商选择所需的模型引用。在新实例初始化空 SQLite 库后，用白名单脚本从只读旧库向停机的新库定向复制，保留自定义供应商和模型引用的 ID。内置模型按供应商和模型 ID 合并到上游预置记录。旧库中的项目、素材、成片、任务、运行状态、Agent 凭证和会话、旧部署 `.env` 不导入。脚本只输出复制行数，遇到目标已有自定义或凭证记录、源库新增独立凭证文件时终止并回滚。[迁移脚本](../../deploy/arcreel/migrate-provider-config.py) [官方供应商配置](https://docs.arc-reel.com/guide/providers/)

单独标记绑定旧补丁专有端点或旧容器内部地址的模型。保留相关供应商配置并验证官方端点能否承接，无法承接时列出受影响模型及原因，暂不启用该路由。以模型目录与能力回读、凭证连通和请求预览核对迁移结果。会产生费用的生成探针纳入整链样片验收。旧端点定义见重置前提交 `fa4f236` 的 `docs/h3-routes.md`。[官方供应商诊断](https://docs.arc-reel.com/en/guide/faq/)

切换前建立只包含 ArcReel 专属资源的退役清单。2026-12-03 已现场确认 `arcreel.service` 由 Quadlet 生成，运行 `localhost/dramaflow-arcreel:1.2.24-gridfix`，挂载 `/srv/arcreel` 下的项目、Agent 数据和配置。`arcreel-hermes.service`、`arcreel-factory.service` 均使用 `/srv/arcreel-hermes`。同机 `openlist.service` 同时加载共享的 `10-pan.conf` 和 ArcReel 专属的 `30-arcreel.conf`。核对 OpenList 的作品绑定、边缘反代和 Rathole 的 ArcReel 路由后，仅调整 ArcReel 对应条目，保留 PaperSite 服务、PaperSite 与 NianYu 各自的 Hermes，以及共享的 OpenList、Rathole 和 `sslocal`。Podman 只移除已确认属于旧 ArcReel 的容器及无其他引用的镜像或卷。旧部署清单见重置前提交 `fa4f236` 的 `docs/production.md`、`docs/arcreel-hermes.md` 和 `docs/factory.md`

ArcReel 专属 `arcreel-hermes.service` 停止运行并取消开机自启，保留 unit、服务账号、程序、配置、工作区、会话和数据，等待单独重启。停用实测 `MainPID=0` 且回环端口无监听，systemd 留有进程退出码 `1` 的 `failed` 记录。旧工厂和 Hermes 共用部署根，退役工厂时只处理其专属 unit、安装目录和队列文件。新 ArcReel 不启用 Hermes 集成，后续恢复 Hermes 时再核对其 ArcReel 地址和凭证

先在隔离数据根和回环端口启动新实例。切换前停止旧入口继续派工，等活动中的原生任务和工厂任务到达明确终态，完成供应商配置的最终核对，再切换现有反代的 ArcReel 路由。保留旧实例完整回退条件直至切换验收通过，随后按清单删除旧 ArcReel 和工厂的专属部署、源码及数据，撤销已退役集成的专用凭证。验收失败时切回旧服务，保留新旧各自的数据根

## 原生部署与 Agent 依赖

用专用系统账号运行一个 systemd 服务。独立管理 Fork 检出、受限配置和 `ARCREEL_DATA_DIR`，SQLite 使用新数据根下的默认位置。按锁文件执行 `uv sync --locked --no-dev`，在 `frontend/` 用项目声明的 Node.js 和 pnpm 执行 `pnpm install --frozen-lockfile` 与 `pnpm build`。后端由 `uv run --no-sync uvicorn server.app:app` 在回环地址运行，并按上游方式挂载 `frontend/dist`，经现有反代提供 HTTPS 和 SSE。仅改后端时更新源码并重启服务；前端构建输入变化才重新构建；对应依赖清单、锁文件或运行时变化才同步依赖。保留上游认证、原生队列和数据布局。[官方开发指南](https://docs.arc-reel.com/dev/contributing/) [部署与运维](https://docs.arc-reel.com/ops/deployment/) [FastAPI 入口](https://github.com/ArcReel/ArcReel/blob/v0.39.0/server/app.py)

正式发布从明确的 fork 提交以 `git archive` 在空目录解包。切换服务之前，用 `python deploy/arcreel/verify-release-source.py <候选源码目录> --commit <完整提交>` 核对全部跟踪路径，再用同一提交构建前端并更新健康检查的提交标记。热修需要进入候选提交。正式数据、供应商配置和原有回滚目录保持独立，切换后复查 `/health`、素材访问和现有任务恢复。[源码核验脚本](../../deploy/arcreel/verify-release-source.py)

上游源码在启动时无条件检查 Agent 沙箱并初始化 Assistant Service，然后启动独立的 GenerationWorker。Linux 基线先按上游要求安装 `bwrap` 与 `socat`，以服务账号验证沙箱可以启动。分集、剧本和提示词各有工作台 HTTP 入口并提交原生任务，源码阅读只能确认入口存在。空 Agent 配置下逐阶段运行，定位实际阻断时才修正所需的启动或调用条件，维持 Agent 启用时的沙箱和行为。[启动与队列](https://github.com/ArcReel/ArcReel/blob/v0.39.0/server/app.py#L374) [分集](https://github.com/ArcReel/ArcReel/blob/v0.39.0/server/routers/episode_planning.py#L116) [剧本](https://github.com/ArcReel/ArcReel/blob/v0.39.0/server/routers/script_plan.py#L72) [视觉提示词](https://github.com/ArcReel/ArcReel/blob/v0.39.0/server/routers/prompt_authoring.py#L84)

## ChatGPT 订阅 Text Provider

采用 OpenAI 的开源应用 Sign in with ChatGPT 动态注册和 OAuth PKCE。以专属 Text Provider 接入 ArcReel 原生设置、模型选择和任务记录，复用现有 OpenAI Responses 后端、流式处理、结构校验和重试边界。使用订阅账号的 OAuth token 查询 `GET /v1/models`，只展示该账号可列出的模型，按模型 `slug` 调用 `POST /v1/responses`。原有 API Key 通道继续独立工作，订阅错误、额度耗尽和授权撤销均显式报错，禁止自动切换到按量计费。[官方接入概览](https://developers.openai.com/siwc/token-sharing-open-source) [模型与推理](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference) [ArcReel Responses 后端](https://github.com/ArcReel/ArcReel/blob/v0.39.0/lib/backends/text_backends/openai_responses.py)

订阅仅用于符合资格并明确授权的账号及其独占控制的运行环境。队列里的后台订阅推理需要账号本人明确授权，其他用户的活动不得消耗该账号额度。现有公网入口如用于多人生产，部署前须确认订阅连接仅本人可控制和触发。使用官方 VM 流程，在浏览器所在机器完成 `127.0.0.1` 回调，经 SSH 安全导入所选账号的凭证到主机，保留 VM 的独立 host ID。回调验证 `state`、PKCE 对应关系、ID token 和实际授权范围。凭证按账号及注册隔离保存，轮换 refresh token 时串行刷新并原子落盘。退出立即停止本地使用并尝试撤销，远端撤销未确认时明确提示。[使用条款](https://openai.com/policies/sign-in-with-chatgpt-terms/) [注册与登录](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) [自托管 VM](https://developers.openai.com/siwc/token-sharing-open-source/self-hosted-vms) [账号与会话](https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions)

订阅接口仍在预览。现有后端已使用 SSE 和 `store: false`，但会按请求发送订阅预览禁止的 `max_output_tokens`。订阅分支需按官方字段约束构造请求，核对去掉该字段对分集及长文本预算的实际影响。用分集、剧本和视觉阶段真实 Schema 验证 `text.format` 及现有结构校验路径，测试流完成、截断、错误和重试，保留拒收或无效结构的原生失败处理。只有样片通过后才宣布结构化输出兼容。[订阅预览限制](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations) [上游请求构造](https://github.com/ArcReel/ArcReel/blob/v0.39.0/lib/backends/text_backends/openai_responses.py#L84)

## GPT 订阅网络边界

GPT 代理范围按本阶段新增的 ChatGPT 订阅通道划定。发现文档和 JWKS、服务端实际发出的授权请求、Token 交换和刷新、模型目录、Responses SSE、撤销及任何新增 GPT 远程请求，都使用订阅专用的显式 SOCKS5 客户端。使用安全配置提供代理地址和可选用户名密码，优先 `socks5h://`，通过代理解析目标域名，并实际验证 SOCKS 握手提交的是目标主机名。复用上游已锁定的 `httpx` 和 `socksio`，关闭环境代理继承和直连回退，重试走同一出站路径。代理缺失、不可达或鉴权失败都应明确报错。浏览器打开的登录页面由浏览器联网，回环回调在本地接收；本地登录工具主动发出的 Token 交换和验证请求也使用指定代理。其他供应商与 ArcReel 本地请求保持原出站路径。日志、错误、命令及仓库不记录凭证或带密码的代理 URL。[上游依赖](https://github.com/ArcReel/ArcReel/blob/v0.39.0/pyproject.toml)

## 第一阶段验收

- 干净的 Fork 按锁文件完成安装和构建。systemd 启停、重启和开机启用正常，回环与既有 HTTPS 入口健康，重启后同一 SQLite 数据根、项目状态和产物可回读
- Agent Provider 留空，从原生工作台用一部短篇完成分集、角色与场景、剧本、分镜提示词、图片、视频、适用的音频处理和可播放成片，保存各阶段任务回执。用原生批次验证任务状态和重复提交行为
- ChatGPT 订阅登录、账号可见模型、SSE 完成、实际 Schema、进程重启后读取凭证、自动轮换、并行刷新、退出和撤销均有证据。使用订阅 GPT 承担上条样片的文本任务，核对任务实际模型和订阅归属。授权或额度故障时没有 API Key 兜底调用
- 用代理侧连接记录与实例侧出站观测核对上述 GPT 远端请求、远程 DNS 和 SOCKS5 身份验证。覆盖代理缺失、断开和认证失败，以及 SSE 断流、请求重试和 Token 刷新，核对无 GPT 目标直连、无本地目标 DNS 查询。至少验证一个既有 API 供应商在 GPT 代理断开后仍能按原路径工作
- 逐项对照迁移前后的供应商、模型和端点绑定，记录只能依赖旧补丁的路由及处置结果。切换后核对共享服务及其可用性，按清单退役旧 ArcReel 和工厂，确认专属 Hermes 仍处于停用状态且部署与数据完整
- 记录上游提交、Fork 完整差异、部署和数据布局、每项差异的原因、验证命令和结果。涉及正式生产切换的结论以现场验收记录为准

## 当前证据

已建立 `Xarth-Mai/ArcReel` Fork，并在 `ArcReel/` 完成 `v0.39.0` 浅检出。`git write-tree` 与官方提交的树一致，共 4,209 个跟踪文件。2026-12-03 已单独停用 ArcReel Hermes，并只读确认旧库有 1 条内置凭证、4 家自定义供应商、26 条自定义模型、3 条内置模型覆盖与 5 条用户目录记录，未发现独立文件凭证。迁移脚本通过合成数据库的配置白名单、保留引用和冲突回滚检查，未写入旧生产库。真实订阅流量与无 Agent 样片待验收

曾在 `papersite` 的 `127.0.0.1:1242` 验证隔离实例。源码和依赖在 `/srv/arcreel-native/source`，配置在 `/etc/arcreel-native/runtime.env`，SQLite 与运行数据在 `/var/lib/arcreel-native`，由 `arcreel-native.service` 管理。先验证空库启动，再暂停隔离服务定向迁移旧供应商配置，迁移后 `/health` 返回官方提交，前端及认证、供应商和项目接口返回 `200`，SQLite `quick_check` 为 `ok`。新库的 Agent 凭证和项目均为零，使用旧补丁的 `h3-video-frames` 未进入原生可选模型，也未被迁入的默认配置引用。[systemd 验收单元](../../deploy/arcreel/arcreel-native.service)

订阅功能已部署到隔离实例。29 项后端定向测试及 26 项前端测试通过，本地 SOCKS5 测试确认携带代理认证、提交目标域名、代理拒绝时无直连。隔离实例的订阅、供应商及系统配置接口均返回 `200`

`papersite` 的 `sslocal.service` 原先通过 systemd `LoadCredential` 读取 `/srv/sslocal/config.json`，运行 Shadowsocks-rust 的 HTTP 代理。按要求保留原服务名、回环端口和 Shadowsocks 上游，通过 `/etc/systemd/system/sslocal.service.d/30-mixed.conf` 切换到 sing-box `1.14.7`，用受保护的 `/srv/sslocal/mixed.json` 同时提供 HTTP CONNECT 和 SOCKS5。先在临时回环端口测试，再切换 `7890`。正式端口用两种协议访问 OpenAI 授权发现文档和 GitHub API，四次均返回 `200`。原 unit 和配置仍可用于回退。ArcReel 已配置 `socks5h://127.0.0.1:7890`，订阅尚未登录。[sing-box 混合入口](https://sing-box.sagernet.org/configuration/inbound/mixed/)

公网已切到原生服务。通过 `/etc/systemd/system/arcreel-native.service.d/30-public-port.conf` 使新版监听原回环端口 `1241`，保持现有公网代理路由。旧 ArcReel 的任务均已终态，工厂队列为空，旧容器停止，工厂取消开机启动，原生服务已启用开机启动。沿用原管理员账号和密码，新实例使用独立会话签名密钥。公网 `/health` 返回 `01fe7fac5f88ce763e18ea6ebbc31cfb1335d2c8`，原登录、4 家自定义供应商和空 Agent 凭证均通过回读，默认文本供应商 `custom-3/hy4-flash` 真实试跑成功。真实订阅授权和 GPT 整链样片仍待验收

经确认已解除 OpenList 的旧 ArcReel 作品挂载并移除专属 drop-in，OpenList 进程保持运行。已删除 `/srv/arcreel`、三个停用的镜像标签，以及旧工厂专属的 `factory`、`home/.factory-state` 和 `arcreel-factory.service`。清理前后核对 Hermes 程序、工作区、数据和单元均保留，公网健康检查及共享服务通过回读。`/srv/arcreel-native/rollback-public.K5hAc7` 仅保留旧部署配置记录，现场已无旧数据可用于回切

生产订阅账号已完成 OpenAI 授权，凭证已导入 `papersite` 的 `arcreel-native` 服务账号。生产配置回读确认 SOCKS5 已配置、账号已连接，并返回 8 个可用模型。`gpt-6.2-sol` 首次试跑遇到订阅共享用量上限。2026-12-04 用户开启应用使用额外额度后，生产原生文本试跑通过 `chatgpt-subscription/gpt-6.2-sol` 调用 `openai-responses` 成功，用时 4.353 秒。扣费来源与整链样片待验收

2026-12-04 修复线上 `custom-4/h3-video-prism` 回源配置。旧请求将参考图内嵌为 Data URI，供应商以 `422` 和 `image_url.url too_big` 拒绝。通过原生存储设置将公网基址设为 `https://arc.lunwen.pro`，固定验证路径自测通过。仅将该模型改为临时签名图片 URL 输入，补齐空缺的 `480p` 默认分辨率。单镜 `gpt-91384ee2/E1U16` 原生预检通过，重新提交后取得供应商任务 ID，三次参考图回源返回 `200`。任务 `6abd74d86ef749b6a3efce0d5b6b93e0` 成功，已写回 `reference_videos/E1U16.mp4`。`ffprobe` 确认 `854×480`、4 秒且有音轨，ArcReel 记录成本为 `0.06 CNY`
