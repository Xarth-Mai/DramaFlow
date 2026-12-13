# Short-drama BGM scoring

Use ArcReel's native shared BGM library and timeline BGM track. Score by **story beat**, not by individual shot or video unit, and never regenerate video just to fix music.

## 1. Plan before placing

Read the formal script, director's notes, and actual assembled timeline (`get_timeline(view="detail")`). Note:
- Story beats, emotional shifts, climax, twist, and episode-ending hook.
- Dialogue-dense spans versus quiet or action beats.
- Existing project tracks (`get_timeline(view="bgm")`) so recurring series themes (protagonist, family/warmth, villain/suspense, reversal, cliffhanger) stay consistent across episodes.

## 2. Select and register cues

1. Check `get_timeline(view="bgm")` first to reuse established themes for the same series.
2. When a new cue is needed, call `browse_shared_bgm` with `category` (`suspense`, `reversal`, `sadness`, `warmth`, `comedy`, `romance`, `guofeng_pastoral`, `epic_action`, `calm_narrative`, `cliffhanger`), `mood`, `intensity_min`/`intensity_max`, `query`, `target_duration_seconds`, and `dialogue_heavy`. Pass `jianying_required: true` when a Jianying draft will be delivered. Results are ranked deterministically by fit.
3. Read `description`, `suitable_scenes`, `recommended_usage`, `segments`, and `key_transitions` to pick the exact `source_in`/`source_out` window and back-calculate `start` so musical swells or drops hit the exact dramatic turn (Hit Point).
4. Register selected tracks once via `register_shared_bgm(shared_ids=[...])` (verified by SHA-256 digest and commercial license; idempotent under concurrent calls) and use the returned project `bgm_id` in `edit_timeline`.

## 3. Spotting, Leitmotif, Phrasing & Counterpoint

- **Cross-shot continuity & Musical Phrasing:** Let one cue span a full narrative movement so cuts feel continuous. Switch or fade out at musical phrase boundaries rather than chopping mid-melody.
- **Leitmotif consistency:** Reuse established protagonist, relationship, villain, and reversal tracks across episodes via `get_timeline(view="bgm")` (which exposes each registered track's full semantic profile).
- **Hit Point alignment:** Align `key_transitions` to story reveals or reversals by computing `start = reveal_time - (transition_time - source_in)`.
- **Counterpoint & Deliberate Silence:** Use purposeful tonal contrast when irony or hidden danger strengthens the scene, and leave deliberate silence before a shock, during heavy grief, or on a sharp comedic beat.
- **Spotting patterns:**
  - *Foreshadowing:* Enter quietly 1–2s before a reveal or shift.
  - *Escalation:* Use a track's building segment (`segments` / `key_transitions`) or step up volume slightly as tension rises.
  - *Identity reveal / Twist / Reversal:* Land a `key_transitions` accent directly on the reveal line or reaction frame.
  - *Family & Grief:* Hold melodic continuity across reactions; avoid frequent cue switches.
  - *Comedy:* Use light pizzicato/woodwind cues at low volume; cut cleanly before a punchline or awkward beat.
  - *Cliffhanger:* Use a `cliffhanger` cue building into the final hook, or cut abruptly on the last beat.

## 4. Mixing, Speech-Window Ducking & Legacy Audio

All registered BGM tracks are loudness-normalized to −16 LUFS. During final-cut MP4 rendering, when FunASR `fa-zh` recorded speech windows exist, BGM ducks smoothly before speech onset and recovers cleanly afterward without truncating BGM tails; when alignment is unavailable, rendering falls back to 250–3200 Hz speech-band sidechain compression (padded to full timeline length) and −1.8 dBFS limiting. Actual attenuation and final True Peak depend on program signal and must be verified on the exported file. Set `volume` and fades on each `insert_bgm` / `set_bgm` clip so web preview, final cut, and Jianying draft share a consistent base mix (dynamic ducking applies to final-cut MP4 rendering):
- **Priority:** Dialogue & inner voice > key story SFX > BGM > non-essential ambience.
- **Reference clip `volume`:** `0.40–0.50` for normal story beats with dialogue; `0.55–0.70` for non-dialogue narrative, emotional climaxes, or cliffhanger hooks; `0.30–0.38` for very quiet or whisper-heavy dialogue. Never lower dialogue volume to accommodate BGM.
- **Fades:** `0.3–1.0` seconds (`fade_in` / `fade_out`) on nonoverlapping ranges.
- **Legacy video with baked-in music:** Never mute a source clip that contains dialogue. Shorten, relocate, or omit the timeline BGM over that span to avoid two-track music clash.

## 5. Review and repair

After rendering, inspect both technical metrics (audio/video integrity, loudness near −16 LUFS, true peak ≤ −1 dBTP, no unintended overlap or long silence) and narrative fit (mood alignment, dialogue clarity, natural entries/exits, cross-episode consistency). Fix music issues directly via `edit_timeline` (`set_bgm` / `delete_bgm` / `insert_bgm`) and re-render.

## Spot against the selected take

Listen once with score muted. Mark where the viewer first learns the truth, where a character learns it and where a phrase can release. Decide whose knowledge the cue follows. An early motif can foreshadow danger but may spoil a restricted view. For a surprise, try withholding the cue through the decisive syllable and landing a short accent on the reaction. Avoid doubling a strong contact sound

Carry room tone across a stable location. Preserve distance and obstruction on off-screen cues. Use a brief narrowing of ambience for subjective attention only if the return to the room is clear. Compare the same phrase with and without score at matched speech level. If a consonant, breath or necessary footstep disappears, move the cue, thin the arrangement or lower it. Check the rendered return after the line and the final tail
