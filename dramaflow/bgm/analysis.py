"""Offline BGM audio analysis and immutable catalog ingestion for DramaFlow.

Objective metrics (SHA-256 digest, stream metadata, EBU R128 loudness, energy curve,
structural segments/transitions, optional BPM) are computed once per content digest using
FFmpeg and lightweight CPU numpy/librosa processing. Semantic tags and commercial/Jianying
licenses are NEVER guessed from filenames or loudness: unannotated tracks are explicitly
marked ``semantic_status="unconfirmed"`` with fail-closed license flags (``False``).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from dramaflow.bgm.shared_catalog import (
    SHARED_BGM_CATALOG_FILENAME,
    SharedBgmCatalog,
    SharedBgmSegment,
    SharedBgmSource,
    SharedBgmTrack,
    SharedBgmTransition,
    load_shared_bgm_catalog,
)
from lib.infra.ffmpeg import ffmpeg_executable

TARGET_LOUDNESS_LUFS = -16.0
SUPPORTED_AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"})

_INTEGRATED_RE = re.compile(r"Integrated loudness:\s*\n\s*I:\s*(-?\d+(?:\.\d+)?|-inf)\s*LUFS")
_TRUE_PEAK_RE = re.compile(r"True peak:\s*\n\s*Peak:\s*(-?\d+(?:\.\d+)?|-inf)\s*dBFS")
_LRA_RE = re.compile(r"Loudness range:\s*\n\s*LRA:\s*(-?\d+(?:\.\d+)?)\s*LU")
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_AUDIO_STREAM_RE = re.compile(r"Audio:\s*[^,]+,\s*(\d+)\s*Hz,\s*([^,]+)")
_BITRATE_RE = re.compile(r"bitrate:\s*(\d+)\s*kb/s")


def sha256_hex(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _probe_stream_and_loudness(path: Path, ffmpeg: str) -> dict[str, Any]:
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-nostats",
            "-protocol_whitelist",
            "file",
            "-i",
            f"file:{path}",
            "-vn",
            "-af",
            "ebur128=peak=true:framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        check=False,
        capture_output=True,
        timeout=180,
    )
    stderr = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        raise ValueError(f"ffmpeg loudness probe failed for {path.name}: {stderr.strip()[-300:]}")

    dur_m = _DURATION_RE.search(stderr)
    if not dur_m:
        raise ValueError(f"unable to parse duration for {path.name}")
    duration_s = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3))
    if duration_s <= 0:
        raise ValueError(f"non-positive audio duration for {path.name}")

    stream_m = _AUDIO_STREAM_RE.search(stderr)
    sample_rate = int(stream_m.group(1)) if stream_m else 44100
    ch_desc = (stream_m.group(2) if stream_m else "stereo").lower()
    channels = 1 if "mono" in ch_desc else 2
    br_m = _BITRATE_RE.search(stderr)
    bitrate_kbps = int(br_m.group(1)) if br_m else 0

    m_i = _INTEGRATED_RE.findall(stderr)
    m_tp = _TRUE_PEAK_RE.findall(stderr)
    m_lra = _LRA_RE.findall(stderr)
    integrated = -70.0 if (not m_i or m_i[-1] == "-inf") else float(m_i[-1])
    true_peak = -70.0 if (not m_tp or m_tp[-1] == "-inf") else float(m_tp[-1])
    lra = float(m_lra[-1]) if m_lra else 0.0
    if integrated <= -65.0:
        raise ValueError(f"audio track appears silent ({integrated} LUFS): {path.name}")

    return {
        "duration_us": round(duration_s * 1_000_000),
        "duration_seconds": round(duration_s, 2),
        "sample_rate": sample_rate,
        "channels": channels,
        "bitrate_kbps": bitrate_kbps,
        "integrated_lufs": round(integrated, 2),
        "gain_db": round(TARGET_LOUDNESS_LUFS - integrated, 2),
        "loudness_range_lu": round(lra, 2),
        "true_peak_dbtp": round(true_peak, 2),
    }


def _decode_mono_8k(path: Path, ffmpeg: str) -> np.ndarray:
    proc = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file",
            "-i",
            f"file:{path}",
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "f32le",
            "-",
        ],
        check=False,
        capture_output=True,
        timeout=120,
    )
    if proc.returncode != 0 or not proc.stdout:
        return np.empty(0, dtype=np.float32)
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _analyze_structure_and_bpm(
    pcm_8k: np.ndarray,
    duration_seconds: float,
) -> tuple[int | None, str, tuple[SharedBgmSegment, ...], tuple[SharedBgmTransition, ...]]:
    """Detect objective energy curve, structural transitions, segments, and optional BPM."""
    if pcm_8k.size < 8000:
        return (
            None,
            "steady",
            (SharedBgmSegment(start=0.0, end=duration_seconds, description="Full track (objective)"),),
            (),
        )

    sr = 8000
    n_sec = max(1, int(pcm_8k.size // sr))
    frames = pcm_8k[: n_sec * sr].reshape(n_sec, sr)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    rms_db = 20.0 * np.log10(np.maximum(rms, 1e-6))

    # Estimate BPM via librosa if available (CPU-light on 8kHz mono, capped to first 90s).
    bpm: int | None = None
    try:
        import librosa

        sample_slice = pcm_8k[: min(pcm_8k.size, sr * 90)]
        tempo, _ = librosa.beat.beat_track(y=sample_slice, sr=sr)
        tempo_val = float(np.asarray(tempo).reshape(-1)[0]) if np.size(tempo) else 0.0
        if math.isfinite(tempo_val) and 40.0 <= tempo_val <= 220.0:
            bpm = round(tempo_val)
    except Exception:
        bpm = None

    # Classify overall energy trajectory across thirds.
    third = max(1, n_sec // 3)
    e1 = float(np.mean(rms_db[:third]))
    e2 = float(np.mean(rms_db[third : 2 * third])) if n_sec >= 3 else e1
    e3 = float(np.mean(rms_db[2 * third :])) if n_sec >= 3 else e2
    if e3 - e1 >= 3.0:
        curve = "rising"
    elif e1 - e3 >= 3.0:
        curve = "falling"
    elif e2 - max(e1, e3) >= 3.0:
        curve = "arch"
    else:
        curve = "steady"

    # Find significant energy transitions (4-second window delta >= 4.5 dB, min 6s spacing).
    transitions: list[SharedBgmTransition] = []
    cut_points: list[float] = [0.0]
    win = 4
    last_cut = -10.0
    for sec in range(win, n_sec - win + 1):
        before = float(np.mean(rms_db[sec - win : sec]))
        after = float(np.mean(rms_db[sec : sec + win]))
        delta = after - before
        if abs(delta) >= 4.5 and (sec - last_cut) >= 6.0:
            label = "Objective energy rise" if delta > 0 else "Objective energy drop"
            transitions.append(SharedBgmTransition(time=float(sec), description=label))
            cut_points.append(float(sec))
            last_cut = float(sec)
            if len(transitions) >= 6:
                break
    cut_points.append(duration_seconds)

    median_db = float(np.median(rms_db))
    segments: list[SharedBgmSegment] = []
    for start_s, end_s in zip(cut_points, cut_points[1:], strict=False):
        if end_s - start_s < 1.0:
            continue
        i0 = min(n_sec - 1, int(start_s))
        i1 = max(i0 + 1, min(n_sec, int(math.ceil(end_s))))
        seg_db = float(np.mean(rms_db[i0:i1]))
        if seg_db >= median_db + 2.5:
            desc = "Higher-energy section (objective)"
        elif seg_db <= median_db - 2.5:
            desc = "Lower-energy / dialogue-bed section (objective)"
        else:
            desc = "Moderate-energy section (objective)"
        segments.append(SharedBgmSegment(start=round(start_s, 2), end=round(end_s, 2), description=desc))

    if not segments:
        segments.append(SharedBgmSegment(start=0.0, end=duration_seconds, description="Full track (objective)"))
    return bpm, curve, tuple(segments), tuple(transitions)


def analyze_audio_file(
    audio_path: Path,
    *,
    track_id: str,
    rel_file: str,
    metadata: Mapping[str, Any] | None = None,
    ffmpeg: str | None = None,
) -> SharedBgmTrack:
    """Analyze one audio file objectively and merge optional verified semantic/license metadata."""
    ff = ffmpeg or ffmpeg_executable()
    digest = sha256_hex(audio_path)
    metrics = _probe_stream_and_loudness(audio_path, ff)
    pcm = _decode_mono_8k(audio_path, ff)
    bpm, energy_curve, auto_segments, auto_transitions = _analyze_structure_and_bpm(pcm, metrics["duration_seconds"])

    meta = dict(metadata or {})
    raw_source = meta.get("source") if isinstance(meta.get("source"), Mapping) else {}
    source = SharedBgmSource(
        provider=str(raw_source.get("provider") or "local_import"),
        url=str(raw_source.get("url") or ""),
        download_url=str(raw_source.get("download_url") or ""),
        isrc=raw_source.get("isrc") if isinstance(raw_source.get("isrc"), str) else None,
        license_type=str(raw_source.get("license_type") or "unverified"),
        license_url=str(raw_source.get("license_url") or ""),
        commercial_allowed=bool(raw_source.get("commercial_allowed", False)),
        jianying_draft_allowed=bool(raw_source.get("jianying_draft_allowed", False)),
        content_id_risk=str(raw_source.get("content_id_risk") or "unknown"),
        attribution_required=bool(raw_source.get("attribution_required", False)),
        attribution_text=str(raw_source.get("attribution_text") or ""),
    )

    has_confirmed_semantics = bool(meta.get("semantic_status") == "confirmed" and meta.get("category") and meta.get("description"))
    semantic_status = "confirmed" if has_confirmed_semantics else "unconfirmed"
    segments = (
        tuple(SharedBgmSegment.model_validate(s) for s in meta["segments"])
        if isinstance(meta.get("segments"), list) and meta["segments"]
        else auto_segments
    )
    transitions = (
        tuple(SharedBgmTransition.model_validate(t) for t in meta["key_transitions"])
        if isinstance(meta.get("key_transitions"), list) and meta["key_transitions"]
        else auto_transitions
    )
    raw_loop = meta.get("loop_range")
    loop_range = (
        (float(raw_loop[0]), float(raw_loop[1]))
        if isinstance(raw_loop, (list, tuple)) and len(raw_loop) == 2
        else None
    )

    return SharedBgmTrack(
        id=track_id,
        title=str(meta.get("title") or audio_path.stem),
        artist=str(meta.get("artist") or ""),
        category=str(meta.get("category") or "unclassified"),
        file=rel_file,
        duration_us=metrics["duration_us"],
        duration_seconds=metrics["duration_seconds"],
        content_digest=digest,
        file_size_bytes=audio_path.stat().st_size,
        sample_rate=metrics["sample_rate"],
        channels=metrics["channels"],
        bitrate_kbps=metrics["bitrate_kbps"],
        integrated_lufs=metrics["integrated_lufs"],
        gain_db=metrics["gain_db"],
        loudness_range_lu=metrics["loudness_range_lu"],
        true_peak_dbtp=metrics["true_peak_dbtp"],
        moods=tuple(str(m) for m in meta.get("moods", ())),
        intensity=int(meta.get("intensity", 3)),
        bpm=int(meta["bpm"]) if isinstance(meta.get("bpm"), int) else bpm,
        style=tuple(str(s) for s in meta.get("style", ())),
        instruments=tuple(str(i) for i in meta.get("instruments", ())),
        description=str(meta.get("description") or "Pending semantic audit (objective audio metrics only)"),
        suitable_scenes=tuple(str(s) for s in meta.get("suitable_scenes", ())),
        unsuitable_scenes=tuple(str(s) for s in meta.get("unsuitable_scenes", ())),
        recommended_usage=str(meta.get("recommended_usage") or ""),
        energy_curve=str(meta.get("energy_curve") or energy_curve),
        has_vocals=meta.get("has_vocals") if isinstance(meta.get("has_vocals"), bool) else None,
        dialogue_friendly=meta.get("dialogue_friendly") if isinstance(meta.get("dialogue_friendly"), bool) else None,
        loop_range=loop_range,
        semantic_status=semantic_status,
        segments=segments,
        key_transitions=transitions,
        source=source,
    )


def _next_track_id(existing_ids: set[str]) -> str:
    max_num = 0
    for tid in existing_ids:
        m = re.fullmatch(r"bgm_(\d+)", tid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    candidate = max_num + 1
    while f"bgm_{candidate:03d}" in existing_ids:
        candidate += 1
    return f"bgm_{candidate:03d}"


def ingest_bgm_directory(
    input_dir: Path,
    catalog_root: Path,
    *,
    metadata_map: Mapping[str, Mapping[str, Any]] | None = None,
    ffmpeg: str | None = None,
) -> tuple[SharedBgmCatalog, dict[str, int]]:
    """Batch-ingest audio files into an immutable shared BGM catalog, reusing existing digests."""
    catalog_root.mkdir(parents=True, exist_ok=True)
    tracks_dir = catalog_root / "tracks"
    tracks_dir.mkdir(parents=True, exist_ok=True)

    existing = load_shared_bgm_catalog(catalog_root)
    tracks: list[SharedBgmTrack] = list(existing.tracks)
    by_digest = {t.content_digest: t for t in tracks}
    existing_ids = {t.id for t in tracks}
    stats = {"added": 0, "reused": 0, "skipped": 0}

    meta_lookup = metadata_map or {}
    audio_files = sorted(
        p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_AUDIO_EXTENSIONS
    )
    for audio_path in audio_files:
        digest = sha256_hex(audio_path)
        if digest in by_digest:
            stats["reused"] += 1
            continue
        file_meta = meta_lookup.get(audio_path.name) or meta_lookup.get(audio_path.stem) or {}
        preferred_id = str(file_meta.get("id") or "").strip()
        track_id = preferred_id if (preferred_id and preferred_id not in existing_ids) else _next_track_id(existing_ids)
        rel_file = f"tracks/{track_id}{audio_path.suffix.lower()}"
        dest_path = catalog_root / rel_file
        if audio_path.resolve() != dest_path.resolve():
            shutil.copy2(audio_path, dest_path)
        track = analyze_audio_file(
            dest_path,
            track_id=track_id,
            rel_file=rel_file,
            metadata=file_meta,
            ffmpeg=ffmpeg,
        )
        tracks.append(track)
        by_digest[digest] = track
        existing_ids.add(track_id)
        stats["added"] += 1

    updated = SharedBgmCatalog(
        schema_version=1,
        generated_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        target_loudness_lufs=TARGET_LOUDNESS_LUFS,
        track_count=len(tracks),
        tracks=tuple(tracks),
    )
    catalog_path = catalog_root / SHARED_BGM_CATALOG_FILENAME
    tmp_path = catalog_root / f".{SHARED_BGM_CATALOG_FILENAME}.tmp"
    tmp_path.write_text(json.dumps(updated.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(catalog_path)
    return updated, stats


__all__ = [
    "SUPPORTED_AUDIO_EXTENSIONS",
    "TARGET_LOUDNESS_LUFS",
    "analyze_audio_file",
    "ingest_bgm_directory",
    "sha256_hex",
]
