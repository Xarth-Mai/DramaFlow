---
name: dramaflow-h3-production
description: Direct H3 multi-shot reference video, sparse keyframes, character voices and targeted retakes
---

# H3 production

Use [shot and sound guidance](references/h3-production-standard.md) for complex beats and [motion and previsualization](references/motion-and-previsualization.md) for difficult staging

Write natural English direction in the formal unit. Retain original dialogue, names and required visible text. One take can contain several motivated cuts. Keep ordinary dialogue, reactions and camera moves on confirmed assets and prose

For a difficult composition, contact or action result, use only useful visual references. To generate a single composition for a unit, add a line such as `[Keyframe] Low angle on @[Mei] reaching for the latch at contact`. Use submit_generation with target="storyboards", episode_id and this unit’s unit_ids after cost authorization. Check the image before video submission. The marker binds the selected unit image in the video request. Remove it when the image is no longer needed

For additional stills, use one line per reference. Put a separate line such as `[Keyframe: reach.png] Match the hand position at contact only` in the unit for an existing project keyframes/reach.png. For a dependent seam inspect the actual video near the selected cut, use extract_reference_frame(unit_id, version, at_seconds) and insert its returned marker followed by the purpose. If the source changes, check the new cut and reselect. Prism references guide appearance and action without fixing exact endpoints

Keep existing grid_storyboard=true projects on their original full-board path unless a mode change is explicitly agreed. Review the board against the scene before use. For new projects preview actual attachment numbers, speaker bindings, duration and request limits before authorized submission

## 1. Short-Drama Character Voice Strategy

- **Native vocal audio first**: drama reference-video projects enable native video audio by default and bind `reference_audio` per character. All dialogue, inner monologue, and protagonist voice-over are performed natively by the video model rather than routed to a separate TTS narration track.
- **Character voice samples as formal assets**: prepare each speaking character's reference audio before video generation by calling `generate_character_voice_sample` with a clear voice `description` and short audition `text` (generating a clean 2–10s solo sample via the voice-design model), then confirm and bind it.
- **Voice consistency, speech timing, and vocal layering**:
  - Reuse each character's confirmed base `reference_audio` across all units, costume derivatives, and episodes.
  - Attribute private thoughts with `[Native inner monologue] @[Character]{exact words}` and first-person protagonist narration with `[Character voice-over] @[Protagonist]{exact words}`, keeping the on-screen character's lips naturally closed; never substitute unattributed generic narration.
  - Keep `[Spoken dialogue]`, `[Native inner monologue]`, `[Off-screen dialogue]`, `[Flashback voice]`, and `[Character voice-over]` distinct.
  - **Dynamic vocal layering**: follow the approved speech windows, including intentional pauses. When voices overlap, specify foreground and background in English, duck distant speech under close thought and yield to intelligible live dialogue before its key word. Never invent filler
  - Respect H3 request limits (max 3 reference audio clips, max 15s total reference audio); split units at natural narrative boundaries if exceeded.
