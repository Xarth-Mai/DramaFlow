# DramaFlow 影视专业制作体系升级计划

Status: proposed
Decision: open

## Background

目标是在保持模型、项目预设、成本和跨集并发能力的条件下，让每个创作选择都能回答观众此刻需要理解什么、什么证据足以说明、何时应切换或停留。验收从原文追到正式成片，区分规则可用、实际执行和观影改善

## Design

沿用[解耦架构](../implemented/arcreel-native-decoupling-refactor.md)。Hermes 负责接收、启动、查询、推进与暂停，ArcReel 制作 Agent 通过四个原生装配的 Skills 判断创作问题。程序继续处理引用、对白、媒体、时长、版本、付费去重和准入。保留 get_pending_items、部分放行、逐产物唤醒和并发修订，只有真实物理依赖、确定性失败和严重语义错误阻塞相关单元

项目设定与分集原文确定风格及改编权限 → 整集导演依据与正式资产 → 逐批正式脚本和分镜 → 按需关键帧与可选预演 → H3 预览及素材版本 → 选段和时间线 → 配乐、字幕、混音与交付。各阶段按实际依赖滚动推进，复用已批准版本。定稿剧本保持事实、次序和台词，小说仅在授权内影视化。不得靠添加无效动作、镜头或付费秒数补时长

### 专业覆盖矩阵

| 领域 | 改造前依据与覆盖 | 本轮补齐及可观察产物 |
| --- | --- | --- |
| 戏剧叙事 | 分集已有因果、钩子与回收，部分覆盖 | 角色策略改变、失败代价和信息差决定节拍，在原文与正式镜头间定位证据 |
| 调度 | 已有门内外空间和动作触发 | 用遮挡、景深和进退表现权力变化，只在空间含混时补全景 |
| 摄影 | 已有轴线、机位与运镜 | 用注意力、视点、透视和焦点决定切或停，30° 和轴线作为判断依据 |
| 演员指导 | 已有克制微动 | 用有阻碍的行为目标、倾听与潜台词代替情绪堆叠，允许静止 |
| 动画运动 | 已有动作交接，重量感部分覆盖 | 预备、支撑、弧线、接触、跟随与收束落实到关键姿态，夸张按风格使用 |
| 场记 | 正式剧本与媒体版本 | 区分计划与实际末帧，按故事日、知识、服装、持物和动作阶段核对，记录版本及偏差 |
| 美术 | 已有角色四视图、场景五视角、道具七视图 | 项目设定复用年代、剪影、材质、尺度和母题，整集色彩变化写入调度 |
| 灯光 | 已有光向与软硬 | 核对光源世界位置、遮光、衰减、肤色及反打，保留有因变化 |
| 故事板 | 已有关键格，缺少可选动态预演指引 | 按真实布局和累计时点预演，验证遮挡、动作结果、读图时间 |
| H3 | 已有 Ref2VA、绑定与预检 | 冲突时先去辅助效果和无动机运镜，无法保全原文、身份、动作与发声时退回重排 |
| 声音 | 原生角色声音已覆盖，旧规则强推连续心声 | 分清私语、心声、画外音和对白，允许环境底声、悬念及反应留白 |
| 剪辑 | 已有接缝修复和裁切 | 按情绪、故事、节奏、注意力、平面与空间选段，保护尾音和动作余量 |
| 配乐 | 已有共享授权、乐句、主题及闪避 | 按知情时点决定提前暗示或延后强调，比较有无配乐时的可懂度 |
| 后期 | 已有时间线、字幕及人物介绍 | 锁画后对版、检查安全区和局部色差，变更重验受影响音画 |
| 成片 | 已有 Blind Watch 和技术解码 | 先记观众实际所见，再对照因果、表演、摄影、连续性、美术、剪辑、声音、配乐和技术，按阻断、改善、创作差异分类 |

### 实现位置与边界

- [导演](../../skills/dramaflow-directing/SKILL.md) 新增 story-and-continuity.md、visual-development-and-lighting.md，扩充 camera-and-space.md、performance-sound-and-effects.md。整集已有 direction.json 时复用 narrative_goal、coverage_scope、space_and_lighting、character_states、key_action_handoffs。无文件时由 [ScriptWriter 上下文](../../dramaflow/director/episode_direction.py) 直接提供感知、反应、结果和停顿原则。独立[导演模板](../../prompts/templates/director/episode_direction.md) 的 arc、staging 和 shots 仍按其原契约输出，未发现写稿前自动生成 direction.json 的调用，不以模板存在推断已运行
- [H3](../../skills/dramaflow-h3-production/SKILL.md) 新增 motion-and-previsualization.md，更新 h3-production-standard.md。保持英文执行描述、源语言原话、完整请求双预览、真实端点图像和音频绑定、字符与时长限制。7 字/秒仅用于规划，按发声、呼吸和实际尾音调整。预设 narration_delivery=post_production 影响独立旁白 TTS，lib/speech/character_voice.py 按 drama 与 reference_video 判定原生角色声音，保留 video_generate_audio 和 reference_audio，不改预设
- [配乐](../../skills/dramaflow-bgm-scoring/SKILL.md) 扩充 bgm-scoring.md。局部空白无需绕过准入，整集缺配乐仍受 dramaflow/bgm/qc.py 约束，用户明确要求无配乐版时才走支持 allow_no_bgm 的接口，曲目授权始终检查
- [交付](../../skills/dramaflow-delivery-qc/SKILL.md) 新增 editing-and-finishing.md。lib/edit_timeline/model.py 的 EditClip 共用 trim 和 source_volume，混合原声无法直接独立滑移对白，优先片内声桥或共同切点。局部调色只在副本试验，未经版本化对版不得进入正式输出
- [补丁清单](../../patches/README.md) 和根 README 修正遗漏的 080。060 仅同步两处原生入口文案，补丁数量和上游触点不变。[回归用例](../../tests/test_director_and_profile.py) 检查真实写稿输入的跨批状态和无导演文件时的留白。无删除文件

### Alternatives

不引入岗位 Agent、场记库、固定权重、额外整集模型审查、逐镜调色、分轨推理或新 GPU 服务。预演可由本地 FFmpeg 完成，无需新增服务、付费素材或临时配音。确定性规则不裁决构图偏好。若缺少独立音轨，保留原声完整性优先于追求 J/L Cut

## Implementation

按现状与资料核对、四套知识更新、导演到生成传递、剪辑预演验证、历史回放与收尾推进。2026-12-14 本地核对如下

- python3 scripts/arcreel_build.py check-patches 通过，429caaf6f434、8 个补丁、4 个 Skills、12 个模板。python3 scripts/arcreel_build.py test 使用独立空工作目录，DramaFlow 27、ArcReel 边界 282、端点 59 全通过，含 Profile 物化、用户定制保护、去重、唤醒、字幕和真实混音。git diff --check 通过。未改媒体代码、依赖或构建，不涉及镜像发布
- 对比本轮开始时的 HEAD，四个入口合计净增 255 字符，按需参考文档净增 9040 字符，独立导演模板减少 278 字符。文件长度不等于模型 token 或账单。无新增常驻调用、付费生成或线上任务
- 历史样本为 tmp/xiaofubao_validation/projects/fubao-ep01-native-replay-20261209。只读解析两集正式脚本，按 native 档、最多三段音频调用 render_video_unit_prompt，13 个单元正文渲染为 3745–5821 字符。未走完整供应商请求预览，不能据此确认附件、有效时长或计费准入
- FFmpeg -xerror 完整解码 13 段 v1 素材和 5 个历史导出。EP01 tl-d2f6b9f4 每 3 秒、EP02 tl-525c444b 烧录字幕版每 2 秒抽帧，结合脚本与时间线复核。抽帧不能证明微表情、音色、口型、逐帧动作或完整盲看通过

| 历史证据 | 具体决定与尚缺验证 |
| --- | --- |
| EP01 约 30–42 秒由书房切到女孩扶门、握腕 | 保留门框及内外声源，确认听到哪句话再切反应，不能从近景推定视线通达。微动与穿帮待连续观看 |
| EP01 约 45–63 秒手镯发光、落地及再抓，原文为黑红木质 | 对比常态、发热和复原，保留热光，检查手腕、衣着与道具归属，不把光效当成换色或提前换装 |
| E1U7、E1U8 | 王建业、王超 reference_audio 为空，当前渲染报 unbound_audio，重生成前补齐本人确认音色，不能据此认定旧片说错人 |
| E1U9 | 正式稿把“爸爸。”与“我想躲起来，去莲花村。”分为对白及心声，后者标注 9.2 秒，首条对应 recorded 字幕 7.73 秒开始。复核口型与声音，禁止直接用计划时间覆盖实录 |
| E1U7 v1 | 末条字幕止于 19.915 秒，20 秒原片仅余 85 毫秒，tl-d2f6b9f4 保留到片尾。须听辨尾音，不凭余量宣称截断 |
| E2U7 | 实际故事板 3 列 2 行，按正式稿 0、2.5、5.5、6.5、11、13.5 秒起镜，16 秒结束。FFmpeg crop 后补齐偶数尺寸再 trim、concat，24 fps 得 384 帧。第三格呈现松手和下落，需查实片落地结果，勿在下段重复释放 |
| EP02 约 37–51 秒出门、跌落、抱膝、追至沟中 | 保留门槛、落点、伤膝与来者位置。核对下一镜承重和接触阶段后再裁掉重复动作 |
| 两集共 6 个有声单元、23 条 recorded 字幕，其余 7 个 silent | E2U12 末条止于 6.17 秒，裁至 9.5 秒仍有反应时间。旧档未给出完整 alignment_needs_check 证据，交付前仍需核对实声和强制对齐 |
| 系统 ebur128 与随包 audit_exported_audio 一致 | EP01 tl-889b79d7 为 −13.2 LUFS / +0.2 dBTP，tl-d2f6b9f4 为 −14.3 / −1.0。EP02 tl-4088e10c 为 −17.0 / −0.8，tl-525c444b 两版均为 −14.8 / −0.7。三份 true_peak_high 警告，不能据此判断配乐掩盖对白。后者时间线无 BGM，需在有授权配乐版本复听闪避和恢复 |

## Acceptance Criteria

- 本地结果覆盖装配、部分历史兼容、实际素材处理与创作决定。待验证历史项目继续生产、暂停恢复、实际 Agent 采纳、完整请求、全片盲看和真实生产质量。尚不建议直接发布
- 获得预算后用同参数、同模型的一集未生成正式项目从原文生产到交付。先盲看再对照原文和可比历史基线，按版本、镜号、时间、观察、影响、最早错误及最小修复记录。要求关键剧情完整、锁定对白及归属完全正确、身份与音色无明确错配、严重连续性缺陷、截断和解码错误为零，全部应对齐字幕 recorded 且 alignment_needs_check 为 false
- 首次通过率为首次付费后即通过素材审查的单元数除以首次付费单元总数，分别列供应商故障、内容缺陷与人工重做。100% 为优化目标。与复杂度相近基线对比通过率、付费重试、文本与生成费用、总秒数、处理耗时和单集墙钟时间，目标为通过率提高、重试减少、成本无不合理增长且效率保持或提高
- 对叙事吸引力、动机、克制表演、摄影、空间、风格、运动、节奏、声音及拼接感给出同维度镜头证据。付费验收和部署分别授权，证据齐备后迁移至 implemented

## 资料与适用范围

- [ScreenSkills 场记](https://www.screenskills.com/job-profiles/browse/film-and-tv-drama/technical/script-supervisor-film-and-tv-drama/) 用于故事日、服装与动作分解，[Disney Story](https://www.disneyanimation.com/process/story/) 用于故事板验证叙事，[Judith Weston 访谈](https://judithweston.com/web/photo-gallery/special-events/qa-series/billy-ray) 用于演员意图
- [Berklee 配乐](https://online.berklee.edu/takenote/5-film-scoring-concepts-to-know-for-your-first-movie-score/) 用于声画取舍，[Adobe 分离切点](https://helpx.adobe.com/ca/premiere/desktop/edit-projects/trim-clips/perform-j-cuts-and-l-cuts.html) 用于判断分轨条件，[FFmpeg Filters](https://ffmpeg.org/ffmpeg-filters.html) 用于本地预演。H3 绑定沿用仓库[固定参考](../../skills/dramaflow-h3-production/references/h3-production-standard.md)
- 后续对照阅读包括 McKee、Truby 的叙事，Weston 与 Katz 的导演，Block、Mascelli、Brown 的视觉摄影，Thomas、Johnston、Williams 的动画，Cybulski 的场记，Murch 与 Dancyger 的剪辑，Sonnenschein 的声音和 Van Hurkman 的调色。未逐本核读，行业资料只指导选择，模型效果以作品验收为准
