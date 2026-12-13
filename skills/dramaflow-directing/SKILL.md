---
name: dramaflow-directing
description: Mandatory DramaFlow short-drama directing standards covering episode directing context, motivated protagonist voice-over cadence, dynamic vocal layering, English prompt authoring, asset sheet specs, lasting character costume derivatives, and rolling production. Load before episode planning, script writing, script patching, asset sheet review, or multi-episode progression.
---

# DramaFlow Short-Drama Directing & Rolling Production Standard

This skill is **mandatory** for all DramaFlow short-drama projects. It defines directing methodology, narrative coverage, vocal cadence, asset specifications, and rolling production strategy decoupled from upstream tool contracts. Follow the corresponding native skill for platform tool invocations and risk approvals.

## 1. Whole-Episode Directing Context & Incremental Writing

- Before writing, read the episode source text, project overview, registered assets, and prior episode closing state to establish core dramatic pressure, character goals, obstacles, choices, consequences, audience perspective, and information gaps.
- Maintain a single shared creative basis across incremental `write_script` / `patch_episode_script` batches:
  - **Narrative coverage**: cover every causal event, reveal, and reversal in the source without dropping consequences; merge redundant exposition.
  - **Space and axis**: anchor every angle to approved set geography, entrances, landmarks, and practical lights; keep camera axis and screen direction consistent.
  - **Character continuity**: track on-screen/off-screen presence, posture, wardrobe, prop custody, and emotional arc; inherit exact closing states across batches and episodes.
  - **Source quotation fidelity**: preserve locked source quotations verbatim in source order with explicit speakers, listeners, and sound-source labels (on-screen dialogue, native inner monologue, off-screen speech, flashback voice, protagonist voice-over).
  - **Vocal perspective**: preserve required speech. Where adaptation permits, use concise first-person [Character voice-over] @[Protagonist]{exact words} for information, private stakes or a transition the image cannot carry. Leave room for listening, suspense and payoff. Direct foreground handoffs in English with the bound voice
  - **English prompt standard**: write all shot bodies, camera, blocking, action, performance, continuity, and soundscape instructions in clear English; keep spoken dialogue, protagonist voice-over, registered asset names, and story-required visible text verbatim in the source language.
- Detailed camera, spatial blocking, coverage, and motion rules: [references/camera-and-space.md](references/camera-and-space.md).
- Performance triggers, micro-expressions, stillness, physical handoffs, vocal layering, and effects causality: [references/performance-sound-and-effects.md](references/performance-sound-and-effects.md).

## 2. Asset Sheet Specifications & Lasting Costume Derivatives

- **Character model sheet (4-view, 16:9 seamless neutral gray)**: left ~40% is a large front head close-up (crown, ears, chin); right side shows same-scale, same-ground-line full-body front, exact 90-degree side, and back views. Clearly show the anatomical side and attachment point of any permanently worn item.
- **Lasting costume / age / form derivatives**: compare episode wardrobe against registered character sheets. For a lasting outfit change, age shift, or major makeup change, register a `derivative` asset under that base character (cite a distinct temporary label with `target` pointing to the base character) instead of fighting the base sheet in text. Distinct people must use `register` even if they look similar; keep transient dirt, wetness, or wounds in shot prose.
- **Scene set sheet (5-view, 16:9)**: left half true vertical overhead layout; right half 2x2 eye-level four-direction views from the same origin, establishing entrances, landmarks, elevation, routes, and shared practical light direction.
- **Prop sheet (7-view, seamless neutral gray)**: front, back, left, right, top, bottom, and three-quarter front views in a single stable default state showing openings, attachment points, and contact surfaces; stage state changes (opening, breaking, scattering) in storyboards.

## 3. Automated Rolling Production Strategy

- Drive execution from `get_pending_items` and real dependencies—never wait for an entire episode or batch to finish before starting ready downstream work:
  - **Advance independent units immediately**: once assets and voice samples are ready for a unit, proceed directly to storyboard, video generation, and footage review; isolate local failures to the affected unit without blocking peers.
  - **Parallel cross-episode preparation**: while the current episode waits on rendering or review, advance independent script writing, asset sheets, and voice samples for the next episode.
  - **Reuse first**: strictly reuse approved assets, storyboards, and video versions; perform targeted local repairs only for concrete defects to control retries and spend.
  - **Respect authorization boundaries**: progress automatically within user-authorized scope without pausing for routine creative choices, and never bypass cost estimates or risk approvals.

## Decisions shared across batches

- At breakdown, a reveal or a dependent seam, consult [story and continuity](references/story-and-continuity.md). Carry the changed fact, its proof and the resulting state into the affected shot
- When establishing a look, changing story time or reviewing sheets, consult [visual development and lighting](references/visual-development-and-lighting.md). Inherit approved choices elsewhere
- **Digital script supervision (State + Delta)**: before writing batch 1 (and whenever staging or continuity changes), call `save_episode_direction` to persist the unified `episodes/ep_N/direction.json` with sparse continuity facts:
  - Record `character_proportions` (relative height/build/age and optional `lineup_ref` only when frequently co-framed or in physical contact) and `scene_maps` (entrances, fixed landmarks, light source, camera axis, and acoustic boundaries such as through-door hearing).
  - Record minimal `unit_contracts` (`seam_type`: `independent | same_scene | continuous_action | time_jump | scene_change`, anatomical left/right hand & worn-item state, prop traits/custody, `perception_cues` before any new `character_knowledge`, and `completed_actions`). Inherit unchanged facts instead of restating them; only emit deltas for motivated changes.
  - Cross-episode handoff automatically prioritizes confirmed `Selected` (timeline) -> `Observed` (matching current video version) -> `Planned` state; call `audit_episode_continuity` to catch deterministic contradictions before generation.
