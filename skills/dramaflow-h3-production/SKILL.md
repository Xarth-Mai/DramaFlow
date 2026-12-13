---
name: dramaflow-h3-production
description: Mandatory DramaFlow H3 REF2VA multi-shot video execution standard, segment storyboard planning and review, character voice design, dynamic vocal layering, and pre-submission checklist. Load before storyboarding, voice sample creation, or H3 video generation on drama reference-video projects.
---

# DramaFlow H3 Multi-Shot & Character Voice Production Standard

This skill is **mandatory** for short-drama `reference_video` + `grid_storyboard` production. Full prompt syntax, playable per-shot beats, and Mandarin speech-rate planning references: [references/h3-production-standard.md](references/h3-production-standard.md).

## 1. Short-Drama Character Voice Strategy

- **Native vocal audio first**: drama reference-video projects enable native video audio by default and bind `reference_audio` per character. All dialogue, inner monologue, and protagonist voice-over are performed natively by the video model rather than routed to a separate TTS narration track.
- **Character voice samples as formal assets**: prepare each speaking character's reference audio before video generation by calling `generate_character_voice_sample` with a clear voice `description` and short audition `text` (generating a clean 2–10s solo sample via the voice-design model), then confirm and bind it.
- **Voice consistency, speech timing, and vocal layering**:
  - Reuse each character's confirmed base `reference_audio` across all units, costume derivatives, and episodes.
  - Attribute private thoughts with `[Native inner monologue] At MM:SS.mmm, @[Character]{exact words}` and first-person protagonist narration with `[Character voice-over] At MM:SS.mmm, @[Protagonist]{exact words}`, keeping the on-screen character's lips naturally closed; never substitute unattributed generic narration.
  - Keep `[Spoken dialogue]`, `[Native inner monologue]`, `[Off-screen dialogue]`, `[Flashback voice]`, and `[Character voice-over]` distinct.
  - **Dynamic vocal layering**: follow the approved speech windows, including intentional pauses. When voices overlap, specify foreground and background in English, duck distant speech under close thought and yield to intelligible live dialogue before its key word. Never invent filler
  - Respect H3 request limits (max 3 reference audio clips, max 15s total reference audio); split units at natural narrative boundaries if exceeded.

## 2. Segment Storyboard Planning & Review

For contact, complex blocking or uncertain timing, use [motion and previsualization](references/motion-and-previsualization.md) before committing the sheet or take

- Draw all internal shots of a video unit on one ordered grid sheet as a reference attachment for H3; the generated video remains full-frame continuous footage.
- Each panel captures the single clearest decisive instant proving that shot's narrative purpose, reusing confirmed character looks, set landmarks, and prop states. Express behind-camera characters through on-screen eyelines or off-screen speech rather than forcing them into the panel.
- Inspect every storyboard before submitting to H3: verify face/wardrobe consistency, adjacent-shot action phase and eyeline continuity, and prop custody/count. Fix localized defects with targeted image editing (preserving currency via `edit_parent_basis` instead of redrawing the entire sheet).

## 3. H3 Prompt Authoring & Pre-Submission Audit

- **English-first prompt standard**: write all camera, framing, blocking, action, performance, continuity, and soundscape instructions in clear, idiomatic English; preserve spoken dialogue, inner monologue, protagonist voice-over, story-required visible text, and registered asset names verbatim in the source language.
- **Disable auto-generated background music by default**: unless the story explicitly requires diegetic on-screen music, instruct H3 not to generate continuous background score so post-production shared BGM mixing stays clean.
- **Mandatory pre-submission check** via `get_prompt_preview` and `preview_video_generation`:
  1. Total compiled character count ≤ 7,000 (or lower active endpoint cap), targeting ≤ ~6,500 chars for headroom.
  2. `<Subject N>`, `@ImageN`, and `@AudioN` indices map 1:1 to bound references with no unbound speakers.
  3. All reference images have short side ≥ 720px with no thumbnails or heavy compression artifacts.
  4. Shot order, `At MM:SS.mmm` timestamps, verbatim lines, and speaker attributions have no omissions, drift, or cutoff risk.
  5. Submit via `submit_video_generation` only after passing all checks; if a completed generation fails only on download, recover the result instead of paying twice.

## 4. Seam-Type Scheduling, Observed Continuity & Anti-Drift

- **Schedule by `seam_type`**: run `independent`, `same_scene`, `time_jump`, and `scene_change` units concurrently once their assets and voice samples are ready. For `continuous_action` seams, wait until the predecessor's actual exit state is inspected via `inspect_video_units(boundary_frames=True)` or `at_seconds` and recorded with `record_unit_observation`.
- **Anti-cumulative-drift & H3 Prism reference reality**: production `h3-video-prism` runs as multi-image reference (`max_reference_images=9`), not frame-exact `start_image` continuation. Keep approved base character sheets as the identity anchor (never inherit a drifted face from a prior clip), select a clean `seam_frame_s` rather than blindly trusting the raw final frame, and state the confirmed entry pose, anatomical left/right hand contact, and prop custody explicitly.
- **Storyboard semantic admission**: for complex physical transitions (e.g., prone-to-seated, grabs, transfers, falls), cover `initial`, `contact`, and `result` phases in the storyboard and verify critical prop traits (color, cap, count) before paying for H3. If a unit is regenerated, re-inspect and update `record_unit_observation` so downstream `continuous_action` dependents never inherit stale versions.
