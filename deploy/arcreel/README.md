# ArcReel 生产发布

papersite 的 ArcReel 使用 Podman 镜像，运行数据保存在宿主机的 /var/lib/arcreel-native。进程沿用 arcreel-native 的 UID/GID。容器绑定回环端口 1241 并使用宿主网络，以保留已有 SOCKS5 代理和反代入口。现有 runtime.env 由服务器维护

发布使用经 verify-release-source.py 校验的 Git 归档和同源前端产物。装载镜像后先在独立数据副本和回环端口验证迁移、已有项目和 Agent。生产启动前保留一致性的数据库和项目快照，确认队列空闲，再切换至 arcreel-podman.service。/etc/arcreel-native/podman-release.env 指定 ARCREEL_IMAGE 和完整 ARCREEL_BUILD_COMMIT

原 arcreel-native.service 和其源码目录保留供回滚。回滚先停止容器，根据实际迁移版本核对数据兼容性；若必须恢复发布前数据快照，先保全切换后新增内容。只有一个实例可以写生产数据。发布后核验健康提交号、原生工作流、MCP 和 Agent 运行时
