# ArcReel 第六、七集滚动生产复盘

第六、七集为内部编号，均对应同一个前台集位的历史版本。这里以首次用户指令到首次文件导出比较墙钟时间。第六集旧报告以规划任务起点计算 117 分 14 秒，两种口径相差约 52 秒。两次均为开发改动之前的线上记录，导出代表产物可看，不能证明质量通过

| 口径 | 第六集 | 第七集 |
| --- | ---: | ---: |
| 从首次用户指令至导出 | 118 分 07 秒 | 64 分 14 秒 |
| 故事板任务 | 75 | 20 |
| H3 调用、实扣、重复实扣 | 24 次、470 积分、227 积分 | 10 次、293 积分、0 积分 |
| 账本人民币合计 | ¥10.39 | ¥9.07 |
| Agent 调用 | 48 次、¥6.49 | 28 次、¥6.46 |

第七集板任务从首开至末张完成 25 分 10 秒，单任务累计显式依赖等待 704 秒、可执行排队约 9 秒。视频峰值并发为 3，墙钟执行跨度 18 分 08 秒，单任务累计执行约 2,998 秒、排队约 3,949 秒。板就绪到对应首个供应商请求相隔约 7 秒至 28 分 23 秒，含图片检查、Agent 工作和视频槽位排队。首板完成到首个视频请求相隔约 23 分 47 秒，远早于这个提交时间已有逐板唤醒。此处账本无法辨认某张板首次通过语义审查的时间，不能将全部延迟判为队列空等

第七集 28 条会话调用账本记录了 86,722,406 输入 token、86,263,808 缓存命中 token 和 262,083 输出 token。事件有 71 次批次读取、70 次 Bash、22 次 Read、25 次审图、11 次视频检查和 15 次正式稿修订。批次读取属于可替代的状态检查，语义审图与审片仍需要保留。Bash、Read 和修订可能同时承担上下文取证与机械执行，账本无法将单笔 token 细分至工具或模型内部判断。9 次故事板逐产物唤醒及 9 次视频逐产物唤醒均有确认回执。十张重复故事板直接成本 ¥0.20，两个失败正式稿任务均产生了文本调用，共 ¥0.40649

## 实现与归因口径

显式滚动模式现在由程序把已经过技术预检的视频候选排在等待之前，保留真正的素材、实际末态、审核和费用依赖。资产也按产物就绪唤醒。板图及视频通知给出对应的只读检查入口。会话消费事件即可继续已就绪单元，批次读取用于恢复状态和诊断。将板图是否合格、声音是否完成等语义决定保留在审片路径上，付费提交仍通过原生工具准入

用 [生产记录读取脚本](arcreel-production-run.py) 在 SQLite 只读副本或主机上按内部会话 ID、供应商会话 ID 和持久批次成员关联任务及账本。输出含显式依赖及可运行排队时长、峰值任务并发、按目的和状态归集的模型费用、重复成功媒体费用、板到首个视频提交间隔，以及逐会话调用的计量与后续工具。重复成功是同任务类型及资源 ID 的再次成功，不等于每次重复均是质量返工。会话窗口用于对照事件，不能作为单条工具 token 成本。用户消息数是介入线索，不能判别其中哪条是修复决策。脚本可在既有媒体完全复用、某个环节无任务的情况下运行

## 第七集逐调用对照

以下时间为 UTC，费用为人民币。同一个窗口常含多种工作。工具缩写只用于区分目的，不将整次调用费用归给某一种工作。首条账本记录之前还有会话发起、技能加载、计划读取及原文核查

| 调用 | 开始 | 输入 / 缓存命中 / 输出 token | 费用 | 该窗口内可观察工作 |
| --- | --- | ---: | ---: | --- |
| 983 | 13:53:23 | 4,152,811 / 4,027,904 / 20,327 | ¥0.57355 | get_script_plan_content ×1、Bash ×6、patch_script_plan ×2、confirm_script_review ×2、get_workflow_plan ×1、get_asset_sheet_status ×1、generate_episode_script ×1、generate_assets ×1、inspect_images ×1、get_generation_batch ×2 |
| 988 | 14:05:23 | 2,720,895 / 2,686,464 / 9,823 | ¥0.25490 | inspect_images ×2、get_generation_batch ×2、Bash ×1 |
| 989 | 14:06:35 | 947,463 / 941,312 / 2,664 | ¥0.07127 | Bash ×9、ToolSearch ×1、get_episode_script ×1、generate_episode_script ×1、get_generation_batch ×4、generate_storyboards ×1 |
| 994 | 14:09:40 | 3,774,942 / 3,756,544 / 12,061 | ¥0.28355 | get_generation_batch ×12、inspect_images ×2、Bash ×12、Write ×1、Edit ×9 |
| 997 | 14:13:36 | 7,022,454 / 6,995,712 / 26,623 | ¥0.54630 | get_generation_batch ×3、inspect_images ×1、Agent ×1、Read ×4 |
| 999 | 14:16:54 | 1,665,194 / 1,637,888 / 2,840 | ¥0.14285 | Grep ×1、inspect_images ×4、get_episode_script ×1、Bash ×1、generate_episode_script ×1、get_generation_batch ×1 |
| 1001 | 14:18:14 | 1,798,935 / 1,770,624 / 12,775 | ¥0.22965 | inspect_images ×1、Read ×2、Bash ×5、patch_episode_script ×9、get_workflow_plan ×1、generate_storyboards ×2、get_generation_batch ×1 |
| 1005 | 14:21:11 | 6,858,232 / 6,814,848 / 68,972 | ¥0.91114 | get_generation_batch ×5、generate_storyboards ×1、inspect_images ×2 |
| 1007 | 14:22:03 | 2,423,884 / 2,416,768 / 4,771 | ¥0.14907 | get_prompt_preview ×1、Bash ×9、Read ×2、patch_episode_script ×2、get_workflow_plan ×1、get_episode_script ×1、generate_storyboards ×2、inspect_images ×1、get_generation_batch ×2、ListAgents ×1 |
| 1010 | 14:24:03 | 8,557,645 / 8,538,880 / 16,816 | ¥0.51361 | Bash ×2、get_generation_batch ×2 |
| 1011 | 14:24:45 | 2,059,687 / 2,051,072 / 41,316 | ¥0.42980 | get_generation_batch ×3、inspect_images ×1、get_episode_script ×1、Bash ×2、Read ×1、patch_episode_script ×2、generate_storyboards ×1、get_workflow_plan ×1 |
| 1013 | 14:25:53 | 5,368,379 / 5,351,680 / 13,251 | ¥0.35347 | inspect_images ×1、generate_storyboards ×1、get_generation_batch ×1 |
| 1015 | 14:26:49 | 1,726,263 / 1,722,752 / 1,137 | ¥0.08503 | generate_storyboards ×1、inspect_images ×1、get_generation_batch ×1 |
| 1017 | 14:28:14 | 1,306,477 / 1,303,296 / 494 | ¥0.06245 | generate_storyboards ×1、inspect_images ×1、get_generation_batch ×1 |
| 1019 | 14:29:22 | 1,316,830 / 1,313,664 / 403 | ¥0.06210 | generate_storyboards ×1、inspect_images ×1、ToolSearch ×1、get_generation_batch ×1 |
| 1021 | 14:30:32 | 1,770,962 / 1,767,680 / 1,121 | ¥0.08624 | edit_images ×1、inspect_images ×1、get_generation_batch ×1 |
| 1023 | 14:31:22 | 1,339,752 / 1,336,704 / 649 | ¥0.06476 | inspect_images ×1、get_episode_script ×1、Bash ×2、patch_episode_script ×2、get_workflow_plan ×1、list_resource_versions ×1、generate_storyboards ×1、get_generation_batch ×1 |
| 1026 | 14:32:37 | 5,001,421 / 4,992,128 / 4,972 | ¥0.25805 | get_generation_batch ×5、inspect_images ×1、get_workflow_plan ×1、generate_storyboards ×1、get_prompt_preview ×2 |
| 1028 | 14:33:37 | 4,687,797 / 4,673,920 / 2,144 | ¥0.23186 | generate_videos ×2、inspect_images ×1、get_timeline ×1、get_generation_batch ×1 |
| 1032 | 14:35:09 | 2,893,417 / 2,883,072 / 1,486 | ¥0.14790 | inspect_video_units ×1、get_generation_batch ×1 |
| 1034 | 14:39:43 | 1,469,636 / 1,465,984 / 1,171 | ¥0.07531 | inspect_video_units ×2、get_generation_batch ×5 |
| 1037 | 14:42:22 | 4,012,065 / 3,998,720 / 5,807 | ¥0.23309 | inspect_video_units ×1、get_generation_batch ×1 |
| 1040 | 14:45:40 | 1,540,161 / 1,536,512 / 2,443 | ¥0.08830 | inspect_video_units ×1、get_generation_batch ×1 |
| 1041 | 14:45:53 | 1,556,053 / 1,552,512 / 1,092 | ¥0.07792 | inspect_video_units ×2、get_generation_batch ×2 |
| 1044 | 14:48:11 | 2,626,824 / 2,619,648 / 1,809 | ¥0.13361 | inspect_video_units ×1、get_generation_batch ×2 |
| 1045 | 14:50:44 | 2,131,744 / 2,126,080 / 1,080 | ¥0.10501 | inspect_video_units ×1、get_generation_batch ×2 |
| 1046 | 14:51:24 | 2,157,455 / 2,151,808 / 1,010 | ¥0.10545 | inspect_video_units ×1、manage_timeline ×1、render_final_cut ×1、Bash ×1、get_generation_batch ×2 |
| 1047 | 14:53:35 | 3,835,028 / 3,829,632 / 3,026 | ¥0.18819 | AskUserQuestion ×1 |
