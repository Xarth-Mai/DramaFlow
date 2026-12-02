# ArcReel 生产环境

2026-12-01 在 `papersite` 做了只读核对。主机运行 Debian 13、Podman 5.4.2 和 systemd 257

| 组件 | 运行方式和位置 |
| --- | --- |
| ArcReel | `arcreel.service`，由 `/etc/containers/systemd/arcreel.container` 生成，容器 `arcreel`，部署目录 `/srv/arcreel` |
| OpenList | `openlist.service`，工作目录 `/srv/pan/openlist`，ArcReel 作品绑定由 `/etc/systemd/system/openlist.service.d/30-arcreel.conf` 声明 |
| PaperSite | `papersite-web.service`、`papersite-background.service`、`papersite-paperagent.service`，工作目录 `/srv/papersite` |
| PaperSite Hermes | `papersite` 账号下的原生 Gateway，数据根 `/srv/papersite/data/hermes`，程序目录 `/srv/papersite/data/hermes/hermes-agent` |
| NianYu Hermes | `nianyu` 账号的 rootless Podman 容器 `NianYu_Gateway`，程序在容器 `/opt/hermes`，宿主 `/srv/nianyu/hermes` 挂载为数据目录 `/opt/data` |
| ArcReel Hermes | `arcreel-hermes` 账号下的原生 `arcreel-hermes.service`，部署根 `/srv/arcreel-hermes`，持久化目录和入口见[部署与使用](arcreel-hermes.md) |
| ArcReel 漫剧工厂 | `arcreel-factory.service`，安装目录 `/srv/arcreel-hermes/factory`，SQLite 队列在 `/srv/arcreel-hermes/home/.factory-state/factory.db`，通过回环访问 ArcReel |
| Shadowsocks-rust | 独立 `sslocal.service`，程序和私有配置在 `/srv/sslocal`，开机自启，HTTP 代理仅监听 `127.0.0.1:7890` |
| Rathole | 生产侧 `rathole-client.service`，在边缘 Caddy 和 ArcReel 回环端口之间转发 |

ArcReel 运行官方 `v0.38.0`，镜像标记的提交为 `260e0e92e2c570b5e746e3a5869a81baa1732a8e`。核对时容器为 `healthy`，主机回环 `127.0.0.1:1241` 和 [公网健康端点](https://arc.lunwen.pro/health) 均返回 `ok` 与同一提交。OpenList 和上述 PaperSite 服务均为 `active`

ArcReel 的系统级 Quadlet 补充配置 `/etc/containers/systemd/arcreel.container.d/40-dramaflow-profile.conf` 将 `/srv/arcreel/profiles/dramaflow-1.1.0` 只读挂载为容器的 `/app/dramaflow-profile`，由 `ARCREEL_PROFILE_DIR` 指定。切换前的项目 Agent 配置快照与原单元生成校验记录保存在 `/srv/arcreel/profiles/pre-enable-1.1.0.aWklB0/`

目前奉天两个项目回读的视频模型均为 `custom-4/h3-video`，分镜与参考生视频音色档位分别为 `soft` 和 `native`。旧版参考生视频成片通过 `custom-2/h3-video` 的 `openai-video` 兼容端点生成，配置档位为 `480p`，实际输出为 1280×720。当前端点预览及真实生成记录见 [H3 接入与模式验收](h3-routes.md)

腾讯 TokenHub 的 `custom-3/minimax-speech-2.8-turbo` 使用 ArcReel 原生模型请求路径覆盖 `generate=/v1/wand/minimax-tts/sync_tts`，由模型详情的「请求路径」维护。[腾讯语音合成接口](https://cloud.tencent.com/document/product/1823/135796)

| 路径 | 内容 |
| --- | --- |
| `/srv/arcreel/projects/` | ArcReel 数据根，含 `arcreel.db`、全局资产和运行数据，挂载到容器 `/app/projects` |
| `/srv/arcreel/projects/projects/` | 实际作品目录，含项目原文、剧本、素材、成片及历史 |
| `/srv/arcreel/claude_data/` | ArcReel 内置 Agent 持久化目录，挂载到容器 `/root/.claude` |
| `/srv/arcreel/.env` | ArcReel 认证和运行配置，挂载到容器 `/app/.env` |
| `/srv/openlist-arcreel` | OpenList 服务内使用的作品目录；绑定由 OpenList 的 systemd 配置管理 |

备份或搬迁 ArcReel 时，将数据根、内置 Agent 目录和 `.env` 成套处理，SQLite 与项目文件取同一时点的快照

三个 Hermes 使用独立的运行文件、服务身份和持久化目录。此处的隔离范围是服务账号与文件。三者共用宿主机内核、计算资源、存储设备和网络

需要代理的命令按次设置 `https_proxy=http://127.0.0.1:7890`。已通过该代理访问 GitHub 和 PyPI

```bash
ssh papersite 'systemctl is-active arcreel openlist papersite-web rathole-client'
ssh papersite 'podman inspect --format "{{.State.Health.Status}}" arcreel'
curl -fsS https://arc.lunwen.pro/health
```
