# H3 接入与模式验收

生产 ArcReel 使用 `v0.38.0`。最新一轮端点核查中，`custom-4/h3-video` 的声明式请求预览可以同时组装 `480P`、首帧和参考音频。该预览确认字段映射，供应商是否接受该组合及两段对白的音色一致性仍待真实生成验证

在这个版本，原生分镜图生视频执行器发送首帧及可选尾帧，未传角色参考音频。参考生视频路线在项目选择 `reference_audio` 且模型支持时才挂载声音样本。公开的 #3701 讨论 Grok TTS，#2180 将分镜图生视频的参考音频排除在当次实现范围，#1486 记录了两个生成模式的设计边界。升级时核对分镜执行器、实际出站附件及同角色两段不同对白的听审结果。[分镜执行器](https://github.com/ArcReel/ArcReel/blob/v0.38.0/server/services/tasks/generation_tasks.py#L1280-L1302) [ArcReel #3701](https://github.com/ArcReel/ArcReel/issues/3701) [ArcReel #2180](https://github.com/ArcReel/ArcReel/issues/2180) [ArcReel #1486](https://github.com/ArcReel/ArcReel/issues/1486)

SparkCine 原生模型目录将 `h3-video-frames/frames_to_video` 的 `first_frame`、`last_frame` 与 `h3-video/multimodal_reference` 的 `reference_image`、`reference_audio`、`reference_video` 分别列出。选择硬首帧时按 Frames 实际槽位出片。多参输入中的构图参考及兼容层请求预览还需分开验证实际音色和开场约束

## 《奉天1988》第一集手写导演版

2026-12-01 在独立项目 `fengtian1988-e01-handwritten` 实拍。SparkCine 兼容端点对原尺寸内嵌首帧返回 HTTP 413，对 421 KB 的 PNG 返回 HTTP 422，指向 `content.1.image_url.url` 超长，两次均未出片。随后用同一家供应商的原生 H3 Frames 接口上传首帧取得资产 ID，提交 ArcReel 渲染出的手写视频正文，8 段均返回 854×480、合计 70 秒，实扣 107 积分。原片通过 ArcReel 原生上传登记，时间线混入 3 段独立旁白，字幕烧录关闭、BGM 轨为空，原项目剧本版本不变

旧首帧使用 Seedream 5.5，官方 API 的 `watermark: false` 可以关闭可见角标。新首帧使用 SparkCine IMG-2.5S，同一模型的兼容编辑请求显式传 `watermark=false` 后样图仍有角标。本集在独立项目中为 H3 准备重新取景的 16:9 首帧，保留 SparkCine 原图。逐段抽查首、中、尾帧，未见可见角标或字幕。[Seedream 图像生成 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=en)

## 历史样片使用的端点

《末班灯》样片通过 SparkCine / HiRun 的 `https://hi.hi.run/api/openai/v1` 兼容端点 `openai-video` 生成。该路由可将单张输入图用于首帧或单图参考，可生成原声音轨。请求实现拒绝尾帧和参考音频，模型能力覆盖不会增加传输字段。[ArcReel OpenAI 视频适配器](https://github.com/ArcReel/ArcReel/blob/v0.38.0/lib/backends/video_backends/openai.py#L225-L257)

| 路径 | 实际可声明的素材 |
| --- | --- |
| 样片使用的 HiRun 兼容通道 | 1 张参考图或首帧，生成音频 |
| ArcReel 内置的 MiniMax H3 声明式示例 | 官方 MiniMax API 协议，声明 9 张参考图与 3 段参考音频及首尾帧槽位。需用该端点的实际凭证和模型分别验收 |
| HiRun 原生 API | 实时模型清单报告参考模式最多 9 图、3 音频、3 视频，H3 Frames 独立首尾帧模式单条 4–15 秒。原生媒体需上传并取得供应商资产 ID |

ArcReel 声明式端点支持首帧、尾帧、参考图和参考音频的 Base64 / Data URI 映射。原生视频请求契约没有参考视频槽位，市场只能分发端点定义。HiRun 的逐素材上传、确认与资产 ID 绑定需要适配服务或独立生成工具。需要参考视频时，可用独立工具执行已批准的 HiRun 原生请求，再将产物通过 ArcReel 的 `upload-video` 入口纳入对应单元版本。本轮使用现有通道验收，未新增供应商凭证或修改默认模型。[声明式端点 Schema](https://github.com/ArcReel/ArcReel/blob/v0.38.0/packages/arcreel-market-core/src/arcreel_market_core/endpoint_definition/schema.json#L203-L219) [原生视频请求契约](https://github.com/ArcReel/ArcReel/blob/v0.38.0/packages/arcreel-market-core/src/arcreel_market_core/video_backend_contract.py#L316-L346) [MiniMax H3 示例](https://github.com/ArcReel/ArcReel/blob/v0.38.0/lib/custom_provider/builtin_endpoints/minimax-h3.json) [成片导入](https://github.com/ArcReel/ArcReel/blob/v0.38.0/server/routers/reference_videos.py#L776-L852)

「设置 → 端点」支持导入定义、验证和请求预览。官方市场在本轮核对的索引没有端点条目。市场更新会覆盖本地端点定义，已定制定义应先导出再升级。[供应商配置](https://docs.arc-reel.com/en/guide/providers/) [官方市场索引](https://github.com/ArcReel/arcreel-market/blob/8e6bd1210aa32e57d7c599a71c9d32e9beef1f25/arcreel-market.json) [市场更新规则](https://docs.arc-reel.com/en/guide/market/)

## 《末班灯》对照

统一使用虚构剧情、竖屏、H3 Video 768p、相同清晰参考源。基线和候选的送模提示都保留原对白，明确要求无背景音乐。候选变更有自然拆段、冷暖光和空间约束、动作与声音接点。首帧对照只覆盖同一 6 秒节拍，与候选首段比较

| 样片 | 单元 | ArcReel 视频侧参考价 | 准备环节 |
| --- | --- | --- | --- |
| 参考生视频基线 | `E1U2`，15 秒 | ¥0.375 | 预检接收一张场景参考 |
| 参考生视频候选 | `E1U3` 6 秒、`E1U4` 10 秒 | ¥0.400 | 两个单元复用同一场景参考 |
| 分镜图生视频 | `E1S02`，6 秒 | ¥0.150 | 以同源原图为首帧，原生流程额外要求六张资产图，其预估为 ¥1.38 |

## 实际生成结果

2026-12-01 四个视频单元全部成功，原始文件均为 720×1280、24 fps，包含 AAC 音轨。HiRun 任务回执实扣 93 积分，其中 15 秒基线扣 38、6 秒参考生视频扣 15、10 秒参考生视频扣 25、6 秒首帧生视频扣 15。首帧项目另生成六张资产图，ArcReel 记录 ¥1.38。ArcReel 视频侧共记录目录参考价 ¥0.925

| 样片 | ArcReel 任务运行时间 | 逐帧观察 |
| --- | ---: | --- |
| 参考生视频基线 15 秒 | 214.1 秒 | 一条连续构图贯穿雨窗、铜铃、人物反应和列车接近，镜位变化较少 |
| 参考生视频候选 6 秒与 10 秒 | 121.3 秒、171.7 秒，并行 | 两条分别突出动作及人物反应、列车进场，景别与焦点有区分。发型、服装、灯具与冷暖关系基本延续，接点处手的位置和窗框构图仍有跳变 |
| 分镜图生视频 6 秒 | 280.7 秒 | 开场保留共享首帧的双人位置、窗框和台灯，随后在同一构图里执行放铃和看向列车的动作 |

当前两个制作模式最终都通过同一兼容端点发送单张图。模式对照显示首帧在本样本上更贴近原构图，参考生视频给了模型重新取景的空间。运行时间是这次样片实测，受供应商运行波动影响

两条候选经 ArcReel 原生剪辑渲染为 16 秒，输出 1080×1920，时间线 BGM 轨为空，保留原声。原生视频检查在这两条均未发现黑屏或卡帧区间。在独立剪辑副本把 6 秒接点改为 0.25 秒叠化并实际出片，原始视频哈希保持一致，接点出现短暂人物重影，保留硬切版作为对照主版

四条视频均有非静音音轨。逐字对白、实际说话人、口型同步及视频内的背景音乐仍需声音语义验收
