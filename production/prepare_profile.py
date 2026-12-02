#!/usr/bin/env python3
"""Build an opt-in ArcReel Agent Profile from the installed upstream profile."""
import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory


PRODUCTION = Path(__file__).resolve().parent
SKILLS = ("drama-screenwriting", "drama-storyboarding", "drama-h3-production", "h3-prompt-writing")
HEADING = "## DramaFlow 漫剧生产规范"
REVIEW_NOTES = {
    "review-footage": (
        "按已拍画面比较相邻单元的站位、视线轴线、运动方向、道具交接、服装、光向和出入动作。"
        "对照原文指出漏拍、错误表演和视觉变形，记录单元、版本和时间。实际声音需由主 Agent 另行听审"
    ),
    "review-images": (
        "对照资产定妆、服装状态、道具尺度、场景平面关系、主光方向和构图用途，报告明显的连续性冲突。"
        "生产参考用无文字无边框的原图，导演故事板按制作资料审阅"
    ),
}


def prepare(upstream, destination):
    for filename in ("CLAUDE.drama.md", "CLAUDE.ad.md", "CLAUDE.narration.md", ".claude/settings.json"):
        if not (upstream / filename).is_file():
            raise ValueError(f"上游 Profile 缺少 {filename}")
    if destination.is_relative_to(upstream) or destination.exists():
        raise ValueError("必须使用上游 Profile 外尚不存在的输出目录")
    drama = (upstream / "CLAUDE.drama.md").read_text(encoding="utf-8")
    if HEADING in drama:
        raise ValueError("输入须为随当前 ArcReel 版本发布的原始 Profile")
    instructions_path = PRODUCTION / "standard.json"
    standard = json.loads(instructions_path.read_text(encoding="utf-8"))
    with TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / "profile"
        shutil.copytree(upstream, staged)
        skill_dir = staged / ".claude" / "skills"
        for skill in SKILLS:
            shutil.copytree(PRODUCTION.parent / "skills" / skill, skill_dir / skill)
        board_skill = skill_dir / "drama-storyboarding"
        board_scripts = board_skill / "scripts"
        board_scripts.mkdir()
        shutil.copyfile(PRODUCTION / "storyboard.py", board_scripts / "storyboard.py")
        board_doc = board_skill / "references"
        board_doc.mkdir()
        shutil.copyfile(PRODUCTION / "README.md", board_doc / "production-standard.md")
        for name, notes in REVIEW_NOTES.items():
            agent = staged / ".claude" / "agents" / f"{name}.md"
            text = agent.read_text(encoding="utf-8")
            for mode in ("ad", "narration"):
                agent.with_name(f"{name}.{mode}.md").write_text(text, encoding="utf-8")
            agent.with_name(f"{name}.drama.md").write_text(
                f"{text.rstrip()}\n\n### DramaFlow 审阅要点\n\n{notes}\n", encoding="utf-8"
            )
            agent.unlink()
        reference = staged / ".claude" / "references" / "dramaflow-standard.json"
        shutil.copyfile(instructions_path, reference)
        sections = [
            f"{HEADING} {standard['version']}",
            "继续使用 ArcReel 原生工作流、模板、资产字段、费用确认和项目写入权限。做分集、剧本规划或视觉提示词时，把对应阶段的附加指令原文传给该工具的 `instructions` 参数",
            "检查同场景接点、导演故事板或实际音画时，依任务加载 `drama-storyboarding` 和 `drama-h3-production`。导演故事板用于审阅，生成参考使用原图或干净帧",
            "### 阶段指令",
        ]
        sections.extend(f"- `{tool}` {instruction}" for tool, instruction in standard["instructions"].items())
        (staged / "CLAUDE.drama.md").write_text(drama.rstrip() + "\n\n" + "\n\n".join(sections) + "\n", encoding="utf-8")
        staged.rename(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        prepare(args.upstream.resolve(), args.destination.resolve())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
