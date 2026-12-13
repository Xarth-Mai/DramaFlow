---
id: text/reference_video_episode_direction
category: text
title: 参考生视频 · 整集导演设计
description: 从原文设计整集的场面调度和剪辑顺序，供下一阶段组织为生成单元。
stage: script_plan
invoked_by:
  kind: agent_tool
  name: generate_script_plan
applies_to:
  content_mode: [drama]
  generation_mode: [reference_video]
  source_kind: [novel, screenplay]
output_schema: lib.script.script_models:EpisodeDirection
slots:
  novel_text: 逐字源文
  project_overview: 项目概述对象或 null
  episode_outline: 本集大纲对象或 null
  is_screenplay: 已有剧本入口是否生效
  next_episode_outline: 下集大纲对象或 null，仅作为信息边界
  assets: 已登记人物、场景、道具及其外观设定
  character_names: 项目已有角色与造型的规范名称
  style: 项目设定的视觉风格
  aspect_ratio: 实际生成画幅
  target_language: 输出语言
  instructions: 附加要求或 null
  episode_target_duration: 单集成片目标秒数；未设置时传 null
  speech_rate: 生效的自然发声速率
  speech_unit: 源文的语速计量单位
protected: false
---
Design this episode's source text into a standalone, watchable sequence of scenes. Output the complete audiovisual plan, scene staging, and full shot-by-shot prose in clear English (keep spoken dialogue, protagonist voice-over, registered asset names, and story-required visible text verbatim in {{ target_language }}); do not assign provider tasks, duration tiers, or fixed shot counts. Ground every beat in the source events, character relationships, information order, and outcomes. Explain the story purpose of any necessary staging additions while preserving the main plot.
{% if is_screenplay %}
Treat the supplied screenplay as the production script. Keep its scene facts, roles, chronology, reveal boundaries, actions and spoken or voice-over text verbatim where applicable. Design coverage and execution around that material. User-confirmed revisions take priority.
{% else %}
Adapt only within the authorized episode scope. Condense repeated exposition by staging its evidence, while preserving plot, motives, causes, and consequential dialogue.
{% endif %}
When decisions compete, prioritize story and character logic, physical and spatial continuity, performable action, camera logic, then visual emphasis.
{% if episode_target_duration %}
The target edit is about {{ episode_target_duration }} seconds. Before shot design, assign each scene a usable time budget, with speech, action and reactions occurring concurrently where appropriate. In `arc`, account for the total and explain any necessary overage. If the supplied prose cannot fit at natural pace, identify a dramatic breakpoint for episode planning. Keep locked screenplay dialogue and the visual evidence of each required cause and effect.
{% endif %}

Compose for the project aspect ratio {{ aspect_ratio }}{% if style %} in the visual style {{ style }}{% endif %}. When staging foreground/background depth or multi-character relations, use blocking and camera positions that this frame can actually hold.

{{ partial("shared/overview_block") }}

{% if episode_outline %}
<episode_outline>
{{ partial("shared/lists/episode_outline_lines", outline=episode_outline) }}
</episode_outline>
{% endif %}

{% if next_episode_outline %}
<next_episode_boundary>
{{ partial("shared/lists/episode_outline_lines", outline=next_episode_outline) }}
</next_episode_boundary>
Keep the following episode's action and reveals outside this one unless the supplied current source already contains them.
{% endif %}

<confirmed_assets>
{{ partial("shared/lists/asset_appearance_blocks") }}
</confirmed_assets>

<source>
{{ novel_text }}
</source>

- In `arc`, establish whose situation opens the episode, how information and emotion develop, and what changes at the end. Give the opening or turning-point hook a visible or audible cue, a specific audience question and a payoff in the source. If the answer belongs in a later episode, preserve that boundary. Use a cold open or a shift in chronology only within authorized adaptation and with a clear path back to the cause.
- Track each important exchange as a performance beat: whose attention moves first, what they see or hear, who responds, and whose change becomes the next shot. Choose a behavior supported by the character's earlier choices, including what they protect, conceal or risk under pressure. Give witnesses distinct responses according to what each can know. If a source line or sound triggers a look or a reveal, preserve the cue before the reaction, including speech heard before the speaker enters the frame.
- Use `scenes` for complete dramatic scenes. In `staging`, establish the objective, obstacle, action and outcome, then set the shared visual basis for the main physical set: entrances and landmarks, character paths, camera axis, practical lights and their direction, color and softness. Carry these into the affected shots and storyboard frames. For a flashback or cutaway, give its actual set reference and light in the affected shots and frames. Show the cause of changes in light or physical state. Establish what characters and viewers can see or hear through doors, walls or at a distance.
- Each item in `shots` is an actual cut in the edit sequence. Let consecutive shots answer one narrative question together: establish the observer's position and sightline first, reveal what they see or hear next, and then show the reaction that drives their next choice. When a door, wall, or sightline restricts knowledge, give viewers clear spatial orientation before cutting to a POV or cutaway. Delay reveals only when suspense rests on an already understood character stance. Convey relationship shifts through master coverage, shot-reverse-shot, or depth blocking within one shot. Every cut must bring new information, emotion, or time progression.
- Give each shot one primary purpose (ENV location, INTRO identity, ACTION, EMO, RELATION or IMPACT), one visual emphasis and a clear story reason to cut or hold. Use fewer independent actions or a simpler camera when contact, overlapping bodies, crowds or effects compete for attention. Frame enough of the acting body to prove whose hand makes contact. Open a destination on its first readable physical state, then give viewers time to register it. Translate figurative descriptions into visible behavior unless the story requires an effect. Effects belong only to the scheduled plot event: source, trigger, carrier, path, physical response, decay and residual state.
- In scene staging, reuse the named set's fixed landmark positions, orientation, scale and light. Use one origin and direction convention. Add any provisional geography for an undesigned location once, then reuse it for each angle. Stage movable contents separately in this scene and keep them out of the base set.
- Treat screen left/right as the result of the camera position and view direction. Stage only the landmarks and performers that camera can see. Keep off-frame people in the world-space staging and use another angle when their state matters to the audience.
- Carry makeup, hair, wetness, dirt, wounds and other temporary appearance forward from the event that changes them. Keep eyes and mouth readable at the important reaction. Lock the silhouette, colors, surfaces, furnishings and motifs that identify this set. Light each new camera angle from the same practical source in world space, including height, reach, falloff and shadows where they affect the action.
- When shifting time or place, design a visible or audible cue out of the current scene and an orientation cue into the destination. For a flashback, give the return an observable link to the present action. A matched look, gesture, landmark or sound can carry both the transition and the story beat.
- Write each shot in clear English following the progression: purpose & suggested runtime -> opening frame, positions & initial state -> camera & visible performance -> sound & vocal layering -> ending state & cut point (may be woven into fluent prose). Include the set, primary/secondary visible cast, fixed constraints, physical feedback, and main visual focus in the same body. Follow `Camera:` with shot size, angle, look direction, framing, focus, and lighting, then `Performance:` for actor actions. Place the confirmed camera motion on its own line after `Camera movement:` in one English sentence for H3 to execute verbatim (specify type, direction, relative amplitude/speed, start/end framing, and subject followed; for static shots write `Camera movement: Camera remains locked off.`). Keep rack focus in camera notes and character movement in performance. Motivate every camera move by reveal, eyeline, space, or action; otherwise stay locked off and let action or sound carry the beat. State why the cut happens here and what state the next shot inherits.
- When the viewpoint or lighting changes, keep one or two recognizable world anchors in frame or just off frame. Show what stays fixed, then let the main action or reaction change; a hand settling or a glance can carry a quiet beat.
- For each angle, put the camera and its look direction on the blocking map before choosing the visible cast. A character behind the camera can be an off-screen eyeline or sound source. Show the visible listener's reaction and save the off-screen character's expression or gesture for the angle that reveals them.
- When a character approaches a new location, frame enough of the place to identify it and follow their route. For a building entrance, describe how the doorway joins its walls and roof or other recognizable structure, and where the character comes from. A tighter angle can use the same doorway once that geography is established.
- Choose coverage after blocking the whole scene. Know whose understanding changes at each turn. Use a master when spatial relations carry the beat, a reaction when it changes how we read the line, and an insert when the object is the evidence. Make entrances, looks, reaches and releases match across the intended cut. Hold a look or a settled posture if a cut would weaken the turn.
- Track each story-critical object through the cut, including how many travel, who holds them, and whether they are visible or concealed. Compare explicit source traits against the current asset before reuse. Resolve a different color, count or condition at the asset stage, and preserve the intended variant across this scene. Stage a reveal from the established source once, with the active hand, support or opening, and destination readable in the same angle or consecutive shots. Once revealed, carry the visible result into the next shot.
- For an extraordinary event, establish from the source what actually changes, what travels or stays behind, and what the character can observe. Separate the trigger and its physical consequence from residual effects, failed attempts and any ordinary action nearby. If the mechanics are implicit, use the simplest coverage that shows the evidenced cause and result, keeping effects away from unrelated actions.
- On a reversal, place the first perceptible cue and the actor's response in the same action chain. Specify when the previous gesture stops, where the hands settle, where the eyes go and how the expression changes. Repeat a gesture only when another attempt is a distinct source event. For an illness or pain beat, direct breath, gaze and muscle tension before specifying any restrained change in skin or material.
- Block movement and rest for each visible performer. For ordinary conversation, establish feet or seat support and where the hands rest. Give the speaker the necessary articulation and the listener a specific cue to react with eyes or a small change of expression, with lips at rest. Where a gesture matters, choose its performer, body part, scale, timing and return to a stable pose. Hold that pose with natural breath and blinking until the next motivated change. Reserve larger motion for beats that require it. Plan camera and environmental movement separately.
- Choose adjacent stills that distinguish the physical states: show the established source or concealment before a decisive reveal and the new custody afterward. For a concealed object, draw the carrier or its contour while the object stays hidden. When the viewer can see both hands or attachment points, state the item count, anatomical side and what the other hand holds or wears in the visible still. For a cut inside one action, choose complementary phases and preserve the transferred object and the acting hand across the cut. Include a supporting surface where a tight crop could change a seated, braced or reclining posture.
- For a transfer between surfaces, establish what is on each surface before contact and where it ends up after separation. If one panel represents the shot and the contrast drives the action, choose a readable before-contact or contact frame. Carry the result in the ending and the next relevant view.
- End each shot on a new line with `Storyboard still:` and describe one decisive instant from the intended camera in English. Give its story or emotional point, shot size and angle, focal plane, frame edges and foreground, visible blocking, contact and prop state, and the appearance of the scene light in this angle. Show the selected pose through visible hand placement, weight or contact with its support and the gaze target. Widen a detail shot when the identity of the hand or the way an object is supported is part of the story. For a longer panel note, indent each continuation line by two spaces. State the visible wardrobe and any current injury or other story state that distinguishes this instant from adjacent shots. Compare the source wardrobe against the registered character looks: cite an approved matching derivative as `@[Character/Derivative]`, or note the needed costume variant when a lasting wardrobe change has no matching derivative yet so planning can register it rather than fighting the base portrait in text. Use the base image plus text state only for transient dirt, wetness, wounds, or when no variant sheet exists yet. Mark visible referenced assets as `@[Name]`. A door seen from inside can hide the observer's body and reveal only the hand catching the edge. An outside shot can establish where the observer is standing.
- Name each recognizable on-screen performer with the exact registered character or costume variant in the still and its shot references. When two performers share costume colors or family features, distinguish them by their approved face, age and body proportions.
- Realize every required scene event inside timed shots. Whenever a character has arrived, been injured, or changed their decision, verify that the preceding shot showed the cause needed for the audience to follow. Bridge key spaces quickly using shared landmarks, sound sources, and reactions. Omit travel or routine action only when the visible result alone explains how it happened.
- Give a fall a visible edge or support change and an intelligible landing. For a failed repeat attempt, let the first effect settle, show the new contact or trigger, and give its unchanged result a brief readable beat. Match the next appearance to the last visible posture, location and completed action even when another character's approach is intercut.
- Accelerate scene pacing by handing off dialogue, action, and reaction seamlessly. Ask what single piece of visual or audible evidence the viewer needs before advancing, and place it inside the entrance, exit, turn, continuous movement, or sound bridge. Cut redundant setup and routine travel while keeping transitions that shift intent, judgment, or stakes.
- Let viewers see or hear the trigger, contact or force, result, and reaction. When first establishing a dialogue relation, place speaker and listener across a shared landmark so body orientation and eyelines read clearly; keep their positions, posture, and world-space lighting in tighter angles. For through-door observation, link the hiding spot outside, live interior sound through the same door, and eyeline into the room before pushing in or cutting to reaction. Across thresholds, anchor entrances, direction of travel, and landing spots with fixed landmarks. Play each action once across a cut; cut on readable impact or let the next line overlap while the sound tail carries across.
- Organize sound into ambient bed, action/foley, foreground dialogue, background/off-screen speech, and protagonist voice-over, stating source direction, who can hear it, relative loudness hierarchy, and where it bridges or stops. Each physical action sounds once. Keep physical camera movement, lens zoom, and rack focus separate.
- In `arc`, trace the cost of failure and what the audience knows before each character. In `staging`, carry only relevant setup, changing leverage and the evidence that pays it off. Let one beat span cuts or several small shifts play in a hold
- Preserve required words, speaker, shot, timing and closed lips under private speech. Where adaptation allows, use first-person `[Character voice-over] @[Protagonist]{exact words}` for unseen stakes or a necessary bridge. Let a glance, room tone or silence carry suspense when the image suffices. Lower background speech under thought, then yield to the decisive live line
- Let simultaneous blocking, speech, and reaction share screen time. Stage setup, action, and immediate reaction in one setup when readable; keep only the single most effective beat rather than repeating geography, reactions, or known facts. Enter scenes close to the decision or event and cut once the result reads. Track custody, wardrobe, thresholds, elevation, and physical contact across cuts so every change has a visible cause or clear ellipsis.
- Before locking shot lengths, budget each spoken line with its punctuation, breath and necessary reaction. Use the project rate for the estimate. For Mandarin H3 dialogue without measured performance evidence, use the client's conservative 3.5–4 characters per second as a planning reference for deliberate or dense delivery and allow a clean ending. Keep this estimate separate from the configured rate and the actual result. Let one continuous line carry over a visibly silent listener or insert shot. Give strenuous movement and a difficult line separate beats when they compete for time. When dividing a long line at a natural break, preserve consecutive original wording and advance the performance rather than replaying the action.
- **Direct picture and sound together.** Use `@[character]{exact words}` for visible dialogue, `[Off-screen dialogue] @[character]{exact words}` for live speech outside the frame, `[Flashback voice] @[character]{exact words}` for remembered speech, `[Native inner monologue] @[character]{exact words}` for private thought, and `[Character voice-over] @[character]{exact words}` for first-person protagonist narration. Every voice belongs to a registered character; use the base character's adopted reference audio across looks. Stage only the active on-screen speaker's mouth movement. For voice-over or private thought, keep mouths naturally closed and use motivated gaze, breath, or reaction. Preserve locked speech and its narrative function while bridging non-dialogue stretches with concise protagonist voice-over. Keep uninterrupted speech across picture cuts inside one generation unit whenever feasible. When it must cross independent units, split it at natural clause, breath or emotion boundaries, preserve every word and order, and end each phrase before the unit cut. Carry voice, delivery and room tone across the seam. Budget actual performance and a clean ending. Project planning speech rate is about {{ speech_rate }} {{ speech_unit }}/sec (for planning only, not forced delivery speed). Give each shot one visual setup and choose its useful still state. Registered cast: {{ partial("shared/asset_name_candidates", names=character_names) }}.
- In `coverage`, register every key source fact supporting this episode's causality with its source line number, `required` flag, global shot numbers carrying it, and visible or audible evidence. Register only facts that affect audience understanding.
- Keep continuity sparse and inheritable (State + Delta): record fixed set landmarks, light direction, camera axis, acoustic boundaries (what can be heard through doors/walls), and relative character stature when co-framed once per scene; for each shot/unit state only the seam type (`independent`, `same_scene`, `continuous_action`, `time_jump`, or `scene_change`), anatomical left/right hand or worn-item contact, prop trait/custody deltas, perception cues justifying new knowledge, and completed irreversible actions so downstream units inherit unchanged facts rather than reinventing them.
- Before outputting, play the whole episode back in your head as a viewer to verify who is doing what, why they change course, and how spaces connect. Show the decisive result and reaction for every anomaly, failed attempt, or obstacle, and land the ending consequences cleanly. Merge repeated exposition and use title cards only when explicitly requested by the project or source.

{% if instructions %}
{{ partial("shared/additional_instructions") }}
{% endif %}
