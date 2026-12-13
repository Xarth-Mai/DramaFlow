# Character First-Appearance Lower-Third Overlays

Use this reference when placing `character_intro` overlays on a short-drama edit timeline via `edit_timeline` (`insert_overlay`, `set_overlay`, `delete_overlay`). Character intro overlays are a post-production timeline text layer—never bake them into H3 video prompts and never mix them into dialogue subtitles.

## Selection & Timing Rules

- **Who gets introduced**: introduce narratively important characters on their **first formal on-screen appearance** with their name (`title`) and concise current role or relationship (`subtitle`).
- **Source-backed facts only**: every name and role must come from the source novel, formal script, or confirmed character sheet. Never spoil secret identities or future plot reveals before the story establishes them.
- **On-screen presence required**: never trigger an intro overlay when a character is only heard off-screen or in voice-over.
- **Once per series by default**: reuse the character's canonical base identity across costume derivatives, age shifts, or makeup variants (`character` always uses the base character name). A second introduction is allowed only when a hidden identity is formally revealed on screen.
- **Skip extras**: omit unnamed passersby, crowd extras, and one-off background figures.
- **Check prior delivered timelines first**: inspect previously delivered episode timelines to avoid re-introducing characters who already had a formal intro in earlier episodes.
- **Stagger group entrances**: when multiple important characters enter in the same shot, stagger overlays cleanly or wait for each character's readable close-up/medium beat so lower-thirds never collide.

## Placement & Layout

- **Clip-bound timing**: bind each overlay to its `clip` ID and `source_start` (seconds within that clip's source video), with default `duration: 2.5` seconds (adjust between `2.0–3.5`s for reading length and shot duration). Because overlays are clip-bound, moving a clip moves its overlay automatically and trimming recalculates its visible window.
- **Safe positioning**: choose `lower_left` or `lower_right` opposite the character's main framing weight so the card stays clear of faces, story-critical props, and bottom dialogue subtitles.
- **Export parity**: overlays appear in Web preview, burn into MP4 final cuts via dedicated ASS Lower-Third styles (independent of dialogue subtitles; `burn_subtitles=false` keeps clean video unless `burn_overlays=true` is explicitly requested), and export as a dedicated editable text track (`人物介绍`) in Jianying drafts.
