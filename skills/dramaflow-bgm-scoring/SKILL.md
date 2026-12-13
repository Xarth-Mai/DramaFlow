---
name: dramaflow-bgm-scoring
description: Mandatory DramaFlow shared licensed BGM catalog selection, dramatic spotting, speech-band sidechain ducking mix baseline, and timeline BGM quality audit. Load before editing or rendering any short-drama final cut.
---

# DramaFlow Shared BGM & Auto-Scoring Standard

This skill is **mandatory** for short-drama editing and final-cut delivery. Unless the user explicitly requests a music-free cut, never skip scoring or render a bare mechanical timeline (`render_final_cut` blocks drama timelines without BGM on the server). Full spotting patterns, categories, and mix parameters: [references/bgm-scoring.md](references/bgm-scoring.md).

## Mandatory Execution Steps

1. **Read script and timeline first**: load the episode script and current timeline (`get_timeline(view="detail")`), then inspect existing project BGM (`get_timeline(view="bgm")`) to keep protagonist, suspense, reversal, and warmth leitmotifs consistent across episodes.
2. **Search the cleared shared library**: call `browse_shared_bgm` filtering by `category` (`suspense`, `reversal`, `sadness`, `warmth`, `comedy`, `romance`, `guofeng_pastoral`, `epic_action`, `calm_narrative`, `cliffhanger`), `mood`, `intensity_min`/`intensity_max`, and `query`; pass `jianying_required: true` when exporting Jianying drafts. Never include tracks with unverified source or commercial license.
3. **Register idempotently via hardlink**: call `register_shared_bgm(shared_ids=[...])` to register selected tracks into the project and place the returned `bgm_id` clips via `edit_timeline`.
4. **Spot by dramatic beats with deliberate silence**: carry one cue across cuts for a complete dramatic beat and change tracks only on clear turns; leave deliberate silence before a shock, during heavy grief, or on sharp comedic beats. If legacy footage already has baked-in music, never mute dialogue clips—shorten or avoid timeline BGM over that span instead.
5. **Mix baseline and audio audit**:
   - Catalog tracks are loudness-normalized to −16 LUFS; final-cut rendering automatically applies 250–3200 Hz speech-band sidechain ducking (6–8 dB attenuation during speech) and −1.8 dBFS limiting (keeping True Peak ≤ −1 dBTP).
   - Set clip `volume` to `0.40–0.50` under normal dialogue/voice-over, `0.55–0.70` on speechless climaxes or hooks, and `0.30–0.38` under whispers, with `0.3–1.0`s fades and zero unintended same-track overlap.
   - Audit exported audio for stream integrity, loudness, True Peak, unexpected silence, and musical fit; adjust via `edit_timeline` and re-render if needed.
