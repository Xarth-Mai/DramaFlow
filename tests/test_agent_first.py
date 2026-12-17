import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from dramaflow.director.frames import ExtractFrame, extract_frame, resolve_frame
from dramaflow.management.tools import ManageProductionRequest
from dramaflow.migrate_text import migrate
from dramaflow.preset import SHORT
from lib.artifacts.version_manager import VersionManager
from lib.project.project_manager import ProjectManager
from lib.script.reference_video.prompt_render import render_video_unit_prompt
from lib.script.reference_video.reference_assets import resolve_reference_assets, unit_reference_declarations
from lib.script.reference_video.voice_settings import VoiceRenderSettings
from server.agent_toolset.toolset import ARCREEL_MCP_TOOL_IDS
from server.services.project.entry import CreateProjectToolRequest, create_project
from server.services.runtime import CallerContext, ProjectScope, Services, ToolRequest


@pytest.mark.asyncio
async def test_short_project_and_migration(tmp_path, monkeypatch):
    from contextlib import nullcontext

    from lib.db.repositories.custom_provider_repo import CustomProviderRepository

    async def inventory(self):
        return [
            (
                SimpleNamespace(id=8, display_name="SparkCine"),
                [SimpleNamespace(is_enabled=True, model_id="h3-video-prism")],
            )
        ]

    monkeypatch.setattr(CustomProviderRepository, "list_providers_with_models", inventory)
    root = tmp_path / "projects"
    pm = ProjectManager(root)
    result = await create_project(
        ToolRequest(CreateProjectToolRequest(name="short", production_preset="drama_short")),
        CallerContext(user_id="test", source="mcp"),
        Services(projects=pm, capabilities=None, sessions=nullcontext),
    )
    assert result.problem is None
    project = pm.load_project("short")
    assert not project["grid_storyboard"]
    assert project["generation_mode"] == "reference_video"
    assert project["default_text_backend"] == "deepseek/deepseek-flash"
    assert project["model_settings"][project["video_provider_r2v"]]["resolution"] == "480p"
    assert project["character_voice_binding"] == "reference_audio"
    assert ManageProductionRequest(action="start", instruction="test").engine_kind == "codex"
    assert {"manage_episode", "patch_episode_script", "extract_reference_frame"} <= set(ARCREEL_MCP_TOOL_IDS)
    old = "chatgpt-subscription/old"
    pm.update_project(
        "short",
        lambda p: p.update(grid_storyboard=True, text_backend_complex=old, text_backend_simple="custom-1/model"),
    )
    db = tmp_path / "copy.db"
    with closing(sqlite3.connect(db)) as con:
        con.executescript("""
        CREATE TABLE system_setting(key, value, updated_at);
        CREATE TABLE agent_sessions(engine_kind, status, provider_id);
        INSERT INTO system_setting VALUES ('default_text_backend','chatgpt-subscription/old',NULL);
        INSERT INTO system_setting VALUES ('history','chatgpt-subscription/old',NULL);
        """)
        assert migrate(db, pm.projects_dir)["projects"] == {"short": ["text_backend_complex"]}
        assert pm.load_project("short")["text_backend_complex"] == old
        migrate(db, pm.projects_dir, apply=True)
        assert not migrate(db, pm.projects_dir)["projects"]
        assert dict(con.execute("SELECT key,value FROM system_setting")) == {
            "default_text_backend": SHORT["default_text_backend"],
            "history": old,
        }
        project = pm.load_project("short")
        assert project["grid_storyboard"] and project["text_backend_simple"] == "custom-1/model"


def test_sparse_bindings_and_historical_script(tmp_path):
    project = {"generation_mode": "reference_video", "content_mode": "drama", "grid_storyboard": False}
    plan = json.loads((Path(__file__).parents[1] / "research/fengtian-stall-script-plan.json").read_text())
    for asset in plan["new_assets"]:
        entry = {"description": asset["description"]}
        if asset["type"] == "character":
            entry["reference_audio"] = f"characters/refs_audio/{asset['name']}.wav"
        project.setdefault(asset["type"] + "s", {})[asset["name"]] = entry
    project["character_voice_binding"] = "reference_audio"
    voice = VoiceRenderSettings(voice_consistency="native", max_reference_audio=3)
    dialogue, silent = plan["units"]
    for unit in plan["units"]:
        assert not any(r.type == "storyboard" for r in unit_reference_declarations(project, unit))
    rendered = render_video_unit_prompt(dialogue, project, voice)
    assert rendered.audio_speakers == ["蓝衣年轻工人", "女工"]
    assert "哎呀妈呀！谁家化粪池炸了！" in rendered.prompt
    assert "这啥味儿啊！太辣眼睛了！" in rendered.prompt
    assert not render_video_unit_prompt(silent, project, voice).audio_speakers
    unit = {
        "unit_id": "E1U2",
        "text": "[Keyframe: palm.png] Match the palm.\n[Keyframe: wide.png] Match spacing only.\nCut to her reaction.",
    }
    (tmp_path / "keyframes").mkdir()
    for name in ["palm.png", "wide.png"]:
        Image.new("RGB", (720, 1280)).save(tmp_path / "keyframes" / name)
    assets = resolve_reference_assets(project, tmp_path, unit)
    assert [a.path.name for a in assets] == ["palm.png", "wide.png"]
    prompt = render_video_unit_prompt(
        unit, project, VoiceRenderSettings(), request_references=[a.reference for a in assets]
    ).prompt
    assert "@图片1 Match the palm" in prompt and "@图片2 Match spacing" in prompt and "palm.png" not in prompt
    assert resolve_frame(tmp_path, "../image.png") is None
    project["grid_storyboard"] = True
    assert [r.type for r in unit_reference_declarations(project, unit)] == ["storyboard"]


@pytest.mark.asyncio
async def test_extract_real_frame_and_invalidate(tmp_path, monkeypatch):
    from lib.material import project_media

    async def save(project, root, name, data, **kwargs):
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_bytes(data)

    monkeypatch.setattr(project_media, "save_unversioned_media", save)
    video = tmp_path / "test.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=360x640:r=10:d=1", "-c:v", "libx264", str(video)],
        check=True,
    )
    versions = VersionManager(tmp_path)
    version = versions.add_version("reference_videos", "E1U1", "test", video)
    services = SimpleNamespace(projects=SimpleNamespace(get_project_path=lambda _: tmp_path), sessions=None)
    result = await extract_frame(
        ToolRequest(ExtractFrame(unit_id="E1U1", version=version, at_seconds=0.5)),
        ProjectScope("short", tmp_path),
        None,
        services,
    )
    assert result.problem is None
    name = f"E1U1-v{version}-500000us.png"
    assert result.value["reference"] == f"[Keyframe: {name}]"
    assert Image.open(resolve_frame(tmp_path, name)).size == (720, 1280)
    versions.add_version("reference_videos", "E1U1", "replacement", video)
    assert resolve_frame(tmp_path, name) is None


def test_generated_keyframe_is_scoped_to_marked_unit(tmp_path):
    from lib.artifacts.generation_input import project_input_observation, storyboard_image_input
    from lib.script.reference_video.reference_assets import FilesystemReferenceAssets
    from lib.script.reference_video.request_projection import hydrate_unit_references

    project = {"generation_mode": "reference_video", "content_mode": "drama", "aspect_ratio": "9:16"}
    ordinary = {"unit_id": "E1U1", "text": "Cut to a reaction."}
    unit = {
        "unit_id": "E1U2",
        "text": "[Keyframe] Low angle, hand reaching the latch.\nCut to the door.",
        "generated_assets": {},
    }
    script = {"episode": 1, "video_units": [ordinary, unit], "content_mode": "drama"}
    assert not unit_reference_declarations(project, ordinary)
    planned = storyboard_image_input(
        project, script, episode=1, resource_id="E1U2", observation=project_input_observation(tmp_path)
    )
    assert planned.semantics.image_prompt == "Low angle, hand reaching the latch."
    assert not planned.references and planned.refusal is None
    path = "storyboards/scene_E1U2.png"
    unit["generated_assets"]["storyboard_image"] = path
    (tmp_path / "storyboards").mkdir()
    Image.new("RGB", (720, 1280)).save(tmp_path / path)
    assets = resolve_reference_assets(project, tmp_path, unit)
    hydration = hydrate_unit_references(project, unit, assets, FilesystemReferenceAssets(tmp_path))
    assert not hydration.problems and hydration.hydrated_generation_type == "r2v"
    prompt = render_video_unit_prompt(
        unit, project, VoiceRenderSettings(), request_references=[a.reference for a in assets]
    ).prompt
    assert "@图片1 Low angle" in prompt and "complete storyboard" not in prompt


@pytest.mark.asyncio
async def test_native_script_patch_and_sparse_queue(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from lib.artifacts.artifact_activation import active_artifact_currency_resolver
    from lib.script.blank_script import start_blank_script
    from lib.script.script_batch_edit import script_revision
    from server.agent_toolset.toolset import REVIEW_ROLE_TOOL_IDS, SESSION_ALLOWED_TOOL_IDS
    from server.services.admission.storyboard_batch import plan_storyboard_image_batch
    from server.services.episodes.script_editing import PatchEpisodeScriptRequest, patch_episode_script

    tools = {"manage_episode", "patch_episode_script", "extract_reference_frame"}
    assert tools <= SESSION_ALLOWED_TOOL_IDS and tools.isdisjoint(REVIEW_ROLE_TOOL_IDS)
    pm = ProjectManager(tmp_path)
    pm.create_project("demo", content_mode="drama")
    pm.create_project_metadata("demo", "Drama", "", "drama", extras={"generation_mode": "reference_video"})
    pm.update_project(
        "demo",
        lambda p: p.update(
            episodes=[
                {"episode": 1, "title": "Door", "script_file": "scripts/episode_1.json", "ledger_status": "planned"}
            ]
        ),
    )
    filename = start_blank_script(pm, "demo", 1)
    services = Services(projects=pm, capabilities=None)
    project = pm.load_project("demo")
    caller = CallerContext(user_id="test", source="session_mcp")
    scope = ProjectScope("demo", tmp_path)

    async def insert(revision, text, after=None):
        request = PatchEpisodeScriptRequest(
            script=filename,
            base_revision=revision,
            operations=[
                {
                    "op": "insert",
                    "after_id": after,
                    "item": {"text": text, "duration_seconds": 8, "source_text": "雨落在门上。"},
                }
            ],
        )
        return (await patch_episode_script(ToolRequest(request), scope, caller, services)).value

    revision = script_revision(pm.load_script("demo", filename))
    result = await insert(revision, "Rain hits the door.")
    assert result.success, result.problems
    first = result.affected_ids[0]
    assert not (await insert(revision, "Stale edit")).success
    second = await insert(result.revision, "[Keyframe] Detail of the latch.\nCut to rain.", first)
    assert second.success, second.problems
    script = pm.load_script("demo", filename)
    assert [u["unit_id"] for u in script["video_units"]] == [first, second.affected_ids[0]]
    path = pm.get_project_path("demo")
    monkeypatch.setattr("server.services.admission.storyboard_batch.image_lane_problem", AsyncMock(return_value=None))
    plan = await plan_storyboard_image_batch(
        project_name="demo",
        project=project,
        script=script,
        script_file=filename,
        episode=1,
        resolver=active_artifact_currency_resolver(path, project),
        project_path=path,
        capabilities=None,
    )
    assert plan.target_ids == list(second.affected_ids)
    assert plan.task_specs(source="agent")[0].dependency_resource_id is None


@pytest.mark.asyncio
async def test_manager_selects_only_callers_codex_without_starting_real_session(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from unittest.mock import AsyncMock

    from dramaflow.management import tools

    assistant = SimpleNamespace(
        production_controls=SimpleNamespace(lock_for=lambda _: nullcontext()),
        _find_accepted_new_session=AsyncMock(return_value=None),
        send_or_create=AsyncMock(return_value={"id": "mock"}),
    )
    monkeypatch.setattr(tools, "_assistant", lambda: assistant)
    monkeypatch.setattr(tools, "migration_gate", AsyncMock(return_value=None))
    monkeypatch.setattr(tools, "_sessions", AsyncMock(return_value=[]))
    monkeypatch.setattr(tools, "whole_source_files", lambda _: ["source.txt"])
    connections = AsyncMock(return_value=[SimpleNamespace(id=1, engine_kind="claude_code", is_active=True)])
    monkeypatch.setattr(tools.AgentConnectionRepository, "list_for_user", connections)
    services = SimpleNamespace(
        projects=SimpleNamespace(load_project=lambda _: {}),
        sessions=nullcontext,
        queue=SimpleNamespace(
            is_production_paused=AsyncMock(return_value=False),
            get_task_stats=AsyncMock(return_value={"queued": 0, "running": 0}),
        ),
    )
    args = (
        ToolRequest(ManageProductionRequest(action="start", instruction="mock")),
        ProjectScope("demo", tmp_path),
        CallerContext(user_id="owner", source="mcp"),
        services,
    )
    assert (await tools.manage_production(*args)).problem.code == "agent_connection_unavailable"
    connections.assert_awaited_once_with("owner")
    assistant.send_or_create.assert_not_called()
    connections.return_value.append(SimpleNamespace(id=2, engine_kind="codex", is_active=False))
    assert (await tools.manage_production(*args)).value == {"id": "mock"}
    assert assistant.send_or_create.await_args.kwargs["connection_id"] == 2
