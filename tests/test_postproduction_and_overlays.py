"""Comprehensive regression tests for BGM analysis, ranking, licensing, real FFmpeg ducking, and timeline overlays."""

from __future__ import annotations

import asyncio
import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from dramaflow.bgm.analysis import ingest_bgm_directory
from dramaflow.bgm.qc import audit_exported_audio, audit_timeline_bgm, check_drama_final_cut_requirements
from dramaflow.bgm.shared_catalog import (
    SharedBgmCatalog,
    SharedBgmSegment,
    SharedBgmSource,
    SharedBgmTrack,
    SharedBgmTransition,
    search_shared_bgm,
    validate_shared_bgm_track,
)
from dramaflow.postproduction.character_intro import (
    build_speech_window_duck_filter,
    introduced_characters_from_timelines,
    merge_speech_windows,
)
from lib.material.materials import find_bgm_material
from lib.bgm.service import BgmError, BgmLibraryService
from lib.edit_timeline.model import (
    AudioClip,
    ClipTrim,
    EditClip,
    EditTimelineContent,
    EditTimelineDocument,
    RevisionAuthor,
    TimelineRevision,
)
from lib.edit_timeline.operations import (
    DeleteClip,
    DeleteOverlay,
    InsertOverlay,
    MoveClip,
    SetOverlay,
    SetTrim,
    TrimSpec,
    apply_operations,
)
from lib.edit_timeline.readout import project_readout
from lib.edit_timeline.sources import EpisodeScriptUnits, EpisodeSources, ScriptUnit, UnitMedia
from lib.edit_timeline.store import EditTimelineStore
from lib.final_cut.basis import (
    BURNED_SUBTITLES,
    NO_SUBTITLES,
    OVERLAYS_ONLY,
    WITHOUT_NARRATION,
    ConsumedClip,
    CurrentVideo,
    FinalCutInputs,
    FinalCutVariant,
    final_cut_basis,
)
from lib.final_cut.errors import FinalCutError
from lib.final_cut.ffmpeg_render import AudioInput, audio_mix_args
from lib.final_cut.render_plan import OutputProfile, plan_render
from lib.final_cut.subtitles import BurnedSubtitle, ass_document
from lib.infra.content_digest import sha256_file
from lib.infra.ffmpeg import ffmpeg_executable
from lib.jianying_draft.archive import write_jianying_draft
from lib.jianying_draft.placement import PlacedClip, UnitCue, UnitMaterial, place_timeline
from lib.project.project_manager import ProjectManager
from lib.speech.speech_composition import SpeechMode


def _gen_tone_audio(path: Path, *, freq: int, duration_s: float, volume: float = 0.3) -> None:
    ff = ffmpeg_executable()
    subprocess.run(
        [
            ff,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={duration_s}",
            "-af",
            f"volume={volume}",
            "-c:a",
            "libmp3lame" if path.suffix == ".mp3" else "aac",
            str(path),
        ],
        check=True,
    )


def _gen_video_with_tone(path: Path, *, freq: int, duration_s: float, volume: float = 0.25) -> None:
    ff = ffmpeg_executable()
    subprocess.run(
        [
            ff,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=black:s=320x180:r=24:d={duration_s}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={duration_s}",
            "-af",
            f"volume={volume}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        check=True,
    )


def _make_catalog_with_track(
    root: Path,
    *,
    commercial_allowed: bool = True,
    jianying_allowed: bool = True,
    corrupt_digest: bool = False,
) -> tuple[Path, str]:
    tracks_dir = root / "tracks"
    tracks_dir.mkdir(parents=True, exist_ok=True)
    audio = tracks_dir / "bgm_001.mp3"
    _gen_tone_audio(audio, freq=330, duration_s=4.0, volume=0.25)
    digest = sha256_file(audio)
    stored_digest = ("0" * 64) if corrupt_digest else digest
    catalog = {
        "schema_version": 1,
        "generated_at": "2026-12-13T00:00:00Z",
        "target_loudness_lufs": -16.0,
        "track_count": 1,
        "tracks": [
            {
                "id": "bgm_001",
                "title": "Test Cue",
                "artist": "Test Artist",
                "category": "suspense",
                "file": "tracks/bgm_001.mp3",
                "duration_us": 4_000_000,
                "duration_seconds": 4.0,
                "content_digest": stored_digest,
                "integrated_lufs": -16.0,
                "gain_db": 0.0,
                "moods": ["suspense", "tense"],
                "intensity": 3,
                "description": "Tense pulse",
                "suitable_scenes": ["reveal"],
                "segments": [{"start": 0.0, "end": 4.0, "description": "main"}],
                "key_transitions": [{"time": 2.0, "description": "hit"}],
                "source": {
                    "provider": "Test",
                    "license_type": "CC BY 4.0",
                    "commercial_allowed": commercial_allowed,
                    "jianying_draft_allowed": jianying_allowed,
                },
            }
        ],
    }
    (root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    return audio, digest


def test_shared_source_defaults_fail_closed_and_ranking_is_deterministic() -> None:
    default_src = SharedBgmSource(provider="Local", license_type="unknown")
    assert default_src.commercial_allowed is False
    assert default_src.jianying_draft_allowed is False

    base_src = SharedBgmSource(provider="P", license_type="CC0", commercial_allowed=True, jianying_draft_allowed=True)
    t_vocal = SharedBgmTrack(
        id="bgm_001",
        title="Vocal Track",
        category="suspense",
        file="tracks/bgm_001.mp3",
        duration_us=30_000_000,
        duration_seconds=30.0,
        content_digest="a" * 64,
        integrated_lufs=-16.0,
        gain_db=0.0,
        moods=("tense",),
        intensity=5,
        has_vocals=True,
        dialogue_friendly=False,
        source=base_src,
    )
    t_bed = SharedBgmTrack(
        id="bgm_002",
        title="Dialogue Bed",
        category="suspense",
        file="tracks/bgm_002.mp3",
        duration_us=60_000_000,
        duration_seconds=60.0,
        content_digest="b" * 64,
        integrated_lufs=-16.0,
        gain_db=0.0,
        moods=("suspense", "tense"),
        intensity=2,
        has_vocals=False,
        dialogue_friendly=True,
        suitable_scenes=("reveal", "confrontation"),
        segments=(SharedBgmSegment(start=0.0, end=50.0, description="bed"),),
        key_transitions=(SharedBgmTransition(time=20.0, description="lift"),),
        source=base_src,
    )
    t_bad_seg = SharedBgmTrack(
        id="bgm_003",
        title="Invalid Range",
        category="suspense",
        file="tracks/bgm_003.mp3",
        duration_us=10_000_000,
        duration_seconds=10.0,
        content_digest="c" * 64,
        integrated_lufs=-16.0,
        gain_db=0.0,
        intensity=2,
        segments=(SharedBgmSegment(start=0.0, end=25.0, description="too long"),),
        source=base_src,
    )
    assert validate_shared_bgm_track(t_bad_seg)

    catalog = SharedBgmCatalog(track_count=3, tracks=(t_vocal, t_bed, t_bad_seg))
    ranked = search_shared_bgm(
        catalog,
        category="suspense",
        mood="tense",
        target_duration_seconds=40.0,
        dialogue_heavy=True,
    )
    assert [t.id for t in ranked] == ["bgm_002", "bgm_001"]


def test_offline_bgm_analysis_ingests_once_and_marks_unconfirmed_fail_closed(tmp_path: Path) -> None:
    src_dir = tmp_path / "inbox"
    src_dir.mkdir()
    _gen_tone_audio(src_dir / "client_cue.mp3", freq=220, duration_s=3.0, volume=0.3)

    catalog_root = tmp_path / "shared_bgm"
    cat1, stats1 = ingest_bgm_directory(src_dir, catalog_root)
    assert stats1 == {"added": 1, "reused": 0, "skipped": 0}
    assert cat1.track_count == 1
    track = cat1.tracks[0]
    assert track.semantic_status == "unconfirmed"
    assert track.source.commercial_allowed is False
    assert track.source.jianying_draft_allowed is False
    assert track.duration_seconds == pytest.approx(3.0, abs=0.2)
    assert track.segments

    # Re-running on same content reuses existing record without re-analyzing.
    cat2, stats2 = ingest_bgm_directory(src_dir, catalog_root)
    assert stats2 == {"added": 0, "reused": 1, "skipped": 0}
    assert cat2.track_count == 1


@pytest.mark.asyncio
async def test_register_shared_enforces_license_digest_and_concurrent_dedupe(tmp_path: Path) -> None:
    pm = ProjectManager(tmp_path / "data")
    pm.create_project("demo-reg", content_mode="drama")
    svc = BgmLibraryService(pm)

    # 1. Unlicensed commercial track is rejected.
    unlicensed_root = tmp_path / "unlicensed"
    _make_catalog_with_track(unlicensed_root, commercial_allowed=False)
    with pytest.raises(BgmError) as exc1:
        await svc.register_shared("demo-reg", "bgm_001", catalog_root=unlicensed_root)
    assert exc1.value.code == "bgm_license_not_commercial"

    # 2. Digest mismatch is rejected rather than silently re-measured.
    corrupt_root = tmp_path / "corrupt"
    _make_catalog_with_track(corrupt_root, commercial_allowed=True, corrupt_digest=True)
    with pytest.raises(BgmError) as exc2:
        await svc.register_shared("demo-reg", "bgm_001", catalog_root=corrupt_root)
    assert exc2.value.code == "bgm_shared_digest_mismatch"

    # 3. Concurrent registrations of the same valid track deduplicate cleanly inside the project lock.
    valid_root = tmp_path / "valid"
    _make_catalog_with_track(valid_root, commercial_allowed=True)
    results = await asyncio.gather(
        svc.register_shared("demo-reg", "bgm_001", catalog_root=valid_root),
        svc.register_shared("demo-reg", "bgm_001", catalog_root=valid_root),
        svc.register_shared("demo-reg", "bgm_001", catalog_root=valid_root),
    )
    ids = {track.id for track, _ in results}
    assert len(ids) == 1
    assert len(await svc.list("demo-reg")) == 1


@pytest.mark.asyncio
async def test_real_ffmpeg_audio_mix_preserves_bgm_tail_for_speech_window_and_sidechain(tmp_path: Path) -> None:
    ff = ffmpeg_executable()
    # 2s foreground dialogue clip inside a 5s timeline (2s video + 3s hold) with 5s BGM.
    vid = tmp_path / "clip.mp4"
    bgm_file = tmp_path / "bgm.mp3"
    _gen_video_with_tone(vid, freq=600, duration_s=2.0, volume=0.35)
    _gen_tone_audio(bgm_file, freq=220, duration_s=5.0, volume=0.30)

    profile = OutputProfile(width=320, height=180, fps=24)
    clip = PlacedClip(
        start_us=0,
        clip_id="c1",
        unit_id="E1U1",
        video_path=str(vid),
        source_in_us=0,
        source_duration_us=2_000_000,
        media_duration_us=2_000_000,
        volume=1.0,
        hold_us=3_000_000,
        transition_to_next=None,
    )
    plan = plan_render((clip,), profile)
    bgm = (
        AudioInput(
            path=bgm_file,
            start_us=0,
            source_in_us=0,
            duration_us=5_000_000,
            volume=0.5,
            fade_in_us=200_000,
            fade_out_us=200_000,
        ),
    )

    # A. Recorded speech-window ducking mode.
    out_win = tmp_path / "mix_window.m4a"
    args_win = audio_mix_args(ff, plan, out_win, audio_clips=bgm, duck_bgm=True, speech_windows=((200_000, 1_800_000),))
    subprocess.run(args_win, check=True, capture_output=True)
    assert out_win.is_file()
    # Verify tail (3.0s–4.5s, well after 2s foreground ended) still has live BGM audio and is not silent/truncated.
    tail_probe_win = subprocess.run(
        [ff, "-v", "info", "-ss", "3.0", "-t", "1.5", "-i", str(out_win), "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "I:       -inf" not in tail_probe_win.stderr

    # B. Fallback sidechain mode (no recorded windows) — must NOT truncate BGM tail when foreground ends at 2s.
    out_sc = tmp_path / "mix_sidechain.m4a"
    args_sc = audio_mix_args(ff, plan, out_sc, audio_clips=bgm, duck_bgm=True, speech_windows=())
    subprocess.run(args_sc, check=True, capture_output=True)
    assert out_sc.is_file()
    tail_probe_sc = subprocess.run(
        [ff, "-v", "info", "-ss", "3.0", "-t", "1.5", "-i", str(out_sc), "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "I:       -inf" not in tail_probe_sc.stderr

    # Verify full AAC true peak stays controlled via muxed mp4 audit.
    full_mp4 = tmp_path / "full.mp4"
    subprocess.run(
        [ff, "-y", "-v", "error", "-i", str(vid), "-i", str(out_win), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "copy", str(full_mp4)],
        check=True,
    )
    report = await audit_exported_audio(ff, full_mp4)
    assert report.passed
    assert report.true_peak_dbtp is not None and report.true_peak_dbtp <= -0.8


def test_character_intro_overlays_edit_move_trim_ass_and_jianying_draft(tmp_path: Path) -> None:
    vid1 = tmp_path / "u1.mp4"
    vid2 = tmp_path / "u2.mp4"
    _gen_video_with_tone(vid1, freq=440, duration_s=5.0)
    _gen_video_with_tone(vid2, freq=520, duration_s=4.0)

    sources = EpisodeSources(
        script=EpisodeScriptUnits(
            episode=1,
            kind="video_units",
            units=(
                ScriptUnit(unit_id="E1U1", scripted_duration_us=5_000_000, speech_mode=SpeechMode.CHARACTER_SPEECH),
                ScriptUnit(unit_id="E1U2", scripted_duration_us=4_000_000, speech_mode=SpeechMode.SILENT),
            ),
        ),
        media={
            "E1U1": UnitMedia(video_version=1, video_duration_us=5_000_000, narration_duration_us=None),
            "E1U2": UnitMedia(video_version=1, video_duration_us=4_000_000, narration_duration_us=None),
        },
        materials={},
        tts_narration=False,
    )

    content = EditTimelineContent(
        clips=(
            EditClip(id="c1", source={"kind": "shot", "unit_id": "E1U1"}, source_volume=1.0, trim=ClipTrim(in_us=0, out_us=5_000_000, basis_version=1)),
            EditClip(id="c2", source={"kind": "shot", "unit_id": "E1U2"}, source_volume=1.0, trim=ClipTrim(in_us=0, out_us=4_000_000, basis_version=1)),
        )
    )

    # 1. Insert overlay on c1, then move c1 after c2 -> overlay moves with c1 automatically!
    applied = apply_operations(
        content,
        next_clip_number=3,
        next_audio_number=1,
        next_overlay_number=1,
        sources=sources,
        operations=[
            InsertOverlay(
                op="insert_overlay",
                character="张远",
                clip="c1",
                source_start=1.0,
                duration=2.5,
                title="张远",
                subtitle="1988年国营饭店学徒",
                position="lower_left",
            ),
            MoveClip(op="move", clip="c1", after="c2"),
        ],
    )
    assert applied.next_overlay_number == 2
    assert len(applied.content.overlays) == 1
    ov = applied.content.overlays[0]
    assert ov.id == "o1"

    doc = EditTimelineDocument(
        id="tl-11223344",
        episode=1,
        name="ep1",
        created_at="2026-12-13T00:00:00Z",
        next_clip_number=applied.next_clip_number,
        next_audio_number=applied.next_audio_number,
        next_overlay_number=applied.next_overlay_number,
        latest=TimelineRevision(
            number=1,
            author=RevisionAuthor(kind="arcreel_agent", user_id="default"),
            summary="add intro & move",
            created_at="2026-12-13T00:00:00Z",
            content=applied.content,
        ),
    )
    readout = project_readout(doc, doc.latest, sources)
    assert len(readout.overlays) == 1
    ov_view = readout.overlays[0]
    assert ov_view.status == "visible"
    # c2 (4s) is now first, so c1 starts at 4.0s and overlay at source_start 1.0s lands at 5.0s–7.5s.
    assert ov_view.start == pytest.approx(5.0)
    assert ov_view.end == pytest.approx(7.5)

    # 2. Trimming c1 to [0, 0.5s] puts overlay out of visible clip range -> warning issue.
    trimmed = apply_operations(
        applied.content,
        next_clip_number=applied.next_clip_number,
        next_audio_number=applied.next_audio_number,
        next_overlay_number=applied.next_overlay_number,
        sources=sources,
        operations=[SetTrim(op="set_trim", clip="c1", trim=TrimSpec(source_in=0.0, source_out=0.5))],
    )
    doc2 = doc.model_copy(
        update={
            "latest": TimelineRevision(
                number=2,
                parent=1,
                author=RevisionAuthor(kind="arcreel_agent", user_id="default"),
                summary="trim c1",
                created_at="2026-12-13T00:01:00Z",
                content=trimmed.content,
            )
        }
    )
    readout2 = project_readout(doc2, doc2.latest, sources)
    assert readout2.overlays[0].status == "out_of_clip"
    assert any(i.code.value == "overlay_out_of_clip" for i in readout2.issues)

    # 3. SetOverlay and DeleteClip -> clip_missing warning; DeleteOverlay removes cleanly.
    updated = apply_operations(
        applied.content,
        next_clip_number=applied.next_clip_number,
        next_audio_number=applied.next_audio_number,
        next_overlay_number=applied.next_overlay_number,
        sources=sources,
        operations=[SetOverlay(op="set_overlay", overlay="o1", position="lower_right", subtitle="重生厨神")],
    )
    assert updated.content.overlays[0].position == "lower_right"
    assert updated.content.overlays[0].subtitle == "重生厨神"

    deleted_clip = apply_operations(
        updated.content,
        next_clip_number=applied.next_clip_number,
        next_audio_number=applied.next_audio_number,
        next_overlay_number=applied.next_overlay_number,
        sources=sources,
        operations=[DeleteClip(op="delete", clip="c1")],
    )
    doc3 = doc.model_copy(
        update={
            "latest": TimelineRevision(
                number=2,
                parent=1,
                author=RevisionAuthor(kind="arcreel_agent", user_id="default"),
                summary="del c1",
                created_at="2026-12-13T00:01:00Z",
                content=deleted_clip.content,
            )
        }
    )
    readout3 = project_readout(doc3, doc3.latest, sources)
    assert readout3.overlays[0].status == "clip_missing"
    assert any(i.code.value == "overlay_clip_missing" for i in readout3.issues)

    deleted_ov = apply_operations(
        updated.content,
        next_clip_number=applied.next_clip_number,
        next_audio_number=applied.next_audio_number,
        next_overlay_number=applied.next_overlay_number,
        sources=sources,
        operations=[DeleteOverlay(op="delete_overlay", overlay="o1")],
    )
    assert deleted_ov.content.overlays == ()

    # 4. Place timeline -> ASS document has independent IntroTitleR/IntroSubR styles & Jianying draft has 人物介绍 track.
    units = {
        "E1U1": UnitMaterial(
            unit_id="E1U1",
            video_path=vid1.name,
            video_version=1,
            video_duration_us=5_000_000,
            source_gain=1.0,
            subtitles=(UnitCue(start_us=500_000, duration_us=1_000_000, text="你好"),),
            recorded_speech_timing=True,
        ),
        "E1U2": UnitMaterial(
            unit_id="E1U2",
            video_path=vid2.name,
            video_version=1,
            video_duration_us=4_000_000,
            source_gain=1.0,
            subtitles=(),
        ),
    }
    placed = place_timeline(updated.content, units)
    assert len(placed.overlays) == 1
    assert placed.speech_windows == ((4_500_000, 5_500_000),)

    ass = ass_document(
        (BurnedSubtitle(start_us=4_500_000, end_us=5_500_000, text="你好"),),
        OutputProfile(width=1080, height=1920, fps=24),
        overlays=placed.overlays,
    )
    assert "Style: IntroTitleR," in ass
    assert "Style: IntroSubR," in ass
    assert "张远" in ass and "重生厨神" in ass

    # 5. Distinct FinalCutVariant cache keys for burned_subtitles vs overlays_only vs no_subtitles.
    cv = CurrentVideo(
        resource_type="reference_videos",
        unit_id="E1U1",
        version=1,
        artifact_path="u1.mp4",
        content_digest="sha256-v1:" + "a" * 64,
        snapshot=vid1,
        provider_audio=True,
    )
    base_kwargs = dict(
        episode=1,
        timeline_id="tl-11223344",
        revision=1,
        profile=OutputProfile(width=1080, height=1920, fps=24),
        clips=(ConsumedClip(clip=updated.content.clips[1], video=cv),),
        missing_video_units=(),
        overlays=updated.content.overlays,
    )
    b_sub = final_cut_basis(FinalCutInputs(variant=FinalCutVariant(WITHOUT_NARRATION, BURNED_SUBTITLES), **base_kwargs))
    b_ov = final_cut_basis(FinalCutInputs(variant=FinalCutVariant(WITHOUT_NARRATION, OVERLAYS_ONLY), **base_kwargs))
    b_clean = final_cut_basis(FinalCutInputs(variant=FinalCutVariant(WITHOUT_NARRATION, NO_SUBTITLES), **base_kwargs))
    assert len({b_sub.digest, b_ov.digest, b_clean.digest}) == 3

    # 6. Jianying draft archive includes dedicated 人物介绍 text track.
    draft_zip = tmp_path / "draft.zip"
    ws = tmp_path / "jy_ws"
    ws.mkdir()
    write_jianying_draft(
        placed,
        project_dir=tmp_path,
        width=1080,
        height=1920,
        hold_frames={},
        with_narration_track=False,
        output=draft_zip,
        workspace=ws,
    )
    assert draft_zip.is_file()
    with zipfile.ZipFile(draft_zip) as zf:
        content_json = json.loads(zf.read("draft/draft_content.json").decode("utf-8"))
    track_names = [t.get("name") for t in content_json.get("tracks", [])]
    assert "人物介绍" in track_names

    # 7. Introduced character history extraction works on official timeline payloads.
    intro_map = introduced_characters_from_timelines(
        [{"episode": 1, "timeline_id": "tl-11223344", "overlays": [o.model_dump(mode="json") for o in updated.content.overlays]}]
    )
    assert "张远" in intro_map
    assert merge_speech_windows([(0, 1_000_000), (1_200_000, 2_000_000)]) == ((0, 2_000_000),)
    assert build_speech_window_duck_filter([(500_000, 1_500_000)]) is not None


@pytest.mark.asyncio
async def test_delivery_gate_rejects_past_end_bgm_and_enforces_audit_even_with_allow_no_bgm(tmp_path: Path) -> None:
    pm = ProjectManager(tmp_path / "data")
    pm.create_project("demo-adv-gate", content_mode="drama")
    shared_root = tmp_path / "shared_bgm"
    _make_catalog_with_track(shared_root, commercial_allowed=True, jianying_allowed=False)
    track, _ = await BgmLibraryService(pm).register_shared("demo-adv-gate", "bgm_001", catalog_root=shared_root)

    # BGM clip starting at 20s on a 5s timeline is NOT effective BGM.
    store = EditTimelineStore(pm, "demo-adv-gate")
    doc = EditTimelineDocument(
        id="tl-aabbccdd",
        episode=1,
        name="ep1",
        created_at="2026-12-13T00:00:00Z",
        next_clip_number=2,
        next_audio_number=2,
        latest=TimelineRevision(
            number=1,
            author=RevisionAuthor(kind="arcreel_agent", user_id="default"),
            summary="past end bgm",
            created_at="2026-12-13T00:00:00Z",
            content=EditTimelineContent(
                clips=(EditClip(id="c1", source={"kind": "shot", "unit_id": "E1U1"}, source_volume=1.0, trim=ClipTrim(in_us=0, out_us=5_000_000, basis_version=1)),),
                audio_clips=(AudioClip(id="b1", material_id=find_bgm_material(pm.get_project_path("demo-adv-gate"), track.id).id, role="music", start_us=20_000_000, in_us=0, out_us=3_000_000),),
            ),
        ),
    )
    store.write(doc)

    with pytest.raises(FinalCutError) as exc_req:
        await check_drama_final_cut_requirements(
            pm,
            "demo-adv-gate",
            timeline_id=doc.id,
            revision=1,
            narration="without_narration",
            burn_subtitles=False,
            allow_no_bgm=False,
            timeline_duration_seconds=5.0,
            catalog_root=shared_root,
        )
    assert exc_req.value.code == "final_cut_bgm_required"

    # Even with allow_no_bgm=True, Jianying license violation on placed BGM is still blocked.
    with pytest.raises(FinalCutError) as exc_lic:
        await check_drama_final_cut_requirements(
            pm,
            "demo-adv-gate",
            timeline_id=doc.id,
            revision=1,
            narration="without_narration",
            burn_subtitles=False,
            allow_no_bgm=True,
            require_jianying_license=True,
            timeline_duration_seconds=5.0,
            catalog_root=shared_root,
        )
    assert exc_lic.value.code == "final_cut_bgm_invalid"

    # Corrupting registered BGM file on disk is caught by audit_timeline_bgm.
    (pm.get_project_path("demo-adv-gate") / track.file).write_bytes(b"corrupted")
    findings = audit_timeline_bgm(
        pm.get_project_path("demo-adv-gate"),
        pm.load_project("demo-adv-gate"),
        doc.latest.content,
        duration_us=5_000_000,
        catalog_root=shared_root,
    )
    assert any(f.code == "bgm_digest_mismatch" for f in findings)


@pytest.mark.parametrize("version", [22, 23])
def test_reference_project_preserves_segment_board_and_intro_history(tmp_path: Path, version: int) -> None:
    from lib.artifacts.sqlite_history import SQLiteHistory
    from lib.edit_timeline.operations import SplitClip, restore_changes
    from lib.project.project_migrations.runner import run_project_migrations
    from lib.project.revision_store import RevisionStore

    root = tmp_path / "demo"
    root.mkdir()
    SQLiteHistory(root).create({})
    project = {
        "schema_version": version,
        "generation_mode": "reference_video",
        "content_mode": "drama",
        "grid_storyboard": True,
        "episodes": [],
    }
    (root / "project.json").write_text(json.dumps(project))
    path = root / "edit_timelines/episode_1/tl-11223344.json"
    path.parent.mkdir(parents=True)
    created = "2026-12-13T00:00:00Z"
    clip = {
        "id": "c1",
        "unit_id": "E1U1",
        "source_volume": 1.0,
        "trim": {"in_us": 0, "out_us": 5000000, "basis_version": 1},
    }
    intro = {
        "id": "o1",
        "character": "张远",
        "title": "张远",
        "clip_id": "c1",
        "source_start_us": 2000000,
        "duration_us": 1500000,
    }
    revision = {
        "number": 1,
        "author": {"kind": "arcreel_agent", "user_id": "default"},
        "summary": "intro",
        "created_at": created,
        "content": {"clips": [clip], "overlays": [intro]},
    }
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "id": path.stem,
                "episode": 1,
                "name": "ep1",
                "created_at": created,
                "next_clip_number": 2,
                "next_audio_number": 1,
                "next_overlay_number": 2,
                "revisions": [revision, {**revision, "number": 2, "parent": 1, "summary": "revised"}],
            }
        )
    )
    assert run_project_migrations(tmp_path).migrated == ["demo"]
    assert json.loads((root / "project.json").read_text())["grid_storyboard"] is True
    assert run_project_migrations(tmp_path).skipped == ["demo"]
    doc = EditTimelineDocument.model_validate_json(path.read_bytes())
    assert doc.next_overlay_number == 2
    assert RevisionStore(root, "timeline", doc.id).read(1).content["overlays"][0]["title"] == "张远"
    content = doc.latest.content
    assert content.overlays[0].clip_id == "c1"
    split = apply_operations(
        content,
        2,
        [SplitClip(op="split", clip="c1", source_at=1.0)],
        EpisodeSources(
            script=EpisodeScriptUnits(episode=1, kind="video_units", units=()),
            media={"E1U1": UnitMedia(video_version=1, video_duration_us=5_000_000, narration_duration_us=None)},
            materials={},
            tts_narration=False,
        ),
        next_audio_number=1,
        next_overlay_number=2,
    )
    assert split.content.overlays[0].clip_id == "c2"
    assert "o1" in restore_changes(split.content, content)[0]
