---
id: text/episode_plan
category: text
title: 分集规划
description: 把源文切分为若干集，每集给出标题、集尾钩子与结尾锚点，剧情演绎另给故事节点与下集预告语。
stage: episode_plan
invoked_by:
  kind: agent_tool
  name: plan_episodes
applies_to:
  content_mode: [drama, narration]
  source_kind: [novel, screenplay]
output_schema: lib.episode.episode_planner:DramaPlanDraft
slots:
  content_mode: 创作类型轴值（drama / narration），用于解析命名变体片段
  source_kind: 源文类型轴值（novel / screenplay），用于解析命名变体片段
  target_language: 项目指定的输出语言，未设置时传 null，创作内容使用源文语言
  synopsis: 故事概述；无时传 null
  genre: 题材；无时传 null
  unit_noun: 阅读单位量词（字 / 词），随源文语言
  target_volume: 每集目标体量，键齐全的对象 {units, seconds, units_per_second}；seconds 与 units_per_second 仅按单集目标时长折算时有值，语速已格式化为文本；未设置时传 null
  max_episodes: 本批最多规划的集数，由文本模型的输出上限推导
  context_entries: 已规划末尾若干集，键齐全的对象列表 {episode, title, hook}，标题缺失时 title 为 null；无时传空列表
  instructions: 附加指令正文；无时传 null
  progress: 全局进度，键齐全的对象 {planned_count, remaining_units, window_units}；仅在有附加指令时传入，否则传 null
  window_is_final: 本窗口是否已含全文结尾（规划一段未切分的原文时，是否已含这段原文的结尾）
  failure: 上一轮输出未通过校验的原因列表；首轮传 null
  window: 本批源文窗口正文
protected: false
---
{{ variant("text/episode_plan/intro", source_kind) }}

# Project Info
- Content mode: {{ variant("text/episode_plan/content_mode_label", content_mode) }}
- Output language for titles, hooks, story beats, and teasers: {{ target_language or "source language" }}.
{% if synopsis %}
- Synopsis: {{ synopsis }}
{% endif %}
{% if genre %}
- Genre: {{ genre }}
{% endif %}
{% if target_volume %}
- Target volume per episode: about {{ target_volume.units }} {{ unit_noun }} ({% if target_volume.seconds %}roughly converted from target duration {{ target_volume.seconds }}s at {{ target_volume.units_per_second }} {{ unit_noun }}/s; {% endif %}adjust as needed for narrative completeness)
{% else %}
- Target volume per episode: unset; pace for short-form drama with a complete dramatic arc per episode
{% endif %}
{% if max_episodes %}
- Plan at most {{ max_episodes }} episodes in this batch
{% endif %}
{% if context_entries %}

# Already Planned Context (locked; continue from here without altering prior episodes)
{{ partial("text/episode_plan/lists/context_entries") }}
{% endif %}
{% if instructions %}

{{ partial("shared/additional_instructions") }}
{% endif %}
{% if progress %}

# Global Progress
- Planned so far: {{ progress.planned_count }} episodes
- Remaining unplanned volume: about {{ progress.remaining_units }} {{ unit_noun }} (including this window and subsequent source files)
- Current window covers the first {{ progress.window_units }} {{ unit_noun }}
- If additional instructions constrain total runtime, total episode count, or chapter boundaries, allocate runtime by dramatic density and necessary performance time. Adjacent chapters may be combined into one complete dramatic arc instead of splitting chapter-by-chapter evenly. Keep source coverage contiguous and merge repeated setup into a single beat.
{% endif %}

# Division Rules
- Build the opening around a source-backed pressure, action or choice that tells us something specific about the protagonist. A contradiction, vulnerability or risky decision can make the character memorable. For each scene, identify what changes in the plot, a relationship or the audience's knowledge. Merge repeated setup. Deliver a consequence or partial payoff for the opening promise before the episode introduces its next question. Keep the distinction between what the audience knows and what each character knows.
- For each episode, provide `title` (compelling short title), `hook` (why the episode ends here and what suspense remains), and `end_anchor` (a verbatim 10-30 character excerpt from the source below, including punctuation, unique within the entire source window; each episode covers everything after the previous `end_anchor` through the end of this `end_anchor`).
{{ variant("text/episode_plan/author_division_rule", source_kind) }}
{{ variant("text/episode_plan/outline_rule", content_mode) }}
- Order episodes sequentially with strictly increasing `end_anchor` positions (contiguous, non-overlapping, no gaps).
{% if window_is_final %}
- This window includes the end of the entire source: plan through the ending and set the final episode's `end_anchor` at the very end without leaving a tail.
{% else %}
- This window is only a slice of the full source: do not force an incomplete trailing arc into an episode; leave it for the next batch.
{% endif %}
- If no complete dramatic breakpoint exists in this window, return an empty `episodes` list rather than forcing a cut.
- Output strictly valid JSON matching the schema and nothing else.
{% if failure %}

# Previous Output Failed Validation — Fix Specifically and Re-output
{{ partial("text/episode_plan/lists/failure") }}
{% endif %}

{{ variant("text/episode_plan/source_heading", source_kind) }}
---
{{ window }}
---
