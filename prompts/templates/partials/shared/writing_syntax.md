---
protected: true
---
Each video unit body is **free-form prose**, written line by line. Write all visual, camera, action, performance, and soundscape descriptions in clear English; keep spoken dialogue, protagonist voice-over, registered asset names, and story-required visible text verbatim in the source language.

There are only three structural tags, independent of output language, usable anywhere in the body:

1. `@[Name]` — cites a registered asset (product / character / scene / prop) visible on screen. Copy the name verbatim from the candidate list; never invent unregistered names. When a character has a **derivative** look (`Base/Derivative` in the candidate list), cite `@[Base/Derivative]` while wearing that look and `@[Base]` when back in the base look.
2. `@[Character]{exact words}` — spoken speech by that character. Put verbatim words inside `{}`; the speaker must be a registered character asset (`@[Name]{…}`, `@[Name] {…}`, and `@[Name]：{…}` are equivalent; `@[Base/Derivative]{…}` binds the base voice with the derivative look). Use tag 2 for on-screen dialogue and tag prefixes `[Off-screen dialogue]`, `[Flashback voice]`, `[Native inner monologue]`, or `[Character voice-over]` before `@[Character]{exact words}` for native drama audio.
3. Dedicated post-production speech (non-native TTS projects only): `[Inner monologue] @[Character]{exact words}` or `[Voice-over] @[Character]{exact words}`. Bind the established character whose perspective supports it; ArcReel routes this line to the post-production lane and keeps it out of the video model. Maintain closed lips in the accompanying visual action.

Place each speech tag immediately after its corresponding action (at the end of the same line or on the next line). Multiple tags may appear on one line. A character cited only in the speaker slot of a speech tag supplies voice only and does not enter the visual reference images; any `@[Name]` outside a speaker slot enters the visual references as usual.

Keep `@[]` and `{}` half-width ASCII across all languages.

Hard constraints (violations reject the entire output):

- Use `{}` strictly for speech tags: balanced, non-nested, non-empty. **Never leave stray `{` or `}` in visual descriptions.**
- Every unit must contain visual action descriptions, never speech or voice-over alone.
- Use half-width brackets and braces only (`@[]` and `{}`, never `｛｝`).
- Every `@[Name]` and every speaker must be a registered asset name from the candidate list.
- Do not redescribe static face, outfit, set dressing, or base palette already fixed by reference sheets; describe generic background extras directly in prose without `@`.

Scene references (checked per video unit):

- Every unit must cite its active scene asset via `@[Scene]` so adjacent units stay spatially anchored.
- Switch to the new `@[Scene]` whenever the location changes.
- Repeat the same `@[Scene]` in every consecutive unit taking place in that location.
- Only describe a location in prose when no matching registered scene asset exists, keeping the location wording consistent across consecutive units.

Example (one video unit body):

```
@[李明] pushes open the wooden door of @[酒馆] and steps across the threshold. @[李明]{这地方比我想的还热闹。}
He walks to the counter, sets @[长剑] flat on the wood, and taps the scabbard twice with his knuckles.
[Character voice-over] @[李明]{今晚，绝不会太平。}
```
