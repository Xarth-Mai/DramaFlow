# Hermes 企微群聊服务

DramaFlow 在服务器上使用独立的 `arcreel-hermes` 系统用户运行 Hermes v1.0.0。已配置的 Drama 群向全体群成员开放，私聊仅向已登记的管理员账号开放。企微会话使用 Tencent TokenHub 文本模型，自动压缩阈值最高为 128,000 token

## 安装到已有 Hermes 主机

1. 在 `/srv/arcreel-hermes/native/v1.0.0/source` 签出官方 `v1.0.0`，进入源码目录后运行 `UV_PROJECT_ENVIRONMENT=../venv uv sync --locked --no-dev --extra mcp --python 3.14`。用 `hermes_cli.source_stamp.write_source_stamp` 写入可供服务用户读取的安装标记，然后以服务用户运行启动器的 `--version`
2. 在 `/srv/arcreel-hermes` 下为系统用户准备权限为 `0700` 的 `home`、`workspace`、`data` 和 `data/install-state`。把 `config.yaml` 中的 `__WECOM_HOME_CHANNEL__` 替换为群 ID 后装到 `data/config.yaml`，由 `arcreel-hermes` 读取
3. 从主机的凭证管理渠道填写 `data/.env`，文件权限为 `0600`，归 `arcreel-hermes` 所有。填写 `WECOM_BOT_ID`、`WECOM_SECRET`、`WECOM_HOME_CHANNEL`、`WECOM_HOME_CHANNEL_NAME` 和 `TOKENHUB_API_KEY`，并设置 `WECOM_DM_POLICY=allowlist`、`WECOM_GROUP_POLICY=allowlist`、`WECOM_ALLOW_ALL_USERS=false`。将允许私聊的管理员企微发送者 ID 填入 `WECOM_ALLOWED_USERS`。同一群 ID 同时写入 `group_allow_from` 和 `group_allowed_chats`，分别供企微插件和 Hermes 会话入口使用
4. 用新版 Hermes CLI 在专用数据目录安装发布目录 `plugin-catalog/wecom.yaml` 固定的企微插件，运行 `plugins install wecom --ref <sha> --yes-deps --enable`。安装时使用新版虚拟环境的 CLI，并从该命令的环境中去掉启动器专用的 `HERMES_INSTALL_STATE_DIR`
5. 把 `hermes` 以 `0755` 装到 `/srv/arcreel-hermes/bin/hermes`，把 unit 装到 `/etc/systemd/system/arcreel-hermes.service`。运行 `systemd-analyze verify /etc/systemd/system/arcreel-hermes.service`、`systemctl daemon-reload` 和 `systemctl enable --now arcreel-hermes`。检查服务为 `active`，并在 `data/logs/gateway.log` 确认企微连接成功。更新已运行实例时用 `systemctl restart arcreel-hermes` 加载新配置

已按 [ArcReel 管理接入说明](../../ArcReel/Hermes/README.md) 配置专用管理令牌和 Skills 的实例，使用 `platform_toolsets.wecom: [skills, mcp-arcreel]`。模板的 `no_mcp` 用于尚未配置管理令牌的实例，保留它会让群聊会话隐藏 ArcReel MCP 工具

企微沿用 PaperSite 的回复显示方式。保留原生思考动画，空思考流以 ✅ 收尾，正文按完整消息发送。系统提示使用简体中文，发给模型的消息上下文按上海时区注入时间戳

## 发送更新

使用 `runuser -u arcreel-hermes -- /srv/arcreel-hermes/bin/hermes send --to wecom --file - --json`，从 stdin 提供报告正文。企微机器人使用单一 WebSocket 连接。发送前短暂停止网关，发送后恢复网关并确认重新连上企微。发送成功以 JSON 的 `success` 和企微消息 ID 为准
