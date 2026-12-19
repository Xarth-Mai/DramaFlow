# ArcReel 补丁集

基线见 [upstream.lock](../upstream.lock)。依次执行 `git apply --check` 和 `git apply`。下表按每个补丁的 `git apply --numstat` 统计，跨补丁文件可能重叠

| 补丁 | 文件数 | 新增 | 删除 | 边界 | 检查对象 |
| --- | ---: | ---: | ---: | --- | --- |
| [010-provider-and-auth.patch](010-provider-and-auth.patch) | 18 | 192 | 58 | 保留 MiniMax Voice Design、视频恢复、声明式端点与媒体传输。OAuth、Responses 及供应商选择回归原生 | 音色设计、图像压缩、端点契约 |
| [020-speech-and-subtitles.patch](020-speech-and-subtitles.patch) | 29 | 911 | 275 | 统一 Studio 短剧默认值，保留角色绑定、FunASR 实音字幕及对齐缓存 | 项目创建、语速、字幕与时间线 |
| [030-director-and-h3.patch](030-director-and-h3.patch) | 37 | 1331 | 175 | 原生单元关键帧、视频取帧、版本失效与 H3 预检。保留旧整板和时间线迁移，移除场记工具、导演侧车与强制 V3 准入 | 正式脚本、稀疏引用、历史整板、模拟任务 |
| [040-bgm-and-mixing.patch](040-bgm-and-mixing.patch) | 5 | 259 | 17 | 共享音乐、授权、闪避与限幅。项目可显式要求配乐，默认允许留白 | 音乐目录、真实 FFmpeg 混音与导出 |
| [050-management-and-hermes.patch](050-management-and-hermes.patch) | 19 | 299 | 33 | 管理令牌隔离、暂停与幂等、短剧创建和逐产物通知。原生仅在整批结束时送达完成消息 | 远程 MCP、模拟连接、批次与恢复 |
| [060-skills-and-frontend.patch](060-skills-and-frontend.patch) | 36 | 272 | 50 | 专业 Skills、Studio 新建和设置、人物音色、精选画风与共享音乐。移除订阅 UI 和创建页整板开关 | Studio 测试、前端构建与 Profile 物化 |
| [070-packaging-deps.patch](070-packaging-deps.patch) | 2 | 23 | 1 | uv workspace、CPU 对齐依赖与许可证 | 锁文件与镜像构建 |
| [080-timeline-overlays.patch](080-timeline-overlays.patch) | 17 | 499 | 19 | 保留人物初登场、历史可选剪辑备注、分割恢复、字幕与剪映导出，预览接入新多轨界面 | 人物浮层、历史时间线和剪辑导出 |
