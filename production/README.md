# 漫剧生产标准

工厂新接的小说自动采用已发布 [standard.json](standard.json) 的 ArcReel 项目参数和阶段附加指令，排单记录保留版本。仓库候选 `dramaflow-1.2.8` 使用分镜图生视频；先在独立项目验证分集、剧本、视觉和实际剪辑，再判断发布范围

| 阶段 | 进入模型的内容 | 核对方法 |
| --- | --- | --- |
| 小说分集 | 每轮原生 `plan_episodes.instructions` | 对照分集标题、切分范围、承接与原文 |
| 剧本和资产 | `generate_script_plan.instructions` 进入脚本规划模板；确认后 `new_assets` 进入项目 | `dry_run=true` 检查完整提示词；按原文核对连续 `source_text`、说话人、每单元时长和资产登记 |
| 视觉提示词 | `generate_episode_script.instructions` 进入待编写条目的视觉模板 | 正式脚本确认后用 `dry_run=true` 检查文字模型请求；完成后对照保存的正文或视觉字段 |
| 素材、分镜与视频 | 资产描述、`image_prompt`、`video_prompt` 或原生参考生视频单元正文，以及实际提交的参考文件 | 用 `get_prompt_preview` 检查执行器渲染后的提示词；`generate_videos preview=true` 检查预检档位和价格；成片用实际图像和音轨验收 |

送模的画面、动作、摄影和环境声说明优先用英文，观众听到的对白与后期旁白使用中文。正式中文台词在原生发声字段中原样保留

ArcReel 参考生视频的 `@[资产名]` 与说话人标记由原版渲染器组装为随请求发送的资产位置和音色。直接调用 H3 时按官方 Skill 的三字段或六字段编写。优先使用单元真正依赖的素材。[ArcReel v0.38.0 提示词渲染器](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/lib/script/reference_video/prompt_render.py) [MiniMax H3 官方 Skill](../skills/h3-prompt-writing/SKILL.md)

先读取实际模式对应的官方 Skill 指南，用相邻镜头共同的可见状态设计接点。分镜图路径支持原生文本 `video_prompt`，可保留官方 I2VA 三字段正文，ArcReel 仍追加原生在场对白与媒体排除项。送模前核对当前首帧确实与开场吻合。画外音保留在后期 TTS，字幕及制作信息从视频正文和参考素材排除。[H3 原版首帧写法](../skills/h3-prompt-writing/references/base-en.txt)

同场景需要首尾帧接力时只用端点实际可接收的原帧。原生 `reference_video` 路径按当前模型接受的图像及声音附件投影，分镜图生视频路径以分镜图为首帧，尾帧须另验当前端点支持。没有参考视频、参考音频或尾帧时，按可用输入设计镜头，采用动作、视线、构图匹配、光效、遮挡或环境声桥

H3 的多模态写法按当前请求实际携带的媒体分配职责，用图片固定人物或空间，用视频参考动作与运镜，用音频参考音色或节奏。[MiniMax H3 官方 Skill](../skills/h3-prompt-writing/SKILL.md) [当前端点能力及样片证据](../docs/h3-routes.md)

## 视听具象化

负责视觉提示词的 LLM 先理解剧情、人物关系、情绪和剪辑目的，送视频模型的正文只写观众在成片中看见或听见的内容。把「他愤怒」写成眉头收紧、下颌绷紧、拳头在身侧攥住。把「节奏紧凑」写成转身、快步上前、抓住手腕、当即甩开；按实际申请时长安排这些事件。始终按当前模型约定引用真实媒体与说话人

图生视频从实际参考帧出发，优先写动作、运镜和随时间的变化。剧本解析、导演备注、质量评价和生成任务说明保留在 ArcReel 的制作字段。模型专属声明、排除项及声音标记沿用原生接口

静默镜头写嘴唇自然合拢、眼神、动作和自然呼吸，声音只列现场环境与动作声。多人物对白按发声时序写明当前说话者，听者闭口、用动作或表情回应。纯画外音镜头按静默画面编写，旁白继续走后期音轨。数字、字母与单位可在新创作对白的定稿前用自然中文读法书写；已有定稿原样发送，其读法变体的收益待同模型音频对照

## 原生规则的依据

- 生产分镜优先稳定人物首帧。常规分镜图把一到两名关键角色和一个场景作为参考图编排的起点，群戏、关键道具与有效接续按构图决定。新建核心定妆图时可用一张多视角设计图核对脸、身形与服装。[ArcReel #947](https://github.com/ArcReel/ArcReel/issues/947) [ArcReel #353](https://github.com/ArcReel/ArcReel/issues/353)
- `image_prompt` 负责开场的单幅构图，`video_prompt` 负责从实际首帧开始的表演、运镜与声音；对白按模板给出的有效语速计时，连续动作选择性使用关键帧。[ArcReel 提示词调研](https://github.com/ArcReel/ArcReel/blob/main/docs/research/arcreel-prompt-best-practices-research.md) [ArcReel #1092](https://github.com/ArcReel/ArcReel/issues/1092) [ArcReel #983](https://github.com/ArcReel/ArcReel/issues/983) [ArcReel #2164](https://github.com/ArcReel/ArcReel/issues/2164)

| 社区材料 | 本候选采用的做法 |
| --- | --- |
| [Drama Skills H3 专篇](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-video-prompts/references/minimax-h3.md) 与[审阅规则](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-review/SKILL.md)（MIT） | 从定稿场景、分镜状态查到送模与成片接缝，按证据返修；同框按发声节拍控制口型。H3 三段或六段由 [MiniMax 官方模式指南](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing) 和实际接口决定 |
| [Prompt Hub 分镜手册](https://github.com/fatedawn/ai-video-prompt-hub/blob/main/docs/%E5%88%86%E9%95%9C%E6%8F%90%E7%A4%BA%E8%AF%8D%E6%89%8B%E5%86%8C.md)（仓库 Apache-2.0，收录内容按条目许可） | 拍清站位、朝向与视线，按现场发生时间编排动作、开口和声音，给下一段明确的可见起点 |
| [WaooWaoo 视频导演 Skill](https://github.com/waooAI/waoowaoo/blob/main/src/lib/creative-skills/skills/video-direction/SKILL.md)（Elastic License 2.0）与 [Toonflow 连续性规则](https://github.com/HBAI-Ltd/Toonflow-app/blob/master/packages/teams/storyboardTeam/knowledge/continuity.md)（MIT） | 对白、动作能同时发生就重叠计时；让出入口的持物手、动作和站位可核对。以各仓库为调研参考，采用自己的 ArcReel 阶段指令 |
| [Awesome Short Drama Skills](https://github.com/UnderleveledBuilder/awesome-short-drama-skills/blob/main/skills/short-drama-skill-finder/SKILL.md) 与 [novel-to-manju](https://github.com/senmanx/novel-to-manju)（均 CC0） | 索引用于按阶段和模型查找原始 Skill；复用角色卡与定妆设计思路，保留 ArcReel 原生资产及工作流 |

影视化规划按人物目标、叙事节拍、行动后果和当集悬念决定切分。剧本把心理与解释落实到线索、表演和选择；分镜先设计观众获取信息的顺序和整场空间关系，再按剧情和请求能力划分媒体单元。已有导演与审片 Skill 用实际接点两侧的动作、视线、道具与声源复查，写出镜头 ID、时间点及最早出现问题的阶段。[Drama Skills 分集](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-develop/references/episode-architecture.md) [场面调度](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-storyboard/references/blocking-playbooks.md) [ArcReel #2473](https://github.com/ArcReel/ArcReel/issues/2473)

参考 `ai-short-drama` 的按因果改编和按信息变化切镜方法，使用独立编写的 ArcReel 指令与示例。视频段内切镜按实际供应商能力选择，使用 H3 时继续遵循其官方模式指南。[小说改编](https://github.com/ChinaYouShen/ai-short-drama/blob/main/references/adapt.md) [分镜与接点](https://github.com/ChinaYouShen/ai-short-drama/blob/main/references/board.md)

## 团队衔接经验的采用方式

以团队提供的《上下段视频衔接·施工手册》《运镜与声音衔接规范 v3》《提示词片段》和《短剧流水线 v6》为对照，把可用方法归入 ArcReel 原生阶段

| 环节 | 采用的方法 |
| --- | --- |
| 剧本 | 保留定稿的动作、器物、视线和台词，细化动作和情绪的可见表达。按段的进入、变化、落点编排；独立计时，15 秒为上限 |
| 分镜 | 每相邻两段明确上一段收幅、切点、下段起幅、机位及声音。靠镜位、细节和声源交代情绪与空间。连续动作优先复用实际末帧；换场选择有动机的剪法 |
| H3 | 采用官方当前模式指南与原生资产绑定，一次写清真实说话人、动作次序、首帧和声音。只发送实际上能看到或听到的生成内容；画外音、字幕和带字故事板留在视频生成之外 |
| 剪辑与验收 | 保持环境声床，利用声音先入或后延。实际抽检切点两侧、对白和字幕；需要重做时只退回受影响的单元 |

团队在自有通道的对照里，同一输入图用于普通多参时的首帧灰度差为 47.5，附上段参考视频时为 47.8，首尾帧专用任务为 12.0。这个结果用来区分普通参考与关键帧；现用 ArcReel 通道路由仍按实际能力和预览验证。固定镜头数、固定参考图序号、固定声轨数和原流水线脚本均不作为 ArcReel 的制作要求

## 局部审阅

逐条比对成片的首、中、尾帧及相邻两侧接点，看身份和服装、手脚和脸、光色、道具状态、视线轴线、动作落点。听音检查台词逐字、实际说话人、速度、对白开口与动作同步、静默镜头是否出现额外人声、连续底声及有无背景音乐。以项目、集、单元、媒体版本和时间点记录缺陷与证据

定位到可修正单元时先选择调整剪点、重新映射资产、剪短停顿或修改提示词。已获批的付费重做限一次且只提交缺陷单元，保留合格版本，修正后复查该单元和两侧接点。相同问题仍存在或主因不明时转制作主管判断

成片比对用同一原文、模型、画幅、输入参考图和候选档位，分别记录基线与变体的标准版本、实际编排及申请秒数、最终提示词、任务、费用和成片。口型对照至少覆盖静默反应、仅后期旁白、双人交替发声。单独对比数字和字母的原文读法与中文读法，锁定同一首帧、时长和台词含义，再听审发音。主观或随机偏差较大的项目可用新的样片复验

## 文本对照与手写样片

切换到更昂贵的模型前，先向用户说明模型、试验范围和预计费用，获得明确许可后再提交。独立测试、模型对照和超时重试均遵循这条规则

《奉天1988》自动化验证保留旧版 434 字原文范围与 70 秒成片作为对照。Kimi K3 两轮分集使用原著前两章的同一段连续源文。首轮 `dramaflow-1.2.0` 将第一集切在 487 字处，停在骑车赶赴钢厂，剧本因单个单元混用现场对白与独立旁白被 ArcReel 拦下。`1.2.1` 将首集切到 804 字，包含摆摊和保卫科喝令关火。同期 GLM-5.3 原生分集等待超时，未返回分集结果。独立科幻样本《静默港口》使用同一版规则，第一集落在主角实际取下自己的返航电池来尝试开门救人

`1.2.2` 指定现场对白与独立旁白分别使用对应的原生单元。《奉天1988》复测的 14 镜共 104 秒，通过 ArcReel 原生剧本准入，仍有多句旁白重复画面动作。《静默港口》仍有一个单元混用两种发声，`1.2.3` 复测因未登记资产被拒，原草稿留存。三组 Kimi K3 文本试验共 7 次，ArcReel 用量记录合计 ¥9.148024

`1.2.4` 要求剧本旁白补充画面和现场声无法传达的必要信息，删去复述并重新估时。各镜资产引用与说话人须能对应输入中的已登记资产或本次的 `new_assets`。ArcReel 原生 dry run 已确认剧本和视觉请求都含完整阶段指令，项目版本和任务数保持一致。候选在独立项目验收

HY4 Flash 使用 `1.2.4` 将《奉天1988》同一段 5,591 字原文切为 8 集。第一集覆盖 944 字，结在张远应对关火命令、保卫科搬出厂长警告。首集原生剧本 15 镜、123 秒，后半段保留了三个工人的反应和摆摊冲突。前段有四镜连用旁白，合计 41 秒，尾镜让厂长提前现身，暂缓媒体生成。分集与剧本合计记账 ¥0.0937505

独立科幻样本《静默港口》切为 2 集，第一集覆盖 593 字，结在已救出一名乘客、主角钻入客船后门缝开始下沉。首集原生剧本为 14 镜、96 秒，无旁白和原生阻断项，分集与剧本合计记账 ¥0.0525845

《奉天1988》使用同一份分集大纲、944 字源文及逐字相同的 ArcReel 剧本请求做模型对照。DeepSeek Flash 编排 19 镜、113 秒，带旁白的镜头共 23 秒，厂长留在下集。原生检查通过，仍有未经原文支持的收尾台词和可读屏显。此请求记账 ¥0.128908。`1.2.5` 将原文集尾边界和无字界面要求前移到剧本阶段，复测为 17 镜、103 秒，仍自行加了收尾台词，漏录两句工人发声。`1.2.6` 对照 `source_text` 和 `utterances` 明确逐句核对及集尾原文锚要求

`1.2.6` 的 DeepSeek Flash 复验为 16 镜、114 秒，单镜 4–12 秒。三句工人对白分别登记，结尾与原文切点一致，原生剧本准入通过。原生视觉编写补全了 16 镜，保留发声字段，未把旁白原文传入视觉提示。视觉输出仍以中文为主，且一个旁白镜头描述嘴唇张开。`1.2.7` 三镜复测写出英文视觉提示词，保留原生中文台词，旁白镜头闭口，但一名工人仍隔着帽子说话。`1.2.8` 明确交代道具遮挡时先露出嘴再说话，并标注镜外发声位置

`1.2.8` 在独立工程对同一份自动剧本写满 16 镜视觉提示，英文为主，中文发声字段保留。旁白镜头的角色按动作提示保持闭口，讨债声定位在门外，三句工人对白对应三个可辨认的说话位置。16 条原生视频请求预览均保留已有对白和无配乐字段，旁白原文不进入图像或视频正文。当前 H3 端点仍在正文附带 ArcReel 原生的 `Avoid: BGM、文字字幕、水印、Logo`。基础资产预检 13 项 ¥0.26，H3 生效档位为 480p，视频报价待分镜首帧就绪。此次仅验证真实文本模型的阶段输出，成片尚未验收

2026-12-02 独立工程完成《奉天1988》第一集 16 镜、114 秒。IMG-2.5S 生成 13 项基础资产和 16 张首帧，ArcReel 记账 ¥0.58，三段 TTS 另记 ¥0.048。H3 兼容端点拒绝内嵌首帧且未收费，16 镜随后经同一供应商的 H3 Frames 素材 ID 方式生成，实际扣 174 积分。ArcReel 时间线 `tl-4a2e9938` 带旁白、关闭字幕烧录、BGM 轨为空。交付版 854×480，波形核对确认旁白在 15、29 和 38 秒进入。抽查首中尾帧未见字幕，约 94 秒保卫干事帽子有连戏跳变

2026-12-01 两个独立项目使用相同的自写《雨夜旧站》原文和同一份初版候选指令。HY4 Flash 初试和补强后的复验都只返回开场一镜；第一次视觉编写写出了闭口动作，漏写了送模无配乐标记。GLM-5.3-Flash 的原生规划给出 11 镜并覆盖收尾，但两句明确对白都漏出原生发声字段。在另行补入试验发声字段后，GLM-5.3-Flash 完成静默、纯旁白、双人对白三镜的视觉提示词，三镜均写出无配乐，旁白留在原生发声字段。整集自动生产尚未通过。ArcReel 用量记录为 HY4 Flash 三次共 ¥0.0608585，GLM-5.3-Flash 两次共 ¥0.1407624

[《奉天1988》第一集手写稿](fengtian1988-e01-prompts.md)使用正式脚本的 8 个分镜和原生发声数据，由人工编写。实际分镜包含界面图形和供应商标识，手写稿同时给出重制静帧的画面描述。本轮仅完成文本编写和规则预览，720p 的历史样片与当前候选的 480P 对照属于不同验收记录

## 导演故事板

将无版式的参考图、关键画面和俯视机位图导出到故事板资料目录。在同一目录创建 JSON 清单。用 `python3 production/storyboard.py manifest.json director-board.html` 生成自包含 HTML，可用浏览器打印。清单引用资料目录内的 PNG、JPEG 或 WebP。制作审批稿和生成素材各自使用原文件

- 页首填写 `project`、`episode`、`sequence`、`aspect_ratio`
- `cast` 和 `sets` 各是 `{ "label": "名称与状态", "image": "art/reference.png" }` 的数组
- `camera_map` 使用 `label`、`image`、`notes`，在俯视示意图标明主体位置、轴线、机位与运动方向
- `shots` 记录 3—6 个关键画面，依剪辑顺序填写 `label`、`image`、`timecode`、`unit`、`camera`、`action`、`dialogue`、`sound`、`continuity`，没有对白时写「无对白」。该数量用于展示关键画面，可跨多个视频单元
- 页脚填写 `credit`、`revision`、`date`、`standard_version`

## 原生 Agent Profile

日常工厂生产由阶段请求自动携带标准。需要 ArcReel 内嵌 Agent 的剧情演绎会话也自动加载这套规范时，将当前版 ArcReel 的完整原版 Profile 与 DramaFlow 专业 Skills 打包到独立目录

[ArcReel 原生提示词和制作输入](native-templates/README.md)记录 WebUI、API 与项目画风的可配置项，以及发行版升级时的持久化行为

```bash
python3 production/prepare_profile.py upstream/agent_runtime_profile profile-dramaflow-1.2.8
```

ArcReel 通过 `ARCREEL_PROFILE_DIR` 读取外置 Profile 并物化到新项目。服务启动时也会同步既有项目的内置文件，按 manifest 保留创作者已改过的副本。工厂启用阶段指令不需要全局 Profile 切换。[项目创建及资料物化](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/lib/project/project_manager.py) [Profile 字段与同步规则](https://github.com/ArcReel/ArcReel/blob/260e0e92e2c570b5e746e3a5869a81baa1732a8e/lib/agent/profile_manifest.py)
