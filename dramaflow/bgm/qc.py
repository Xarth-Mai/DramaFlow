"""BGM 与成片音频的程序化审查：存在性、区间、重叠、授权、响度、峰值与异常静音。"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from dramaflow.bgm.shared_catalog import load_shared_bgm_catalog, validate_shared_bgm_track
from lib.bgm.library import read_bgm_library
from lib.edit_timeline.audio import audio_clip_length_us
from lib.material.materials import read_index
from lib.edit_timeline.model import EditTimelineContent
from lib.infra.content_digest import sha256_file
from lib.infra.ffmpeg import local_file_input
from lib.infra.media_probe import MediaProbeError, probe_media
from lib.infra.subprocess_deadline import Spawner, run_with_deadline

_INTEGRATED_RE = re.compile(r"Integrated loudness:\s*\n\s*I:\s*(-?\d+(?:\.\d+)?|-inf)\s*LUFS")
_TRUE_PEAK_RE = re.compile(r"True peak:\s*\n\s*Peak:\s*(-?\d+(?:\.\d+)?|-inf)\s*dBFS")
_LRA_RE = re.compile(r"Loudness range:\s*\n\s*LRA:\s*(-?\d+(?:\.\d+)?)\s*LU")
_SILENCE_RE = re.compile(r"silence_end:\s*(\d+(?:\.\d+)?)\s*\|\s*silence_duration:\s*(\d+(?:\.\d+)?)")


@dataclass(frozen=True, slots=True)
class BgmQcFinding:
    severity: Literal["error", "warning"]
    code: str
    message: str
    clip_id: str | None = None
    bgm_id: str | None = None


@dataclass(frozen=True, slots=True)
class ExportAudioQcReport:
    passed: bool
    has_video: bool
    has_audio: bool
    duration_seconds: float | None
    integrated_lufs: float | None
    true_peak_dbtp: float | None
    loudness_range_lu: float | None
    long_silences: tuple[tuple[float, float], ...]
    findings: tuple[BgmQcFinding, ...]


def audit_timeline_bgm(
    project_dir: Path,
    project: Mapping[str, Any],
    content: EditTimelineContent,
    duration_us: int,
    *,
    catalog_root: Path | None = None,
    require_jianying_license: bool = False,
) -> tuple[BgmQcFinding, ...]:
    """程序化核查时间线上的 BGM 片段：素材存在性、时间范围、重叠与授权合规。"""
    findings: list[BgmQcFinding] = []
    library = read_bgm_library(project)
    catalog = load_shared_bgm_catalog(catalog_root)

    bindings = {m.id: (m.source_detail or {}).get("bgm_id") for m in read_index(project_dir) if m.source_kind == "legacy_bgm"}
    ordered = sorted(content.audio_clips, key=lambda c: (c.start_us, c.id))
    prev_end = -1
    prev_id: str | None = None

    for clip in ordered:
        bgm_id = bindings.get(clip.material_id) or clip.legacy_bgm_id
        if not bgm_id:
            continue
        track = library.get(bgm_id)
        track_path = (project_dir / track.file) if track is not None else None
        if track is None or track_path is None or not track_path.is_file():
            findings.append(
                BgmQcFinding(
                    severity="error",
                    code="bgm_missing",
                    message=f"BGM 片段 {clip.id} 引用的素材 {bgm_id} 不存在或文件缺失",
                    clip_id=clip.id,
                    bgm_id=bgm_id,
                )
            )
        else:
            if clip.out_us > track.duration_us:
                findings.append(
                    BgmQcFinding(
                        severity="error",
                        code="bgm_source_out_of_range",
                        message=f"BGM 片段 {clip.id} 截取终点 {clip.out_us / 1e6:.2f}s 超出素材时长 {track.duration:.2f}s",
                        clip_id=clip.id,
                        bgm_id=bgm_id,
                    )
                )
            actual_digest = sha256_file(track_path)
            if actual_digest != track.content_digest:
                findings.append(
                    BgmQcFinding(
                        severity="error",
                        code="bgm_digest_mismatch",
                        message=f"BGM 片段 {clip.id} 对应的音频文件指纹与登记记录不一致",
                        clip_id=clip.id,
                        bgm_id=bgm_id,
                    )
                )
            if track.shared_id:
                shared = catalog.get(track.shared_id)
                if shared is None:
                    findings.append(
                        BgmQcFinding(
                            severity="error",
                            code="bgm_shared_metadata_missing",
                            message=f"共享 BGM {track.shared_id} 在当前曲库档案中不存在，无法确认商用/分发授权",
                            clip_id=clip.id,
                            bgm_id=bgm_id,
                        )
                    )
                else:
                    if shared.content_digest != track.content_digest:
                        findings.append(
                            BgmQcFinding(
                                severity="error",
                                code="bgm_shared_digest_mismatch",
                                message=f"共享 BGM {shared.id} 档案指纹与项目登记音频不一致",
                                clip_id=clip.id,
                                bgm_id=bgm_id,
                            )
                        )
                    meta_errors = validate_shared_bgm_track(shared)
                    if meta_errors:
                        findings.append(
                            BgmQcFinding(
                                severity="error",
                                code="bgm_shared_metadata_invalid",
                                message=f"共享 BGM {shared.id} 档案存在无效区间或指纹：{'; '.join(meta_errors)}",
                                clip_id=clip.id,
                                bgm_id=bgm_id,
                            )
                        )
                    if not shared.source.commercial_allowed:
                        findings.append(
                            BgmQcFinding(
                                severity="error",
                                code="bgm_license_not_commercial",
                                message=f"共享 BGM {shared.id} 未确认商业授权",
                                clip_id=clip.id,
                                bgm_id=bgm_id,
                            )
                        )
                    if require_jianying_license and not shared.source.jianying_draft_allowed:
                        findings.append(
                            BgmQcFinding(
                                severity="error",
                                code="bgm_license_no_jianying_redistribution",
                                message=f"共享 BGM {shared.id} 授权不允许在剪映草稿中分发原始音频文件",
                                clip_id=clip.id,
                                bgm_id=bgm_id,
                            )
                        )

        if clip.start_us >= duration_us:
            findings.append(
                BgmQcFinding(
                    severity="warning",
                    code="bgm_past_timeline_end",
                    message=f"BGM 片段 {clip.id} 起点 {clip.start_us / 1e6:.2f}s 超出时间线末尾 {duration_us / 1e6:.2f}s",
                    clip_id=clip.id,
                    bgm_id=bgm_id,
                )
            )

        clip_end = clip.start_us + audio_clip_length_us(clip)
        if prev_id is not None and clip.start_us < prev_end:
            findings.append(
                BgmQcFinding(
                    severity="error",
                    code="bgm_overlap",
                    message=f"BGM 片段 {clip.id} 与 {prev_id} 在 {clip.start_us / 1e6:.2f}s 处重叠",
                    clip_id=clip.id,
                    bgm_id=bgm_id,
                )
            )
        prev_end = max(prev_end, clip_end)
        prev_id = clip.id

    return tuple(findings)


async def audit_exported_audio(
    ffmpeg: str,
    media_path: Path,
    *,
    max_true_peak_dbtp: float = -0.8,
    min_lufs: float = -28.0,
    max_lufs: float = -10.0,
    silence_threshold_db: float = -50.0,
    max_silence_seconds: float = 5.0,
    spawn: Spawner | None = None,
) -> ExportAudioQcReport:
    """对导出的成片 MP4 执行音视频完整性、响度、True Peak 与异常静音检查。"""
    findings: list[BgmQcFinding] = []
    try:
        probe = await probe_media(media_path, spawn=spawn)
    except MediaProbeError as exc:
        findings.append(BgmQcFinding("error", "media_unreadable", f"导出文件无法解码探测：{exc}"))
        return ExportAudioQcReport(False, False, False, None, None, None, None, (), tuple(findings))

    video = probe.first_stream("video")
    audio = probe.first_stream("audio")
    has_video = video is not None and (video.duration_seconds or 0) > 0
    has_audio = audio is not None and (audio.duration_seconds or 0) > 0
    duration_s = audio.duration_seconds if audio is not None else (video.duration_seconds if video else None)
    if not has_video or not has_audio:
        findings.append(BgmQcFinding("error", "missing_av_stream", f"导出文件缺少音视频流（video={has_video}, audio={has_audio}）"))
        return ExportAudioQcReport(False, has_video, has_audio, duration_s, None, None, None, (), tuple(findings))

    result = await run_with_deadline(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-nostats",
            *local_file_input(media_path),
            "-vn",
            "-af",
            f"ebur128=peak=true:framelog=quiet,silencedetect=noise={silence_threshold_db}dB:d={max_silence_seconds}",
            "-f",
            "null",
            "-",
        ],
        deadline_seconds=90.0 + (duration_s or 0) * 0.5,
        capture_stderr=True,
        spawn=spawn,
    )
    stderr = result.stderr.decode(errors="replace")
    if result.returncode != 0:
        findings.append(BgmQcFinding("error", "audio_decode_failed", f"音频解码或响度分析失败：{stderr.strip()[-300:]}"))
        return ExportAudioQcReport(False, has_video, has_audio, duration_s, None, None, None, (), tuple(findings))

    m_i = _INTEGRATED_RE.findall(stderr)
    m_tp = _TRUE_PEAK_RE.findall(stderr)
    m_lra = _LRA_RE.findall(stderr)
    integrated = None if not m_i else (-99.0 if m_i[-1] == "-inf" else float(m_i[-1]))
    true_peak = None if not m_tp else (-99.0 if m_tp[-1] == "-inf" else float(m_tp[-1]))
    lra = float(m_lra[-1]) if m_lra else None
    silences = tuple((round(float(end) - float(dur), 2), round(float(dur), 2)) for end, dur in _SILENCE_RE.findall(stderr))

    if integrated is None or integrated <= -70.0:
        findings.append(BgmQcFinding("error", "audio_silent", f"成片音频整体近乎无声（{integrated} LUFS）"))
    elif integrated < min_lufs or integrated > max_lufs:
        findings.append(
            BgmQcFinding("warning", "loudness_out_of_range", f"成片积分响度 {integrated:.1f} LUFS 超出参考范围 [{min_lufs}, {max_lufs}]")
        )
    if true_peak is not None and true_peak > max_true_peak_dbtp:
        findings.append(
            BgmQcFinding("warning", "true_peak_high", f"成片 True Peak {true_peak:.2f} dBTP 超过上限 {max_true_peak_dbtp} dBTP")
        )
    for start_s, dur_s in silences:
        findings.append(
            BgmQcFinding("warning", "unexpected_silence", f"成片在 {start_s:.1f}s 处出现长达 {dur_s:.1f}s 的静音段")
        )

    passed = not any(f.severity == "error" for f in findings)
    return ExportAudioQcReport(
        passed=passed,
        has_video=has_video,
        has_audio=has_audio,
        duration_seconds=round(duration_s, 3) if duration_s is not None else None,
        integrated_lufs=round(integrated, 2) if integrated is not None else None,
        true_peak_dbtp=round(true_peak, 2) if true_peak is not None else None,
        loudness_range_lu=round(lra, 2) if lra is not None else None,
        long_silences=silences,
        findings=tuple(findings),
    )


async def check_drama_final_cut_requirements(
    projects: Any,
    project_name: str,
    *,
    timeline_id: str,
    revision: int,
    narration: Any,
    burn_subtitles: bool,
    allow_no_bgm: bool = True,
    allow_unaligned_subtitles: bool = False,
    require_jianying_license: bool = False,
    timeline_duration_seconds: float | None = None,
    catalog_root: Path | None = None,
) -> None:
    """Enforce mandatory DramaFlow delivery gates before queueing a final-cut or draft render.

    1. Placed BGM clips are ALWAYS audited for existence, digest integrity, range, and license
       (even when ``allow_no_bgm=True``).
    2. Drama episodes must include at least one effective BGM clip overlapping ``[0, duration_us)``
       when the shared BGM catalog is available, unless ``allow_no_bgm=True``.
    3. Burned-subtitle renders must have recorded FunASR forced alignment for every spoken unit
       when alignment is enabled, distinguishing silent units from missing presentations.
    """
    import asyncio

    from dramaflow.speech.subtitle_alignment import alignment_enabled
    from lib.artifacts.version_manager import VersionManager
    from lib.edit_timeline.readout import project_readout
    from lib.edit_timeline.sources import load_episode_script_units, load_episode_sources
    from lib.edit_timeline.store import EditTimelineStore
    from lib.final_cut.basis import video_resource_type_for
    from lib.final_cut.errors import FinalCutError
    from lib.jianying_draft.basis import draft_unit_ids
    from lib.speech.speech_composition import admit_script_unit
    from server.services.presentation.presentation_read_model import (
        PresentationReadModelService,
        PresentationUnavailableError,
    )
    from server.services.presentation.timeline_units import load_episode_items, unit_rendition

    project = await asyncio.to_thread(projects.load_project, project_name)
    project_dir = await asyncio.to_thread(projects.get_project_path, project_name)
    store = await asyncio.to_thread(EditTimelineStore, projects, project_name)
    document = await asyncio.to_thread(store.find, timeline_id)
    target = await asyncio.to_thread(store.read_revision, document, revision)

    if timeline_duration_seconds is not None and timeline_duration_seconds > 0:
        duration_us = round(timeline_duration_seconds * 1_000_000)
    else:
        try:
            script_units = await asyncio.to_thread(load_episode_script_units, projects, project_name, document.episode)
            sources = await load_episode_sources(
                projects, project_name, script_units, {clip.unit_id for clip in target.content.clips}
            )
            duration_us = round(project_readout(document, target, sources).duration * 1_000_000)
        except Exception:
            duration_us = 0

    # Always audit placed BGM clips for integrity & licensing regardless of allow_no_bgm.
    if target.content.audio_clips:
        bgm_findings = await asyncio.to_thread(
            audit_timeline_bgm,
            project_dir,
            project,
            target.content,
            duration_us if duration_us > 0 else 10**12,
            catalog_root=catalog_root,
            require_jianying_license=require_jianying_license,
        )
        errors = [f for f in bgm_findings if f.severity == "error"]
        if errors:
            raise FinalCutError(
                "final_cut_bgm_invalid",
                "时间线 BGM 质检未通过：" + "；".join(f.message for f in errors),
                timeline_id=timeline_id,
                revision=revision,
                findings=[{"code": f.code, "message": f.message, "clip_id": f.clip_id} for f in errors],
            )

    if project.get("content_mode") == "drama" and not allow_no_bgm:
        catalog = await asyncio.to_thread(load_shared_bgm_catalog, catalog_root)
        effective_bgm = [
            clip
            for clip in target.content.audio_clips
            if clip.role == "music" and audio_clip_length_us(clip) > 0 and (duration_us <= 0 or clip.start_us < duration_us)
        ]
        if not effective_bgm and catalog.tracks:
            raise FinalCutError(
                "final_cut_bgm_required",
                "短剧成片尚未添加有效背景音乐（当前无 BGM 或全部片段落在时间线末尾之外）："
                "请先调用 browse_shared_bgm 与 register_shared_bgm 选曲，并通过 edit_timeline 摆放 BGM 后再导出"
                "（若用户明确要求无配乐版，传 allow_no_bgm=true）",
                timeline_id=timeline_id,
                revision=revision,
            )

    if burn_subtitles and alignment_enabled() and not allow_unaligned_subtitles:
        kind, items = await asyncio.to_thread(load_episode_items, projects, project_name, project, document.episode)
        resource_type = video_resource_type_for(kind)
        versions = await asyncio.to_thread(VersionManager, project_dir)
        reader = PresentationReadModelService(projects)
        unaligned: list[str] = []
        missing_presentation: list[str] = []
        for unit_id in draft_unit_ids(target.content, items):
            item = items[unit_id]
            admission = admit_script_unit(kind, item)
            expects_speech = bool(admission.preparation.utterances)
            effective = await asyncio.to_thread(
                unit_rendition, versions, kind=kind, item=item, unit_id=unit_id, narration=narration
            )
            try:
                presented = await reader.materialize_unit(
                    project_name=project_name,
                    resource_type=resource_type,
                    resource_id=unit_id,
                    variant=effective,
                )
            except PresentationUnavailableError:
                if expects_speech:
                    missing_presentation.append(unit_id)
                continue
            pres = presented.presentation
            if pres.subtitles and (pres.alignment_needs_check or pres.timing != "recorded"):
                unaligned.append(unit_id)
        if unaligned or missing_presentation:
            details: list[str] = []
            if unaligned:
                details.append("未完成 FunASR 实音强制对齐：" + "、".join(unaligned))
            if missing_presentation:
                details.append("含对白但呈现数据缺失：" + "、".join(missing_presentation))
            raise FinalCutError(
                "final_cut_subtitles_unaligned",
                "字幕对齐校验未通过（"
                + "；".join(details)
                + "）。请先排查对应单元音频或重对齐后再正式导出（若仅导出审阅版，传 allow_unaligned_subtitles=true）",
                timeline_id=timeline_id,
                revision=revision,
                unit_ids=[*unaligned, *missing_presentation],
            )


__all__ = [
    "BgmQcFinding",
    "ExportAudioQcReport",
    "audit_exported_audio",
    "audit_timeline_bgm",
    "check_drama_final_cut_requirements",
]
