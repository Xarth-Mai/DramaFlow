# ArcReel 原生提示词和制作输入

适用于生产运行的 ArcReel `v0.38.0`（`260e0e9`）。ArcReel 的系统设置「提示词模板」用于查看现有阶段模板、命名片段、变量与输出结构。生产 OpenAPI 在 `/api/v1/prompt-templates`、`/partials/{name}` 和 `/{template_id}` 只列出 GET；前端对应页面也是浏览与查看。服务启动加载发行版内的模板，当前版本无持久模板覆盖、模板目录配置或每项目模板 ID 选择。详情中的 `protected` 是显示用元数据。[前端模板页](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/frontend/src/components/pages/settings/PromptTemplatesSection.tsx) [API 路由](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/server/routers/prompt_templates.py) [模板设计记录](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/docs/adr/0077-whole-prompt-templates-with-named-variant-partials.md)

## 按阶段应用

| 阶段 | 原生生效入口 | 核对 |
| --- | --- | --- |
| 原文概述与分集 | 源文总览从原文提取项目概述；`plan_episodes.instructions` 随每次规划传入，原生工作流决定切分位置 | 核对已产生的分集、原文区间及局势变化 |
| 剧本和资产编排 | `generate_script_plan.instructions`，经确认落入正式剧本和 `new_assets`；分镜图模式的剧本模板还接收项目画风 | 用 `dry_run=true` 查看实发规划文本，再核对原文锚、说话人及资产 |
| 项目美术与资产图 | 项目 `style`、`style_description`，项目内人物、场景、道具的 `description` 与人物衍生描述 | 原生资产 `prompt-preview` 查看渲染文本与实际资产引用 |
| 视觉提示词编写 | `generate_episode_script.instructions`，两个制作模式均读取项目画风 | 正式脚本确认后用 `dry_run=true` 核对文本请求，生成后检查持久化的条目 |
| 分镜图与宫格 | 已保存的单幅构图提示和有效参考图，图像模板读取项目画风 | `get_prompt_preview` 查看单元图像侧，区分分镜图与导演故事板 |
| H3 视频 | 参考生视频读取单元正文、项目画风及实际媒体；分镜图生视频的供应商包装读取视频正文与选定首尾帧，项目前置画风需通过已生成首帧和已写入的视觉描述体现 | `get_prompt_preview` 查看视频侧最终提示词，生成预检检查档位与引用，真实音画、身份和接缝以成片验收 |

剧本规划与视觉提示词编写的附加指令也可在 WebUI 按集保存。两条原生 REST 路由为 `PUT /api/v1/projects/{project}/episodes/{episode}/script-plan/instructions` 和 `PUT /api/v1/projects/{project}/episodes/{episode}/prompt-authoring/instructions`，请求体是 `{"instructions":"原文"}`。内容写在 `project.json` 的集条目，供 WebUI 再编辑时预填。REST 和 MCP 正式生成时仍从当次请求取附加指令，工厂接单继续固定引用 [生产标准](../standard.json)。[原生剧本规划](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/server/routers/script_plan.py) [原生视觉提示词](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/server/routers/prompt_authoring.py)

## 项目美术设置

项目设置的「画风」支持选用内置画风，或上传一张设计参考图供 ArcReel 提取画风。原生项目 REST 也支持直接接收文字画风。对于空白的新项目，可将 [项目画风 v1](project-style-v1.json) 作为 `PATCH /api/v1/projects/{name}` 的 JSON 请求体。创建时也可把 `style` 放进 `POST /api/v1/projects` 的项目参数。MCP 的 `create_project` 和 `patch_project` 当前没有该字段。[项目设置](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/frontend/src/components/pages/project-settings/StyleTab.tsx) [项目 REST 契约](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/server/routers/projects.py)

应在新项目开始制作前设置画风。已有关联的 `style_template_id` 或参考图会继续参与项目页面显示与提示词渲染。若已确认换用文字画风，先通过单独请求清除旧内置画风 ID 或参考图，再写入新 `style`；在同一请求将 `style_template_id` 设为 `null` 会清空文字值。现有项目换画风可能使受影响的生成产物提示需要更新，接单标准只对新项目自动应用

对已有资产，可用 `POST /api/v1/projects/{project}/characters/{name}/prompt-preview`，请求传 `{"description":"资产的实际造型说明"}`，检查响应的 `text`。场景和道具使用同样的预览路径结构。此接口渲染实际执行器使用的模板，无需提交图片生成任务。样片有正式脚本后继续用 `get_prompt_preview` 检查视频正文是否包含正确的对白、实际引用及无配乐指令。[资产预览路由](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/server/routers/_asset_prompt_preview.py)

## 保留和升级

项目画风、资产描述、正式脚本及各集保存的附加指令保存在项目数据中，随项目备份和搬迁。版本化工厂标准保存在仓库，工单固定记录接单版本。升级 ArcReel 时使用新版发行自带模板，对照本页接口和阶段槽位，再用新样片检查脚本 dry-run、资产及视频提示词预览

以内嵌 ArcReel Agent 发起制作时，可用 [Profile 打包器](../prepare_profile.py) 对目标发行版的原始 Profile 叠加导演规范。配置 `ARCREEL_PROFILE_DIR` 后新项目物化该 Profile；启动也会同步现有项目。原生 manifest 推送内置副本升级并保留创作者已修改或主动删除的内容。已从 Profile 源中移除的文件会清理其未修改的项目副本。升级前按目标版重新打包，核对变体、权限设置和既有受影响项目，避免沿用旧版的完整 Profile。[Profile 目录](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/lib/agent/agent_profile.py) [物化及升级规则](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/lib/agent/profile_manifest.py)
