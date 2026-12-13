# Short-drama BGM scoring

Use ArcReel's native shared BGM library and timeline BGM track. Score by **story beat**, not by individual shot or video unit, and never regenerate video just to fix music.

## 1. Plan before placing

Read the formal script, director's notes, and actual assembled timeline (`get_timeline(view="detail")`). Note:
- Story beats, emotional shifts, climax, twist, and episode-ending hook.
- Dialogue-dense spans versus quiet or action beats.
- Existing project tracks (`get_timeline(view="bgm")`) so recurring series themes (protagonist, family/warmth, villain/suspense, reversal, cliffhanger) stay consistent across episodes.

## 2. Select and register cues

1. Check `get_timeline(view="bgm")` first to reuse established themes for the same series.
2. When a new cue is needed, call `browse_shared_bgm` with `category` (`suspense`, `reversal`, `sadness`, `warmth`, `comedy`, `romance`, `guofeng_pastoral`, `epic_action`, `calm_narrative`, `cliffhanger`), `mood`, `intensity_min`/`intensity_max`, or `query`. Pass `jianying_required: true` when a Jianying draft will be delivered.
3. Read `description`, `suitable_scenes`, `recommended_usage`, and `segments` to pick the exact `source_in`/`source_out` window that matches the beat's energy.
4. Register selected tracks once via `register_shared_bgm(shared_ids=[...])` (idempotent; reuses existing project registrations without duplicating files) and use the returned project `bgm_id` in `edit_timeline`.

## 3. Spotting and timing

- **Cross-shot continuity:** Let one cue span multiple shots within a beat so cuts feel continuous. Switch cues only for a clear narrative turn.
- **Do not wall-to-wall score:** Leave deliberate silence (留白) before a shock, during heavy grief, or on a sharp comedic beat.
- **Spotting patterns:**
  - *Foreshadowing:* Enter quietly 1–2s before a reveal or shift.
  - *Escalation:* Use a track's building segment (`segments` / `key_transitions`) or step up volume slightly as tension rises.
  - *Twist / reversal:* Land the cue entry or energy lift on the reveal line or reaction frame.
  - *Comedy:* Use light pizzicato/woodwind cues at low volume; cut cleanly before a punchline or awkward beat.
  - *Cliffhanger:* Use a `cliffhanger` cue building into the final hook, or cut abruptly on the last beat.

## 4. Mixing and legacy audio

All registered BGM tracks are loudness-normalized to −16 LUFS, and final-cut rendering applies speech-band sidechain ducking and a −1 dBFS limiter automatically. Set `volume` and fades on each `insert_bgm` / `set_bgm` clip so online preview, final cut, and Jianying draft all share a solid base mix:
- **Priority:** Dialogue & inner voice > key story SFX > BGM & ambient bed.
- **Reference clip `volume`:** `0.40–0.50` for normal story beats with dialogue (present and driving in pauses; speech-band sidechain automatically ducks ~6–8 dB while characters speak); `0.55–0.70` for non-dialogue narrative, emotional climaxes, or cliffhanger hooks; `0.30–0.38` for very quiet or whisper-heavy dialogue.
- **Fades:** `0.3–1.0` seconds (`fade_in` / `fade_out`) on nonoverlapping ranges.
- **Legacy video with baked-in music:** Never mute a source clip that contains dialogue. Shorten, relocate, or omit the timeline BGM over that span to avoid two-track music clash.

## 5. Review and repair

After rendering, inspect both technical metrics (audio/video integrity, loudness near −16 LUFS, true peak ≤ −1 dBTP, no unintended overlap or long silence) and narrative fit (mood alignment, dialogue clarity, natural entries/exits, cross-episode consistency). Fix music issues directly via `edit_timeline` (`set_bgm` / `delete_bgm` / `insert_bgm`) and re-render.
