# ArcReel 原生生产架构审查

审查负载为单实例同时生产多集，供应商存在并发额度、付费请求可能已受理但暂时无响应，编辑者可在生产期间改稿。输入路径从分集和定稿到故事板、H3 执行及剪辑交付，覆盖 fork 自有提交、实际工作区和线上活动发布目录

## 基线与发布差异

原版共同祖先为 `01fe7fac`（v0.39.0）；刷新 `upstream/main` 后，上游独有 26 个提交、fork 独有 17 个提交。fork 已提交净增 3,779 行，165 个文件。17 个提交均纳入变更盘点：路线与模型接入 `09bd35d`、`0f67e0d`；导演、共享上下文、节奏和连续性 `9a1ee44`、`463e4e6`、`498de54`、`393e639`；审查契约、录制与减返工 `d30f1cd`、`c635efd`、`e7a798d`、`5400168`、`dfa0534`、`6ef58bb`、`15b748b`、`09eb807`、`f481077`；字幕历史证据及独立提交 `ce5d255`、`e31ae6d`。其中 `dfa0534` 已删除 1,516 行，`5400168` 已删除 588 行，不能把已删除的旧自动返工链再算进当前复杂度

当前开发 HEAD 为 `e31ae6d`。本轮起始仍有上一轮 32 个未提交文件（+465/−86），包括后台入队、就绪单元、实际首末帧检查和在线音频热补丁。本轮单独计算后续改动。线上活动目录 `/srv/arcreel-native/source` 是混合发布目录，无 Git 元数据。对本地 HEAD 的 4,172 个跟踪普通文件核对 SHA-256 后有 66 处差异，包含业务代码、指南、测试、录制数据和缺失文件，不能解释为 66 个业务热补丁。`server/tool_runtime.py` 与 HEAD 一致；`reference_video_tasks.py` 匹配 `0f67e0d` 时的文件；故事板装配、V3 预览、脚本生成器与工作流 Skill 存在独立覆盖。四个签名音频热补丁模块与开发工作区逐字节一致。核对的是活动目录的磁盘文件，内存已载入版本、构建后前端和整份运行配置分别归属不同证据。本轮线上只读

## 按风险排序的实证发现

| 优先级 | 触发条件和代码位置 | 影响与最小处理 |
| --- | --- | --- |
| 高 | `server/services/tasks/reference_video_tasks.py` 每次 H3 正式任务先调用 `reference_video_visual_basis_digest`，重新渲染并读取源音频及图片，随后又渲染请求，以暂存文件重新算摘要并覆盖前者 | 本轮删除被覆盖的摘要和额外渲染，校验、绑定、检查点共享同次装配的素材。正式任务仅从暂存文件生成实发摘要；无队列的直接入口保留源文件摘要；图片丢失仍返回可定位错误 |
| 高 | `server/tool_runtime.py` 内嵌会话过去用 `batch_waiter` 等整批终态，`server/media_tools/videos.py` 整集补缺遇到未登记故事板会生成整批拒绝。EP02 的 E2U15 最后进入 H3 | 沿用工作区已实现的后台句柄及按就绪单元补缺。同一 Agent 可以继续下游或其他集；付费任务并发额、在途保护、去重及失败恢复仍由 GenerationQueue 执行。真实镜头承接须明确指定单元并等待上段实际版本；任意相邻关系不能自动当成依赖 |
| 高 | `script_generator._merge_reference_visual`、`draft_validation.validate_v3_storyboard_prompt` 对 V3 标题、镜号、时码、对白、引用集合分别匹配；`storyboard_sequence.segment_storyboard_plan_text` 持有写词前文本和写词结果指纹。EP02 首轮 6/9 被拒 | 可确定字段由现有正式导演计划出发，渲染保留 V3 作为编辑及交付格式。结构化分组已经只返回镜号和执行参数；模型重写正文仍是这一链最容易漂移的部分。后续只有在成对重放证明逐字对白和画面细节保真时，才把剩余可确定内容降到渲染器。保留历史正文、标记和导入；本轮没有再增加正则或修复回合 |
| 中 | `server/services/admission/storyboard_batch.py` 已构建素材目录和单元索引，原先每个 Segment 故事板又从脚本寻找单元并重新建目录；`prompt_render.py` 同一渲染也两次建素材目录 | 本轮直接传递原目录和数组索引。整板各格仍从正式分镜定格和已登记资产派生，保持原附件顺序及缺项处理。现有普通分镜上一图依赖保留，Segment 整板独立使用共同场景资产、导演站位与画面状态 |
| 中 | `request_projection.py`、`reference_prompt_preview.py` 和执行器在不同时间装配同一单元；`ScriptGenerator` 在确认导演稿及正式稿阶段分别核对对白与时长 | 确认到提交之间素材、声音、能力和时长可能变化，因此保留编辑反馈、准入、执行冻结三类边界。单次执行与单次批次内可以共享装配；跨请求用 `ArtifactBasis` 和检查点追踪依据。批次还逐单元查整个角色参考音频目录，后续有长集性能采样时可改为该批局部快照 |
| 中 | `ContextBuilder` 读取全剧概览、本集来源及导演计划；开发中的上一集末态来自上一份正式脚本的交接行，EP02 父女在计划相符时仍跳姿势 | 场次 `staging` 已是场次布局及共同光源的归属，逐镜是动作结果的归属，冻结视频是实际状态证据。延续现有 `inspect_video_units` 和时间线源入出点；只在必要的动作交接审查现有素材，不建设第二套状态表，也不以计划文字代替实际画面 |
| 中 | `lib/script/storyboard_sequence.py` 以 `reference_video` 和 `grid_storyboard` 判定整板路线，部分执行规则直接限定 Prism 和 7,000 字符，声明式端点线上还使用签名音频补丁 | 路线的艺术契约（完整整板、同镜号、纪实引用）留在项目能力内，传输方式、上限和媒体限制由端点契约表达。线上签名音频修复已由历史成功回执证明；本轮保留。供应商短边要求和 7,000 ceiling 改为纯能力前需要核对各实际托管路由，不能用 MiniMax 官方参数替代线上 Prism 参数 |
| 中 | `MechanicalSubtitleTiming` 按阅读量分摊，`final_cut` 有自然分句、行宽、裁切投影与烧录；发声实际到点尚未入库 | 已有阅读量、选定媒体版本和时间线投影入口可复用。切换成发声音轨证据时须和源媒体版本绑定，再沿用裁切并确保静默不显示；单纯再按字符切不能验证实音。H3 原声、角色心声和后期配音的实际对齐仍需统一证据 |
| 中 | `speech_composition` 目前只有角色对白和无归属的后期旁白，`narration_delivery` 控制交付方式，BGM 是现有独立曲目轨 | 可以复用同一套音频、混音、淡入淡出和时间线。现有标记把角色内心当无名后期声源，不能用现有对白标记冒充原生心声，否则会驱动画内口型。后续需要验证底层两种声源的真实时长、归属和覆盖；BGM 只用已获授权的可商用素材 |

## 可复用的成熟方法

- Airflow 按已满足的任务依赖和池容量调度；Temporal 将可重放编排与可能重复执行的外部活动分开，外部活动靠幂等和已确认执行记录恢复。对应 ArcReel 已有 `dependency_resource_id`、任务租约及供应商检查点。复用这些状态，只对确需前序输出的任务连边。 [Airflow Scheduler](https://airflow.apache.org/docs/apache-airflow/stable/administration-and-deployment/scheduler.html) [Airflow 调度源码](https://github.com/apache/airflow/blob/main/airflow-core/src/airflow/jobs/scheduler_job_runner.py) [Temporal Activity Definition](https://docs.temporal.io/activity-definition)
- MLIR 允许同一语义有可读文本和内存对象两种表示。Bazel Skyframe 通过声明输入和依赖图做失效及增量重算。对应 ArcReel 已有结构化导演分组、引用解析、请求投影、渲染器和版本指纹。保留导演正文作为作者输入、已确认镜序作为分组依据、已冻结请求作为实发依据。 [MLIR Language Reference](https://mlir.llvm.org/docs/LangRef/) [Bazel Skyframe](https://bazel.build/reference/skyframe)
- 场记在准备阶段抓人物、动作、服装、道具和故事时间，拍摄后把实际 take 和变更交给剪辑。Toon Boom 动态预演用镜格与临时音轨调整节奏，OTIO 用素材、源范围和时间线放置分别表达剪辑。对应 ArcReel 用场次调度、分镜定格、实际素材元数据、裁切范围及音轨；必要时用既有时间线审片，不全量新增预演工序。 [ScreenSkills 场记](https://www.screenskills.com/job-profiles/browse/film-and-tv-drama/technical/script-supervisor-film-and-tv-drama) [Toon Boom Animatic](https://docs.toonboom.com/help/storyboard-pro-22/storyboard/getting-started/animatic.html) [OTIO 时间范围](https://github.com/AcademySoftwareFoundation/OpenTimelineIO/blob/main/docs/tutorials/time-ranges.md)
- MiniMax 官方 H3 仓库及项目现有固定版本归档明确区分 Ref2VA 提示词和模型内部 Context IR。官方接口支持多模态素材和有效的引用组织；甲方 V3 带来的导演可读性可以保留，不能据此宣称标题或 7,000 字符是官方通用语法或上限。 [MiniMax H3 官方仓库](https://github.com/MiniMax-AI/MiniMax-H3) [MiniMax Context IR](https://platform.minimax.io/docs/api-reference/video-generation-v2-h3-context-ir) [本地研发资料索引](README.md)

EP02 的真实取舍已记录在[生产审计](arcreel-ep02-production-audit.md)。衣帽间分镜共享门、衣柜和地毯地标仍有拥抱跳接，因此位置依据适合共用，真实身体状态只在有动作接力的接缝等待和回读。E2U15 的故事板登记错误属于缺少输入，其余无依赖镜段可以同时准备和入队

## 本轮落地与证据

- 三个生产关键文件净减少 90 行，保持原提示词和输入契约。正式执行每条视频从两次提示词渲染、两次媒体摘要降为各一次；Segment 整板批次从每张重复构建素材目录降为每批一次。六份历史 REF2VA 导演稿的渲染结果、附件数量和顺序均一致，长度为 4,029 至 6,821 字符；带角色音频的覆盖来自现有执行器检查点和顺序测试
- 原生 Agent 的剪辑 Skill 已在现有 BGM 轨内使用一条已清权音乐，剧情确需时再加一条，沿用音量、淡化和时间线截断。字幕沿用原生默认烧录和干净版出口。现有混音集成测试实际渲染样例并核对成片时长，未替 EP02 擅自选用或上传新音乐
- 新建向导预选剧情和参考生视频，剧情参考生视频创建时默认 75 秒、视频原声开启、角色声音使用参考音频。已有项目未改写，显式时长、声音开关、音色策略优先。导演在现有 `staging` 设共同场次光影，在每镜落实，并仅安排原作必需的第三人称旁白或有归属的心声。尚无按语言启用 7 字每秒的全链路默认，也没有能够独立交付连续角色心声的已验收生成链
- EP02 E2U12 原生 AAC 长 16 秒。从同一历史正式稿重放机械字幕，第四句被放在约 5.90–8.42 秒；离线听写在约 3.93–5.65 秒识别到对应原声。约 1.97 秒的起点偏差是实际音轨与机械计时的差异，属于必须由版本化实音证据修复的交付缺口，分句或更换字幕样式无法实现时间对齐

本轮无付费请求、无部署、无新成片。真实产能收益、同场生成美术收敛、心声音色及逐句实音对齐仍待验证
