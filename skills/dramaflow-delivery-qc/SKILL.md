---
name: dramaflow-delivery-qc
description: Mandatory DramaFlow footage review, seam boundary inspection, FunASR forced-aligned subtitle verification, full decode audit, and prompt review checklist. Load before accepting footage, cutting, repairing, or delivering any episode final cut.
---

# DramaFlow Footage Review & Delivery QC Standard

This skill is **mandatory** before formal episode delivery. It defines visual, continuity, forced-aligned subtitle, audio mix, and technical decode acceptance gates. Burned-subtitle final cuts must not ship until every spoken unit passes FunASR `fa-zh` forced alignment (`render_final_cut` blocks unaligned units on the server).

- Deep footage review criteria (causality, stillness drift, defects, report format): [references/footage-review-criteria.md](references/footage-review-criteria.md).
- Character first-appearance Lower-Third overlay rules: [references/character-intro.md](references/character-intro.md).
- Director/software boundaries, review sheets, and sound-source tags: [references/production-delivery.md](references/production-delivery.md).
- Word prompt review template: [references/prompt-review-template.docx](references/prompt-review-template.docx).

Before selecting ranges or correcting picture, consult [editing and finishing](references/editing-and-finishing.md). Revisit it when the selected version or cut changes

## Mandatory Acceptance Loop

1. **Blind watch first, then compare against script**: when running `inspect_video_units`, describe what the footage actually communicates first, then verify against the formal script, shot numbers, verbatim lines, and approved asset sheets. Immediately reject split-grid collages, picture-in-picture, multi-head/face drift, or unauthorized text/watermarks.
2. **Inspect seam boundaries**: for adjacent units with action handoffs, posture transitions, wardrobe changes, or prop transfers, call `inspect_video_units(unit_ids=[...], boundary_frames=true)` in playback order to compare outgoing tail frames against incoming head frames; use `at_seconds` for targeted spot checks on suspected lip-sync or cut issues.
3. **Verify forced-aligned subtitles, vocal audio, BGM mix, and character intros**:
   - Final cuts require recorded FunASR `fa-zh` forced-aligned timestamps (`timing == "recorded"` and `alignment_needs_check == false`). If any unit flags `alignment_needs_check` or drifts from actual speech, inspect the audio and realign or repair the unit—never treat mechanical estimates as accepted alignment.
   - Check every line for clipped final syllables, voice bleed across speakers, foreground/background vocal hierarchy clarity, and silent on-screen actors keeping closed lips.
   - Verify narrative BGM spotting, hit-point alignment, dialogue ducking recovery, intact BGM tails, and attribution compliance (`dramaflow-bgm-scoring`).
   - Verify first-appearance `character_intro` overlays (`references/character-intro.md`): no spoilers, no re-introductions for costume derivatives, no face/subtitle collision, and zero `overlay_clip_missing` / `overlay_out_of_clip` / `overlay_missing_glyphs` issues.
4. **Full technical decode audit**: run the decode audit script before delivery:
   `python3 .agents/skills/dramaflow-delivery-qc/scripts/audit_media.py "$(command -v ffprobe)" "$(command -v ffmpeg)" <qc-input.json>`
   Verify decode integrity, resolution, frame rate, audio streams, and duration tolerance for all selected versions and the exported final cut.
5. **Minimal targeted repair**: fix clean seam trims on the timeline when full narrative is preserved; route source defects (acting, speech, lip-sync, continuity, artifacts) to the earliest faulty stage for targeted repair and re-check adjacent seams. Any cut with unresolved plot, speech, or alignment defects must be labeled a review cut, never a formal deliverable.
