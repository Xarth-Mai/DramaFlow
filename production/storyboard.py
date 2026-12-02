#!/usr/bin/env python3
"""Render a printable director's board from exported ArcReel artwork."""
import argparse
import base64
import html
import json
from pathlib import Path


IMAGE_SIGNATURES = {
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".webp": ("image/webp", b"RIFF"),
}

STYLE = """
:root { color-scheme: light; font: 15px/1.5 system-ui, sans-serif; color: #171a19; }
body { background: #f2f1ec; margin: 0 auto; max-width: 76rem; padding: clamp(1rem, 4vw, 3rem); }
header, footer { border-block: 1px solid #171a19; padding: 1rem 0; }
h1 { margin: 0; font-size: clamp(1.7rem, 4vw, 3rem); line-height: 1.15; }
h2 { margin: 1.4rem 0 .65rem; font-size: 1.05rem; letter-spacing: .08em; }
h3, p, dl, figure { margin: 0; }
p, dd { white-space: pre-wrap; overflow-wrap: anywhere; }
header p { margin-top: .55rem; }
article { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); gap: 1rem; }
.references, .frames { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); gap: .7rem; }
figure, .notes, .map { background: #fff; border: 1px solid #c4c4bb; break-inside: avoid; }
figure img { display: block; width: 100%; height: 10rem; object-fit: contain; background: #202422; }
figure figcaption, .notes, .map p { padding: .6rem .75rem; }
.map img { display: block; width: 100%; max-height: 22rem; object-fit: contain; background: #fff; }
.notes { margin-bottom: .65rem; }
.notes dd { margin: 0 0 .35rem; }
.notes dt { font-weight: 650; }
footer { margin-top: 1.35rem; }
@media screen and (max-width: 44rem) { article { display: block; } }
@page { size: A4 landscape; margin: 12mm; }
@media print {
    body { padding: 0; background: #fff; font-size: 10.5pt; }
    header, footer { padding: .45rem 0; }
    h1 { font-size: 22pt; }
    h2 { margin: .7rem 0 .3rem; break-after: avoid; }
    .frames { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    figure img { height: 5.5rem; }
    .map img { max-height: 9rem; }
    .notes dl { display: grid; grid-template-columns: max-content 1fr; column-gap: .55rem; }
    .notes dd { margin-block: 0; }
}
"""


def field(record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} 必须是非空文本")
    return html.escape(value.strip(), quote=True)


def image(root, record):
    name = Path(record["image"])
    path = (root / name).resolve(strict=True)
    if name.is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"图片路径须在故事板资料目录内：{name}")
    if not path.is_file():
        raise ValueError(f"图片路径须指向文件：{name}")
    extension = path.suffix.lower()
    if extension not in IMAGE_SIGNATURES:
        raise ValueError(f"只支持 PNG、JPEG 或 WebP 图片：{name}")
    mime, signature = IMAGE_SIGNATURES[extension]
    data = path.read_bytes()
    if not data.startswith(signature) or (extension == ".webp" and data[8:12] != b"WEBP"):
        raise ValueError(f"图片文件与扩展名不符：{name}")
    encoded = base64.b64encode(data).decode("ascii")
    return f'<img src="data:{mime};base64,{encoded}" alt="{field(record, "label")}">'


def figures(root, records):
    return "".join(
        f'<figure>{image(root, record)}<figcaption>{field(record, "label")}</figcaption></figure>'
        for record in records
    )


def shot_notes(shot):
    fields = {
        "camera": "机位与构图",
        "action": "动作与表演",
        "dialogue": "对白",
        "sound": "环境音与动作音效",
        "continuity": "首尾状态及接点",
    }
    details = "".join(f"<dt>{label}</dt><dd>{field(shot, key)}</dd>" for key, label in fields.items())
    return (
        f'<div class="notes"><h3>{field(shot, "label")}</h3>'
        f'<p>{field(shot, "timecode")} · {field(shot, "unit")}</p><dl>{details}</dl></div>'
    )


def render(board, root):
    shots = board["shots"]
    labels = [field(shot, "label") for shot in shots]
    if not 3 <= len(labels) <= 6 or len(labels) != len(set(labels)):
        raise ValueError("故事板需有 3—6 个标签各异的关键画面")
    if not board["cast"] or not board["sets"]:
        raise ValueError("故事板需提供人物和场景参考")
    camera_map = board["camera_map"]
    notes = "".join(shot_notes(shot) for shot in shots)
    return f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{field(board, "project")} · 导演故事板</title>
<style>{STYLE}</style>
<body>
<header>
<h1>{field(board, "project")} · 导演故事板</h1>
<p>{field(board, "episode")} · {field(board, "sequence")} · {field(board, "aspect_ratio")}</p>
</header>
<article>
<section>
<h2>人物参考</h2>
<div class="references">{figures(root, board["cast"])}</div>
<h2>场景参考</h2>
<div class="references">{figures(root, board["sets"])}</div>
<h2>机位示意</h2>
<div class="map">{image(root, camera_map)}<p>{field(camera_map, "notes")}</p></div>
</section>
<section>
<h2>关键画面</h2>
<div class="frames">{figures(root, shots)}</div>
<h2>镜头说明</h2>
{notes}
</section>
</article>
<footer>
<p>制作 {field(board, "credit")} · 版次 {field(board, "revision")} · 日期 {field(board, "date")}</p>
<p>标准 {field(board, "standard_version")} · 导演审阅与打印用</p>
</footer>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        board = json.loads(args.manifest.read_text(encoding="utf-8"))
        page = render(board, args.manifest.parent.resolve())
        with args.output.open("x", encoding="utf-8") as file:
            file.write(page)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
