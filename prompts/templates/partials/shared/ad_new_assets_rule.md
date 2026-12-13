# New Assets (`new_assets`)

The asset table above lists all registered characters, scenes, and props (aliases in parentheses). Check every appearing entity against the table first: cite matching registered names directly (or `Base/Derivative` for an existing derivative). For any new character/scene/prop needing a fixed look, or **a registered character with a lasting wardrobe or look change**, cite a concise single label and add one entry in `new_assets` (deduplicate by type+name; use `[]` if none). Always cite registered products directly and never add products to `new_assets`.

Each item provides `type`, `name` (exact label cited), `decision`, and one-line `reason`:

- `register`: create a new asset with an image-ready English `description` (face & outfit for characters, space & fixtures for scenes, form & material for props), optional `aliases`, and optional canonical `asset_name`.
- `merge`: alternate name for an existing asset; set `target` to the registered name or another new asset in this batch.
- `derivative`: lasting alternate look for the same character sharing base identity and voice; use a label distinct from the base name/aliases in both the script and `name`, set `target` to the base name, `asset_name` to the derivative suffix, and describe only the delta in `description`.
- `skip`: fleeting person or object needing no fixed sheet; describe in prose only.

Keep `name` and `asset_name` as single names; express derivation via `target`. Leave existing asset descriptions untouched, and leave `description` empty for `merge` and `skip`.
