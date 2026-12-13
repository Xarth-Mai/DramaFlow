---
name: dramaflow-bgm-scoring
description: Mandatory DramaFlow shared licensed BGM catalog selection, dramatic spotting, speech-band sidechain ducking mix baseline, and timeline BGM quality audit. Load before editing or rendering any short-drama final cut.
---

# DramaFlow Narrative BGM Scoring & Mixing Standard

This skill is **mandatory** for short-drama editing and final-cut delivery. Unless the user explicitly requests a music-free cut, never skip scoring or render a bare mechanical timeline (`render_final_cut` enforces BGM presence and licensing on the server; `export_jianying_draft` enforces Jianying redistribution licensing). Full spotting methodology, leitmotif planning, hit-point math, and mix verification: [references/bgm-scoring.md](references/bgm-scoring.md).

## Mandatory Narrative Scoring Steps

1. **Read story, footage, and timeline together**: inspect the formal script, directing context, actual footage, aligned speech positions, and current timeline (`get_timeline(view="detail")`). Call `get_timeline(view="bgm")` first—it returns the full semantic profile (`category`, `moods`, `intensity`, `segments`, `key_transitions`, attribution) of tracks already registered in the project so you can reuse established leitmotifs across episodes instead of picking random tracks every episode.
2. **Spot by narrative arc, not by video unit**: divide the episode into dramatic movements (foreshadowing, escalation, reveal, reversal, tenderness, comedic contrast, cliffhanger). Never blanket the entire runtime mechanically and never assign one track per H3 unit.
3. **Search ranked cleared catalog**: call `browse_shared_bgm` with `category`, `mood`, `intensity_min`/`intensity_max`, `query`, `target_duration_seconds`, and `dialogue_heavy` (plus `jianying_required: true` when exporting Jianying drafts). Results are deterministically ranked by narrative/duration/dialogue fit and restricted to verified commercial tracks. Never use unverified or unattributed tracks in commercial delivery.
4. **Align internal music structure (Hit Point & Phrasing)**: inspect each track's `segments` and `key_transitions`. Back-calculate `start` so a musical swell or drop lands directly on the story reveal or reversal (for example, if a reveal occurs at `28s` and the track peaks at `12s`, start the track at `16s`). Cut at musical phrases and leave deliberate silence before shocks, heavy grief, or sharp comedic beats.
5. **Register idempotently and place via native timeline**: call `register_shared_bgm(shared_ids=[...])` (verified by SHA-256 digest and commercial license) and place clips via `edit_timeline` (`insert_bgm` / `set_bgm` / `delete_bgm`).
6. **Mix baseline and measured verification**:
   - Catalog tracks are loudness-normalized to −16 LUFS. Final-cut rendering uses FunASR `fa-zh` recorded speech windows to duck BGM smoothly before speech onset and restore after speech ends (falling back to 250–3200 Hz speech-band sidechain compression when alignment is unavailable), followed by −1.8 dBFS limiting. Actual attenuation varies with signal level; always verify final Integrated LUFS, True Peak (target ≤ −1 dBTP), and tail continuity on the exported file rather than assuming fixed dB numbers.
   - Set clip `volume` to `0.40–0.50` under normal dialogue/voice-over, `0.55–0.70` on speechless climaxes or cliffhangers, and `0.30–0.38` under whispers, with `0.3–1.0`s fades and zero unintended overlap. If legacy footage already contains baked-in music, never mute dialogue clips—shorten or avoid timeline BGM over that span.
   - Note that web preview and Jianying drafts share base volume and fades; dynamic speech-window ducking is applied during final-cut MP4 rendering.

Leave local rests uncovered on the timeline. For a wholly unscored episode, use `allow_no_bgm=true` only for an explicit user request on a supporting render interface. Missing scoring work stays pending. Existing cue licenses and files still require checks
