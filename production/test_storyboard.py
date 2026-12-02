import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SCRIPT = Path(__file__).with_name("storyboard.py")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+cXGkAAAAASUVORK5CYII=")


class StoryboardTest(unittest.TestCase):
    def test_printable_board_keeps_notes_and_asset_boundaries(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            bundle = root / "bundle"
            bundle.mkdir()
            (bundle / "frame.png").write_bytes(PNG)
            (root / "outside.png").write_bytes(PNG)
            reference = {"image": "frame.png", "label": "已验收画面"}
            board = {
                "project": "<末班灯>",
                "episode": "第一集",
                "sequence": "夜班收车",
                "aspect_ratio": "9:16",
                "credit": "制作组",
                "revision": "A",
                "date": "2026-12-01",
                "standard_version": "fixture",
                "cast": [reference],
                "sets": [reference],
                "camera_map": {**reference, "notes": "越轴从正面重建方位"},
                "shots": [
                    {
                        **reference,
                        "label": f"镜头 {i}",
                        "timecode": f"00:0{i}",
                        "unit": "E1U1",
                        "camera": "门外低机位",
                        "action": "回头看向车门",
                        "dialogue": "无对白",
                        "sound": "门外风声",
                        "continuity": "保持画面右侧视线",
                    }
                    for i in range(1, 4)
                ],
            }
            manifest = bundle / "manifest.json"
            output = bundle / "director-board.html"
            manifest.write_text(json.dumps(board), encoding="utf-8")
            subprocess.run([sys.executable, SCRIPT, manifest, output], check=True)
            page = output.read_text(encoding="utf-8")
            self.assertIn("&lt;末班灯&gt;", page)
            self.assertEqual(page.count("data:image/png;base64,"), 6)
            for section in ("人物参考", "场景参考", "机位示意", "关键画面", "镜头说明", "导演审阅与打印用"):
                self.assertIn(section, page)

            board["shots"][0]["image"] = "../outside.png"
            manifest.write_text(json.dumps(board), encoding="utf-8")
            rejected = subprocess.run([sys.executable, SCRIPT, manifest, bundle / "invalid.html"], capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("图片路径须在故事板资料目录内", rejected.stderr.decode())
            self.assertFalse((bundle / "invalid.html").exists())
