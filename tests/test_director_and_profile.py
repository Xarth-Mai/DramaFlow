from __future__ import annotations

import json
from pathlib import Path

import pytest

from dramaflow.director import DraftViolation, validate_dialogue_load, validate_native_drama_speech
from dramaflow.management.tools import PRODUCTION_MANAGEMENT_TOOLS
from lib.agent.profile_manifest import enumerate_profile_files, sync_profile_to_project
from lib.episode.episode_source_commands import EpisodeSource
from lib.project.project_manager import ProjectManager
from lib.script.script_writer import ScriptWriter
from server.agent_toolset.declaration import ToolRisk
from server.agent_toolset.remote import MANAGER_TOOL_IDS


def _make_drama_project(tmp_path: Path) -> tuple[ProjectManager, str]:
    pm = ProjectManager(tmp_path)
    name = "demo-short-drama"
    with pm.creating_project(name, content_mode="drama", publish=False):
        pm.create_project_metadata(
            name,
            "小福宝测试",
            style="写实古风短剧",
            content_mode="drama",
            aspect_ratio="9:16",
            episode_target_duration=75,
            extras={
                "generation_mode": "reference_video",
                "grid_storyboard": True,
                "character_voice_binding": "reference_audio",
                "video_generate_audio": True,
                "speech_rate_units_per_second": 7.0,
            },
        )
    project = pm.load_project(name)
    project["characters"] = {
        "姜小满": {"description": "古装少女，布衣发髻", "reference_audio": "characters/refs_audio/xm.wav"},
        "掌柜": {"description": "中年男掌柜"},
    }
    project["scenes"] = {"客栈大堂": {"description": "木质古风客栈大堂，正门朝南"}}
    project["props"] = {"玉镯": {"description": "温润青玉手镯"}}
    project["episodes"] = [
        {"episode": 1, "title": "手镯一烫", "script_file": "episode_1.json"},
        {"episode": 2, "title": "我不是小满", "script_file": "episode_2.json"},
    ]
    pm.save_project(name, project)
    ep1_script = {
        "episode": 1,
        "title": "手镯一烫",
        "content_mode": "drama",
        "video_units": [
            {
                "unit_id": "E1U01",
                "duration_seconds": 8,
                "source_text": "姜小满低头看着手腕上发烫的玉镯。",
                "text": "@[客栈大堂]内，@[姜小满]低头握住@[玉镯]，眉头紧锁。\n[Native inner monologue] @[姜小满]{这手镯怎么突然发烫？}",
            }
        ],
    }
    pm.save_script(name, ep1_script, "episode_1.json")
    return pm, name


def test_native_writer_preserves_listening_without_saved_direction(tmp_path: Path):
    pm, name = _make_drama_project(tmp_path)
    source = EpisodeSource(episode_id=2, text="姜小满听完，没有回答。", revision="r2", source_kind="novel")
    prompt = ScriptWriter(pm, name, source, task_id="listen", redo=None).prompt()
    assert source.text in prompt
    assert "listening pauses" in prompt
    assert "bridge non-dialogue" not in prompt


def test_native_speech_admission():
    with pytest.raises(DraftViolation, match="旁白"):
        validate_native_drama_speech("U1", "{无归属旧式旁白。}")
    with pytest.raises(DraftViolation, match="超过"):
        validate_dialogue_load("U1", "@[掌柜]{" + "这段台词实在太长了" * 10 + "}", 4, "zh", 7)


def test_dramaflow_skills_materialize_and_preserve_project_customizations(tmp_path: Path):
    arcreel_root = Path(
        __import__("os").environ.get("ARCREEL_ROOT")
        or Path(__file__).resolve().parents[1] / "tmp" / "assembled-arcreel"
    )
    profile_root = arcreel_root / "agent_runtime_profile"
    files = enumerate_profile_files(profile_root)
    rel_paths = {rel for rel in files}
    for skill in ("dramaflow-directing", "dramaflow-h3-production", "dramaflow-bgm-scoring", "dramaflow-delivery-qc"):
        assert f".agents/skills/{skill}/SKILL.md" in rel_paths

    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    stats = sync_profile_to_project(profile_root, project_dir, "drama")
    assert not stats.get("aborted")
    for skill in ("dramaflow-directing", "dramaflow-h3-production", "dramaflow-bgm-scoring", "dramaflow-delivery-qc"):
        assert (project_dir / ".agents" / "skills" / skill / "SKILL.md").is_file()
        assert (project_dir / ".claude" / "skills" / skill / "SKILL.md").is_file()
    assert (project_dir / ".agents" / "skills" / "dramaflow-delivery-qc" / "scripts" / "audit_media.py").is_file()
    assert (
        project_dir / ".agents" / "skills" / "dramaflow-delivery-qc" / "references" / "prompt-review-template.docx"
    ).is_file()

    # Project-level user customization must survive re-sync
    custom_target = project_dir / ".agents" / "skills" / "dramaflow-directing" / "SKILL.md"
    custom_target.write_text(custom_target.read_text(encoding="utf-8") + "\n# custom project note\n", encoding="utf-8")
    sync_profile_to_project(profile_root, project_dir, "drama")
    assert "# custom project note" in custom_target.read_text(encoding="utf-8")


def test_hermes_tool_contracts_aligned_with_upstream_pending_items():
    assert "get_workflow_plan" not in MANAGER_TOOL_IDS
    assert "get_pending_items" in MANAGER_TOOL_IDS
    assert "get_episode_source" in MANAGER_TOOL_IDS
    by_name = {tool.name: tool for tool in PRODUCTION_MANAGEMENT_TOOLS}
    assert by_name["get_production_status"].risk is ToolRisk.READ_ONLY
    assert by_name["manage_production"].risk is ToolRisk.EDIT
    hermes_cfg = (Path(__file__).resolve().parents[1] / "Hermes" / "config.example.yaml").read_text(encoding="utf-8")
    assert "get_pending_items" in hermes_cfg
    assert "get_workflow_plan" not in hermes_cfg
    assert json.loads((Path(__file__).resolve().parents[1] / "upstream.lock").read_text(encoding="utf-8"))["commit"]


def test_dramaflow_curated_style_group_and_cn_cg_template():
    from lib.prompts.style_templates import is_known_template, list_templates_by_category, resolve_template_prompt

    assert is_known_template("dramaflow_cn_cg")
    grouped = list_templates_by_category()
    assert "dramaflow" in grouped
    assert [item["id"] for item in grouped["dramaflow"]] == ["dramaflow_cn_cg"]
    prompt = resolve_template_prompt("dramaflow_cn_cg")
    assert "Chinese 3D donghua CG" in prompt
    arcreel_root = Path(
        __import__("os").environ.get("ARCREEL_ROOT")
        or Path(__file__).resolve().parents[1] / "tmp" / "assembled-arcreel"
    )
    assert (arcreel_root / "frontend" / "public" / "style-thumbnails" / "cards" / "dramaflow_cn_cg.webp").is_file()
