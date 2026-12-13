# New Assets (`new_assets`)

The asset table above lists all registered assets (aliases in parentheses). For every entity appearing in this episode, check its name, aliases, and appearance against the table first: if it matches an existing look, cite the registered name directly (or `Base/Derivative` if a matching derivative exists). For any unrecognized character/scene/prop, or **when a registered character has a lasting wardrobe, age, or form change distinct from existing looks**, cite a single temporary label in the script and add one entry in `new_assets` (deduplicate identical type+name; use `[]` if none).

Each item provides `type`, `name` (exact label cited), `decision`, and one-line `reason`. Choose one `decision`:

- `register`: create a new asset. Write an image-ready `description` in English following the Asset design rules below; list alternate names in `aliases`; set `asset_name` if a more formal canonical name is needed. Distinct people must use `register` even if they look similar to an existing character.
- `merge`: an alternate name for an existing asset. Set `target` to the registered asset name (or another new asset in this batch); once confirmed it becomes an alias.
- `derivative`: only for another lasting look of the **same** character (cross-shot/cross-episode outfit change, younger age, major makeup shift), sharing base identity and voice; keep transient dirt, wetness, or wounds in shot prose instead. Use a temporary label distinct from the base name and aliases in both the script and `name`; set `target` to the base name, `asset_name` to the derivative suffix, and write only the delta from the base look in `description`.
- `skip`: brief one-off person or object needing no fixed sheet; describe in prose only.

## Asset design

Use one canonical entity and aliases across the whole production. A character description gives the source-backed identity, relationship, age range and gender where established, plus build and posture, face and features, hair, skin and project-appropriate surface detail, garment cuts and materials, footwear, makeup and identifying accessories. Record anatomical side, habitual grip or permanent attachments when continuity depends on them. Make a variant only for a visually meaningful change; state its applicable appearance or story range and keep inherited identity on the base character. Separate lasting age, costume or makeup variants from scene-triggered wetness, wounds, dirt, damaged clothing or displaced hair. Declare what part of a transient change an audience can see and carry it forward only until the story changes it.

Design each location once. Reuse confirmed geography, or describe its boundary and scale, a fixed origin, directions, the relative position and dimensions of doors, windows, stairs, walls, routes and landmarks, and the location, direction, temperature and softness of real light sources. Record time, weather, ground, materials and palette. The set description contains fixed structures and terrain only. Stage people, animals and movable furnishings in shot or scene staging, outside the clean set. If the confirmed director plan has already established a new location, carry its geography forward into the asset description.

Register movable props that matter to the story, recognition or continuity. Trace what the shots use, including brief hand-held evidence, containers, their contents and consumables. Describe shape, material, color, gloss, scale, texture and distinctive wear. Establish count, default state and where each item belongs, including holder, location and grip when relevant. Put transitions such as opening, emptying, breaking or changing hands in the corresponding shots. Request an additional image only when the approved base and a written state cannot show the required change reliably.

Treat source facts and confirmed designs as binding. Fill only needed visual gaps with compatible design choices, distinguishing those choices from story evidence. Do not infer relationships, injuries, institutions or causes from a visual design. ArcReel supplies asset sheet layout and collects editable asset descriptions through its existing schema.

Keep `name` and `asset_name` as single names; express derivation via `target`. Leave existing asset descriptions untouched, and leave `description` empty for `merge` and `skip`.
