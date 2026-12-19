"""共享 BGM 目录检索、硬链接登记复用、侧链闪避滤镜与程序化 QC 的单元测试。"""

import json
import os
from pathlib import Path

import pytest

from dramaflow.bgm.qc import audit_timeline_bgm
from dramaflow.bgm.shared_catalog import load_shared_bgm_catalog, search_shared_bgm
from lib.material.materials import find_bgm_material
from lib.bgm.service import BgmError, BgmLibraryService
from lib.edit_timeline.model import AudioClip, ClipTrim, EditTimelineContent
from lib.final_cut.ffmpeg_render import BGM_DUCK_COMPRESSOR, BGM_DUCK_SIDECHAIN_FILTER, AudioInput, audio_mix_args
from lib.final_cut.render_plan import OutputProfile, plan_render
from lib.infra.content_digest import sha256_file
from lib.jianying_draft.placement import PlacedClip
from lib.project.project_manager import ProjectManager


def _make_shared_catalog(root: Path, *, jianying_allowed: bool = True) -> tuple[Path, str]:
    tracks_dir = root / "tracks"
    tracks_dir.mkdir(parents=True, exist_ok=True)
    audio_file = tracks_dir / "bgm_001.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 2048)
    digest = sha256_file(audio_file)
    catalog = {
        "schema_version": 1,
        "generated_at": "2026-12-13T00:00:00Z",
        "target_loudness_lufs": -16.0,
        "track_count": 1,
        "tracks": [
            {
                "id": "bgm_001",
                "title": "Shenyang",
                "artist": "Kevin MacLeod",
                "category": "guofeng_pastoral",
                "file": "tracks/bgm_001.mp3",
                "duration_us": 150_000_000,
                "duration_seconds": 150.0,
                "content_digest": digest,
                "file_size_bytes": audio_file.stat().st_size,
                "sample_rate": 44100,
                "channels": 2,
                "bitrate_kbps": 192,
                "integrated_lufs": -18.5,
                "gain_db": 2.5,
                "loudness_range_lu": 6.0,
                "true_peak_dbtp": -1.2,
                "moods": ["guofeng", "bright", "folk"],
                "intensity": 2,
                "bpm": 130,
                "style": ["erhu", "pipa"],
                "instruments": ["Erhu", "Pipa"],
                "description": "二胡与琵琶奏出明快古风日常氛围",
                "suitable_scenes": ["古装集市", "乡村日常"],
                "recommended_usage": "适合轻松对白背景",
                "segments": [{"start": 0.0, "end": 40.0, "description": "轻快导入"}],
                "key_transitions": [{"time": 40.0, "description": "进入主段"}],
                "source": {
                    "provider": "Incompetech",
                    "url": "https://incompetech.com/",
                    "license_type": "CC BY 4.0",
                    "commercial_allowed": True,
                    "jianying_draft_allowed": jianying_allowed,
                    "content_id_risk": "none",
                    "attribution_required": True,
                    "attribution_text": "Shenyang Kevin MacLeod",
                },
            }
        ],
    }
    (root / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return audio_file, digest


def test_search_shared_bgm_filters_category_mood_intensity_query_and_jianying(tmp_path: Path) -> None:
    _make_shared_catalog(tmp_path, jianying_allowed=False)
    catalog = load_shared_bgm_catalog(tmp_path)
    assert len(search_shared_bgm(catalog, category="guofeng_pastoral", mood="guofeng", intensity_max=3, query="二胡")) == 1
    assert len(search_shared_bgm(catalog, intensity_min=4)) == 0
    assert len(search_shared_bgm(catalog, jianying_required=True)) == 0


@pytest.mark.asyncio
async def test_register_shared_bgm_hardlinks_and_reuses_idempotently(tmp_path: Path) -> None:
    projects_root = tmp_path / "data"
    shared_root = tmp_path / "shared_bgm"
    source_file, digest = _make_shared_catalog(shared_root, jianying_allowed=True)

    pm = ProjectManager(projects_root)
    pm.create_project("demo-bgm")
    service = BgmLibraryService(pm)

    first, reused_first = await service.register_shared("demo-bgm", "bgm_001", catalog_root=shared_root)
    second, reused_second = await service.register_shared("demo-bgm", "bgm_001", catalog_root=shared_root)

    assert not reused_first
    assert reused_second
    assert first.id == second.id
    assert first.shared_id == "bgm_001"
    assert first.content_digest == digest
    assert first.gain_db == 2.5

    project_file = pm.get_project_path("demo-bgm") / first.file
    assert project_file.is_file()
    assert os.stat(source_file).st_ino == os.stat(project_file).st_ino

    with pytest.raises(BgmError) as exc_info:
        await service.register_shared("demo-bgm", "bgm_999", catalog_root=shared_root)
    assert exc_info.value.code == "bgm_shared_not_found"


@pytest.mark.asyncio
async def test_audit_timeline_bgm_catches_out_of_range_and_license_restrictions(tmp_path: Path) -> None:
    projects_root = tmp_path / "data"
    shared_root = tmp_path / "shared_bgm"
    _make_shared_catalog(shared_root, jianying_allowed=False)

    pm = ProjectManager(projects_root)
    pm.create_project("demo-qc")
    track, _ = await BgmLibraryService(pm).register_shared("demo-qc", "bgm_001", catalog_root=shared_root)

    content = EditTimelineContent(
        audio_clips=(
            AudioClip(
                id="b1",
                material_id=find_bgm_material(pm.get_project_path("demo-qc"), track.id).id, role="music",
                start_us=0,
                in_us=0,
                out_us=160_000_000,  # exceeds 150s
                volume=0.2,
                fade_in_us=500_000,
                fade_out_us=500_000,
            ),
        )
    )
    findings = audit_timeline_bgm(
        pm.get_project_path("demo-qc"),
        pm.load_project("demo-qc"),
        content,
        duration_us=30_000_000,
        catalog_root=shared_root,
        require_jianying_license=True,
    )
    codes = {f.code for f in findings}
    assert "bgm_source_out_of_range" in codes
    assert "bgm_license_no_jianying_redistribution" in codes


def test_audio_mix_args_applies_speech_band_sidechain_ducking_when_fg_and_bgm_present(tmp_path: Path) -> None:
    profile = OutputProfile(width=1080, height=1920, fps=24)
    clip = PlacedClip(
        start_us=0,
        clip_id="c1",
        unit_id="E1U1",
        video_path=str(tmp_path / "v.mp4"),
        source_in_us=0,
        source_duration_us=5_000_000,
        media_duration_us=5_000_000,
        volume=1.0,
        hold_us=0,
        transition_to_next=None,
    )
    plan = plan_render((clip,), profile)
    bgm = (AudioInput(path=tmp_path / "bgm.mp3", start_us=0, source_in_us=0, duration_us=5_000_000, volume=0.22, fade_in_us=500_000, fade_out_us=500_000),)

    args_ducked = audio_mix_args("ffmpeg", plan, tmp_path / "out.m4a", audio_clips=bgm, duck_bgm=True)
    graph_ducked = args_ducked[args_ducked.index("-filter_complex") + 1]
    assert BGM_DUCK_SIDECHAIN_FILTER in graph_ducked
    assert BGM_DUCK_COMPRESSOR in graph_ducked

    args_flat = audio_mix_args("ffmpeg", plan, tmp_path / "out.m4a", audio_clips=bgm, duck_bgm=False)
    graph_flat = args_flat[args_flat.index("-filter_complex") + 1]
    assert "sidechaincompress" not in graph_flat


@pytest.mark.asyncio
async def test_drama_final_cut_gate_requires_bgm_unless_explicitly_bypassed(tmp_path: Path) -> None:
    from dramaflow.bgm.qc import check_drama_final_cut_requirements
    from lib.edit_timeline.model import (
        EditClip,
        EditTimelineContent,
        EditTimelineDocument,
        RevisionAuthor,
        TimelineRevision,
    )
    from lib.edit_timeline.store import EditTimelineStore
    from lib.final_cut.errors import FinalCutError

    projects_root = tmp_path / "data"
    shared_root = tmp_path / "shared_bgm"
    _make_shared_catalog(shared_root, jianying_allowed=True)

    pm = ProjectManager(projects_root)
    pm.create_project("demo-gate", content_mode="drama")
    store = EditTimelineStore(pm, "demo-gate")
    doc = EditTimelineDocument(
        id="tl-deadbeef",
        episode=1,
        name="ep1",
        created_at="2026-12-13T00:00:00Z",
        next_clip_number=2,
        latest=TimelineRevision(
            number=1,
            author=RevisionAuthor(kind="arcreel_agent", user_id="default"),
            summary="initial",
            created_at="2026-12-13T00:00:00Z",
            content=EditTimelineContent(clips=(EditClip(id="c1", source={"kind": "shot", "unit_id": "E1U1"}, source_volume=1.0, trim=ClipTrim(in_us=0, out_us=5_000_000, basis_version=1)),)),
        ),
    )
    store.write(doc)

    with pytest.raises(FinalCutError) as exc_info:
        await check_drama_final_cut_requirements(
            pm,
            "demo-gate",
            timeline_id=doc.id,
            revision=1,
            narration="without_narration",
            burn_subtitles=False,
            allow_no_bgm=False,
            catalog_root=shared_root,
        )
    assert exc_info.value.code == "final_cut_bgm_required"

    await check_drama_final_cut_requirements(
        pm,
        "demo-gate",
        timeline_id=doc.id,
        revision=1,
        narration="without_narration",
        burn_subtitles=False,
        allow_no_bgm=True,
        catalog_root=shared_root,
    )

    # Burned subtitles gate blocks units with unaligned mechanical subtitles.
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    ep1 = {
        "episode": 1,
        "title": "ep1",
        "video_units": [{"unit_id": "E1U1", "duration_seconds": 6, "text": "@[场景]里，@[甲]{测试台词。}"}],
    }
    pm.save_script("demo-gate", ep1, "episode_1.json")
    proj = pm.load_project("demo-gate")
    proj["episodes"] = [{"episode": 1, "title": "ep1", "script_file": "episode_1.json"}]
    pm.save_project("demo-gate", proj)

    fake_presented = SimpleNamespace(
        presentation=SimpleNamespace(
            subtitles=(SimpleNamespace(text="测试台词。"),),
            timing="mechanical",
            alignment_needs_check=True,
        )
    )
    with patch(
        "server.services.presentation.presentation_read_model.PresentationReadModelService.materialize_unit",
        new=AsyncMock(return_value=fake_presented),
    ):
        with pytest.raises(FinalCutError) as sub_exc:
            await check_drama_final_cut_requirements(
                pm,
                "demo-gate",
                timeline_id=doc.id,
                revision=1,
                narration="without_narration",
                burn_subtitles=True,
                allow_no_bgm=True,
                allow_unaligned_subtitles=False,
                catalog_root=shared_root,
            )
        assert sub_exc.value.code == "final_cut_subtitles_unaligned"
        assert sub_exc.value.params["unit_ids"] == ["E1U1"]
