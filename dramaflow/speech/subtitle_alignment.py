"""Lightweight CPU forced-alignment for ArcReel subtitles using FunASR fa-zh.

Formal script text remains the single source of truth for subtitle content.
This module only computes spoken timestamps from actual unit audio, validates
them deterministically, applies pause-aware cue splitting on top of
:mod:`lib.speech.subtitle_sentences`, and caches results by media digest,
spoken text digest, and aligner version.
"""

import itertools
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from unicodedata import normalize

import numpy as np

from lib.infra.content_digest import canonical_json_digest, unprefixed
from lib.infra.ffmpeg import ffmpeg_executable
from lib.infra.json_io import atomic_write_bytes, serialize_json_bytes
from lib.infra.path_safety import safe_join, try_safe_join
from lib.speech.speech_artifact_provenance import SubtitleUtteranceEvidence
from lib.speech.speech_composition import SpeechOwner, SpeechPreparation
from lib.speech.subtitle_sentences import split_subtitle_cues, subtitle_reading_units

logger = logging.getLogger(__name__)

ALIGNER_MODEL_NAME = "fa-zh"
ALIGNER_MODEL_REPO = "iic/speech_timestamp_prediction-v1-16k-offline"
ALIGNER_VERSION = "fa-zh-v1"
SAMPLE_RATE_HZ = 16_000
MICROSECONDS_PER_MILLISECOND = 1_000
MICROSECONDS_PER_SECOND = 1_000_000

_PAUSE_SPLIT_THRESHOLD_US = 350_000
_MIN_CLAUSE_UNITS_PUNCT = 4
_MIN_CLAUSE_UNITS_STRONG = 2
_MAX_FINAL_TOKEN_MS = 450
_MIN_FINAL_TOKEN_MS = 240
_MAX_SINGLE_TOKEN_MS = 1_500
_MIN_AVG_MS_PER_TOKEN = 20

_STAGE_DIRECTION_RE = re.compile(r"[（(【\[][^）)】\]]{1,24}[）)】\]]")
_TOKEN_SCAN_RE = re.compile(
    r"(?P<percent>\d+(?:\.\d+)?%)"
    r"|(?P<number>\d+(?:\.\d+)?)"
    r"|(?P<word>[A-Za-z]+)"
    r"|(?P<cjk>[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff])"
)
_INTERNAL_PAUSE_RE = re.compile(r"(……|——|[，、；：])(?![”’」』）】》)])")

_DIGITS_ZH = "零一二三四五六七八九"
_UNITS_ZH = ("", "十", "百", "千")

_MODEL_LOCK = threading.Lock()
_CACHED_MODEL: Any = None
_CACHED_MODEL_KEY: tuple[str, int] | None = None

AlignmentBackend = Callable[[np.ndarray, str], Sequence[tuple[int, int]]]
AlignmentStatus = Literal["ok", "failed"]


@dataclass(frozen=True, slots=True)
class AlignedTokenSpan:
    """One normalized token mapped back to its exact span in the formal script utterance."""

    token: str
    utterance_index: int
    char_start: int
    char_end: int


@dataclass(frozen=True, slots=True)
class NormalizedAlignmentText:
    """Tokenized alignment input with reversible mapping to formal script utterances."""

    tokens: tuple[AlignedTokenSpan, ...]
    utterance_texts: tuple[str, ...]

    @property
    def model_text(self) -> str:
        return " ".join(span.token for span in self.tokens)


@dataclass(frozen=True, slots=True)
class AlignedCueRecord:
    """One validated, cacheable subtitle cue in source-media microseconds."""

    start_microseconds: int
    duration_microseconds: int
    text: str
    owner: SpeechOwner
    speaker: str | None

    @property
    def end_microseconds(self) -> int:
        return self.start_microseconds + self.duration_microseconds

    def to_dict(self) -> dict[str, object]:
        return {
            "start_microseconds": self.start_microseconds,
            "duration_microseconds": self.duration_microseconds,
            "text": self.text,
            "owner": self.owner.value,
            "speaker": self.speaker,
        }


@dataclass(frozen=True, slots=True)
class AlignmentCacheEntry:
    """Persisted unit alignment outcome keyed by media, spoken text, and aligner version."""

    status: AlignmentStatus
    aligner_version: str
    media_digest: str
    text_digest: str
    cues: tuple[AlignedCueRecord, ...] = ()
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "schema_version": 2,
            "status": self.status,
            "aligner_version": self.aligner_version,
            "media_digest": self.media_digest,
            "text_digest": self.text_digest,
        }
        if self.status == "ok":
            payload["cues"] = [cue.to_dict() for cue in self.cues]
        else:
            payload["error"] = self.error or "alignment_failed"
        return payload


class SubtitleAlignmentError(ValueError):
    """Deterministic validation or execution failure during forced alignment."""


_TRANSIENT_ERROR_MARKERS = (
    "permission denied",
    "no such file or directory",
    "ffmpeg audio extraction failed",
    "funasr runtime unavailable",
    "timed out",
)


def is_transient_alignment_error(error_or_exc: BaseException | str | None) -> bool:
    """Return whether an alignment error reflects a retryable runtime/environment fault."""
    if isinstance(error_or_exc, (OSError, TimeoutError, subprocess.TimeoutExpired)):
        return True
    text = str(error_or_exc or "").lower()
    return any(marker in text for marker in _TRANSIENT_ERROR_MARKERS)


def alignment_enabled() -> bool:
    """Return whether in-process FunASR alignment is enabled in this runtime."""
    raw = os.environ.get("ARCREEL_SUBTITLE_ALIGNMENT", "auto").strip().lower()
    return raw not in {"0", "false", "off", "disabled", "no"}


def alignment_cpu_threads() -> int:
    """Initial CPU thread count for FunASR fa-zh (default 2)."""
    raw = os.environ.get("ARCREEL_SUBTITLE_THREADS", "2").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 2


def alignment_model_dir() -> Path:
    """Persistent directory for FunASR fa-zh weights."""
    explicit = os.environ.get("ARCREEL_SUBTITLE_MODEL_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    data_dir = os.environ.get("ARCREEL_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir).expanduser() / "models" / "funasr"
    return Path.home() / ".cache" / "arcreel" / "models" / "funasr"


def _int_to_zh(value: int) -> str:
    if value == 0:
        return _DIGITS_ZH[0]
    if value < 0:
        return "负" + _int_to_zh(-value)
    if value >= 100_000_000:
        return "".join(_DIGITS_ZH[int(ch)] for ch in str(value))

    def _under_10000(num: int) -> str:
        parts: list[str] = []
        zero_pending = False
        for idx, divisor in enumerate((1000, 100, 10, 1)):
            digit, num = divmod(num, divisor)
            if digit == 0:
                if parts:
                    zero_pending = True
            else:
                if zero_pending:
                    parts.append(_DIGITS_ZH[0])
                    zero_pending = False
                if not (digit == 1 and divisor == 10 and not parts):
                    parts.append(_DIGITS_ZH[digit])
                parts.append(_UNITS_ZH[3 - idx])
        return "".join(parts)

    wan, rest = divmod(value, 10_000)
    if wan == 0:
        return _under_10000(rest)
    if rest == 0:
        return _under_10000(wan) + "万"
    if rest < 1000:
        return _under_10000(wan) + "万零" + _under_10000(rest)
    return _under_10000(wan) + "万" + _under_10000(rest)


def _number_to_zh(raw: str, *, following: str = "") -> str:
    if raw.endswith("%"):
        return "百分之" + _number_to_zh(raw[:-1])
    if "." in raw:
        whole, frac = raw.split(".", 1)
        whole_zh = _int_to_zh(int(whole)) if whole else "零"
        frac_zh = "".join(_DIGITS_ZH[int(ch)] for ch in frac)
        return f"{whole_zh}点{frac_zh}"
    if len(raw) == 4 and (raw.startswith(("19", "20")) and following.startswith("年")):
        return "".join(_DIGITS_ZH[int(ch)] for ch in raw)
    if len(raw) > 1 and raw.startswith("0"):
        return "".join(_DIGITS_ZH[int(ch)] for ch in raw)
    if len(raw) > 8:
        return "".join(_DIGITS_ZH[int(ch)] for ch in raw)
    return _int_to_zh(int(raw))


def _masked_stage_directions(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in _STAGE_DIRECTION_RE.finditer(text)]


def _in_ranges(pos: int, ranges: Sequence[tuple[int, int]]) -> bool:
    return any(start <= pos < end for start, end in ranges)


def normalize_utterances_for_alignment(
    utterances: Sequence[SubtitleUtteranceEvidence],
) -> NormalizedAlignmentText:
    """Normalize formal script utterances for fa-zh while preserving exact source spans."""
    spans: list[AlignedTokenSpan] = []
    texts: list[str] = []
    for u_idx, utterance in enumerate(utterances):
        original = utterance.text
        texts.append(original)
        masked = _masked_stage_directions(original)
        nfkc_text = normalize("NFKC", original)
        # Keep index mapping exact: only use NFKC for digit/ASCII recognition on equal-length spans.
        source_for_scan = nfkc_text if len(nfkc_text) == len(original) else original
        for match in _TOKEN_SCAN_RE.finditer(source_for_scan):
            start, end = match.start(), match.end()
            if _in_ranges(start, masked):
                continue
            kind = match.lastgroup
            piece = match.group()
            if kind == "cjk":
                spans.append(AlignedTokenSpan(piece, u_idx, start, end))
            elif kind == "word":
                spans.append(AlignedTokenSpan(piece.lower(), u_idx, start, end))
            elif kind in {"number", "percent"}:
                following = source_for_scan[end : end + 1]
                spoken_zh = _number_to_zh(piece, following=following)
                spans.extend(AlignedTokenSpan(ch, u_idx, start, end) for ch in spoken_zh)
    return NormalizedAlignmentText(tokens=tuple(spans), utterance_texts=tuple(texts))


def spoken_text_digest(utterances: Sequence[SubtitleUtteranceEvidence]) -> str:
    """Canonical digest of formal spoken utterances used as part of the alignment cache key."""
    return canonical_json_digest([utterance.basis_input() for utterance in utterances])


def alignment_cache_key(
    media_digest: str,
    text_digest: str,
    aligner_version: str = ALIGNER_VERSION,
) -> str:
    """Cache key bound to media bytes, spoken script text, and aligner/model version."""
    return unprefixed(
        canonical_json_digest(
            {
                "media_digest": media_digest,
                "text_digest": text_digest,
                "aligner_version": aligner_version,
            }
        )
    )


def alignment_cache_path(
    project_path: Path,
    media_digest: str,
    text_digest: str,
    aligner_version: str = ALIGNER_VERSION,
) -> Path | None:
    key = alignment_cache_key(media_digest, text_digest, aligner_version)
    return try_safe_join(project_path, f"subtitles/timing/{key}.json")


def read_alignment_cache(
    project_path: Path,
    media_digest: str,
    text_digest: str,
    aligner_version: str = ALIGNER_VERSION,
) -> AlignmentCacheEntry | None:
    """Read a validated v2 alignment cache entry, returning None on miss or corruption."""
    path = alignment_cache_path(project_path, media_digest, text_digest, aligner_version)
    if path is None:
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError, OSError, json.JSONDecodeError:
        return None
    if not isinstance(payload, dict) or payload.get("schema_version") != 2:
        return None
    if (
        payload.get("media_digest") != media_digest
        or payload.get("text_digest") != text_digest
        or payload.get("aligner_version") != aligner_version
    ):
        return None
    status = payload.get("status")
    if status == "failed":
        error = payload.get("error")
        error_text = error if isinstance(error, str) else "alignment_failed"
        if is_transient_alignment_error(error_text):
            return None
        return AlignmentCacheEntry(
            status="failed",
            aligner_version=aligner_version,
            media_digest=media_digest,
            text_digest=text_digest,
            error=error_text,
        )
    if status != "ok":
        return None
    raw_cues = payload.get("cues")
    if not isinstance(raw_cues, list):
        return None
    cues: list[AlignedCueRecord] = []
    for row in raw_cues:
        if not isinstance(row, dict):
            return None
        start = row.get("start_microseconds")
        duration = row.get("duration_microseconds")
        text = row.get("text")
        owner_raw = row.get("owner")
        speaker = row.get("speaker")
        if (
            type(start) is not int
            or type(duration) is not int
            or start < 0
            or duration <= 0
            or not isinstance(text, str)
            or not text
            or owner_raw not in {SpeechOwner.CHARACTER.value, SpeechOwner.NARRATOR.value}
            or (speaker is not None and not isinstance(speaker, str))
        ):
            return None
        cues.append(
            AlignedCueRecord(
                start_microseconds=start,
                duration_microseconds=duration,
                text=text,
                owner=SpeechOwner(owner_raw),
                speaker=speaker,
            )
        )
    return AlignmentCacheEntry(
        status="ok",
        aligner_version=aligner_version,
        media_digest=media_digest,
        text_digest=text_digest,
        cues=tuple(cues),
    )


def write_alignment_cache(project_path: Path, entry: AlignmentCacheEntry) -> Path:
    """Atomically persist an alignment cache record."""
    key = alignment_cache_key(entry.media_digest, entry.text_digest, entry.aligner_version)
    target = safe_join(project_path, f"subtitles/timing/{key}.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(target, serialize_json_bytes(entry.to_dict()))
    return target


def extract_pcm16k_mono(media_path: Path) -> np.ndarray:
    """Decode unit audio stream to 16kHz Mono float32 PCM using bundled ffmpeg."""
    ffmpeg = ffmpeg_executable()
    proc = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file",
            "-i",
            f"file:{media_path}",
            "-vn",
            "-map",
            "0:a:0?",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE_HZ),
            "-f",
            "f32le",
            "-",
        ],
        check=False,
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SubtitleAlignmentError(f"ffmpeg audio extraction failed: {detail or proc.returncode}")
    if not proc.stdout:
        return np.empty(0, dtype=np.float32)
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def _find_local_model_snapshot(cache_dir: Path) -> Path | None:
    """Locate an already-downloaded fa-zh snapshot to avoid hub network calls."""
    direct = cache_dir / "model.pt"
    if direct.is_file() and (cache_dir / "config.yaml").is_file():
        return cache_dir
    for candidate in (
        cache_dir / "models" / "iic--speech_timestamp_prediction-v1-16k-offline" / "snapshots" / "master",
        cache_dir / "hub" / "iic" / "speech_timestamp_prediction-v1-16k-offline",
        cache_dir / "iic" / "speech_timestamp_prediction-v1-16k-offline",
    ):
        if (candidate / "model.pt").is_file() and (candidate / "config.yaml").is_file():
            return candidate
    return None


def _ensure_ffmpeg_on_path(cache_dir: Path) -> None:
    """Ensure an executable ``ffmpeg`` appears on PATH before unreadable dirs like ``/root/.local/bin``.

    FunASR executes ``subprocess.check_output(["ffmpeg", "-version"])`` at import time and only
    catches ``FileNotFoundError``; in non-root containers with ``/root/.local/bin`` on PATH, a
    missing ``ffmpeg`` surfaces as ``PermissionError`` and aborts ``from funasr import AutoModel``.
    """
    if shutil.which("ffmpeg"):
        return
    try:
        bundled = Path(ffmpeg_executable())
    except Exception:
        return
    if not bundled.is_file():
        return
    bin_dir = cache_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shim = bin_dir / "ffmpeg"
    if not shim.exists():
        try:
            shim.symlink_to(bundled)
        except OSError:
            pass
    if shim.exists():
        current_path = os.environ.get("PATH", "")
        bin_str = str(bin_dir)
        parts = [p for p in current_path.split(os.pathsep) if p]
        if bin_str not in parts:
            os.environ["PATH"] = os.pathsep.join([bin_str, *parts])


def _get_fa_model() -> Any:
    """Lazy-load and reuse the FunASR fa-zh FP32 CPU model in-process."""
    global _CACHED_MODEL, _CACHED_MODEL_KEY
    cache_dir = alignment_model_dir()
    threads = alignment_cpu_threads()
    key = (str(cache_dir), threads)
    if _CACHED_MODEL is not None and key == _CACHED_MODEL_KEY:
        return _CACHED_MODEL

    cache_dir.mkdir(parents=True, exist_ok=True)
    _ensure_ffmpeg_on_path(cache_dir)
    if not os.environ.get("MODELSCOPE_CACHE"):
        os.environ["MODELSCOPE_CACHE"] = str(cache_dir)

    try:
        import torch
        from funasr import AutoModel
    except ImportError as exc:
        raise SubtitleAlignmentError(f"FunASR runtime unavailable: {exc}") from exc

    torch.set_num_threads(threads)
    local_snapshot = _find_local_model_snapshot(cache_dir)
    model_arg = str(local_snapshot) if local_snapshot is not None else ALIGNER_MODEL_NAME
    model = AutoModel(
        model=model_arg,
        device="cpu",
        ncpu=threads,
        disable_update=True,
        disable_pbar=True,
        disable_log=True,
    )
    _CACHED_MODEL = model
    _CACHED_MODEL_KEY = key
    return model


def run_fa_zh_inference(audio: np.ndarray, model_text: str) -> tuple[tuple[int, int], ...]:
    """Run FunASR fa-zh under a process-wide lock (concurrency=1, CPU FP32)."""
    with _MODEL_LOCK:
        model = _get_fa_model()
        result = model.generate(input=(audio, model_text), data_type=("sound", "text"))
    if not result or not isinstance(result, list) or not isinstance(result[0], dict):
        raise SubtitleAlignmentError("fa-zh returned empty alignment output")
    raw_timestamps = result[0].get("timestamp")
    if not isinstance(raw_timestamps, list):
        raise SubtitleAlignmentError("fa-zh output missing timestamp list")
    parsed: list[tuple[int, int]] = []
    for entry in raw_timestamps:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise SubtitleAlignmentError("fa-zh timestamp entry has invalid shape")
        start_ms, end_ms = entry[0], entry[1]
        if (
            isinstance(start_ms, bool)
            or isinstance(end_ms, bool)
            or not isinstance(start_ms, (int, float))
            or not isinstance(end_ms, (int, float))
            or not math.isfinite(start_ms)
            or not math.isfinite(end_ms)
        ):
            raise SubtitleAlignmentError("fa-zh timestamp contains non-finite value")
        parsed.append((round(start_ms), round(end_ms)))
    return tuple(parsed)


def validate_and_clamp_token_timestamps(
    raw_timestamps_ms: Sequence[tuple[int, int]],
    expected_count: int,
    *,
    boundary_microseconds: int,
) -> tuple[tuple[int, int], ...]:
    """Validate token timestamps deterministically and clamp fa-zh trailing-tail artifacts."""
    if expected_count <= 0:
        raise SubtitleAlignmentError("no alignable tokens")
    if len(raw_timestamps_ms) != expected_count:
        raise SubtitleAlignmentError(
            f"timestamp count mismatch: got {len(raw_timestamps_ms)}, expected {expected_count}"
        )
    if boundary_microseconds <= 0:
        raise SubtitleAlignmentError("boundary_microseconds must be positive")

    boundary_ms = boundary_microseconds / MICROSECONDS_PER_MILLISECOND
    non_final_durs = [end_ms - start_ms for start_ms, end_ms in raw_timestamps_ms[:-1] if end_ms > start_ms]
    if non_final_durs:
        non_final_durs.sort()
        median_ms = non_final_durs[len(non_final_durs) // 2]
    else:
        median_ms = 220
    median_ms = max(80, min(400, median_ms))
    tail_target_ms = max(_MIN_FINAL_TOKEN_MS, min(_MAX_FINAL_TOKEN_MS, round(median_ms * 1.5)))

    validated: list[tuple[int, int]] = []
    prev_start_us = 0
    for index, (start_ms, end_ms) in enumerate(raw_timestamps_ms):
        if start_ms < 0 or end_ms <= start_ms:
            raise SubtitleAlignmentError(f"invalid token interval at index {index}: ({start_ms}, {end_ms})")
        is_last = index == expected_count - 1
        duration_ms = end_ms - start_ms
        if is_last and duration_ms > max(_MAX_FINAL_TOKEN_MS, round(median_ms * 2.0)):
            end_ms = start_ms + tail_target_ms
        elif not is_last and duration_ms > _MAX_SINGLE_TOKEN_MS:
            next_start_ms = raw_timestamps_ms[index + 1][0]
            capped_ms = start_ms + max(_MAX_FINAL_TOKEN_MS, round(median_ms * 2.5))
            end_ms = min(end_ms, next_start_ms, capped_ms) if next_start_ms > start_ms else min(end_ms, capped_ms)
            if end_ms <= start_ms:
                end_ms = start_ms + tail_target_ms

        if start_ms > boundary_ms + 250:
            raise SubtitleAlignmentError(f"token start {start_ms}ms exceeds media boundary {boundary_ms:.0f}ms")

        start_us = start_ms * MICROSECONDS_PER_MILLISECOND
        end_us = min(end_ms * MICROSECONDS_PER_MILLISECOND, boundary_microseconds)
        if index > 0 and start_us + 50_000 < prev_start_us:
            raise SubtitleAlignmentError(f"non-monotonic token start at index {index}")
        start_us = max(start_us, prev_start_us)
        if start_us >= boundary_microseconds:
            raise SubtitleAlignmentError(f"token start {start_us}us reaches media boundary {boundary_microseconds}us")
        if end_us <= start_us:
            end_us = min(boundary_microseconds, start_us + 20_000)
        if end_us <= start_us:
            raise SubtitleAlignmentError(f"zero-duration token at index {index}")
        validated.append((start_us, end_us))
        prev_start_us = start_us

    total_span_ms = (validated[-1][1] - validated[0][0]) / MICROSECONDS_PER_MILLISECOND
    if expected_count >= 4 and total_span_ms < expected_count * _MIN_AVG_MS_PER_TOKEN:
        raise SubtitleAlignmentError(
            f"abnormally compressed alignment: {expected_count} tokens in {total_span_ms:.0f}ms"
        )
    return tuple(validated)


def _split_cue_on_real_pauses(
    text: str,
    base_offset: int,
    token_spans: Sequence[tuple[AlignedTokenSpan, tuple[int, int]]],
) -> list[tuple[int, int, str]]:
    """Refine one cue by splitting at clause punctuation with a real spoken pause >= 350ms."""
    if len(token_spans) < 2:
        return [(base_offset, base_offset + len(text), text)]

    split_points: list[int] = [0]
    for match in _INTERNAL_PAUSE_RE.finditer(text):
        rel_cut = match.end()
        abs_cut = base_offset + rel_cut
        before = [ts for span, ts in token_spans if span.char_end <= abs_cut]
        after = [ts for span, ts in token_spans if span.char_start >= abs_cut]
        if not before or not after:
            continue
        gap_us = after[0][0] - before[-1][1]
        if gap_us < _PAUSE_SPLIT_THRESHOLD_US:
            continue
        left_chunk = text[split_points[-1] : rel_cut].strip()
        right_chunk = text[rel_cut:].strip()
        min_units = _MIN_CLAUSE_UNITS_STRONG if match.group(1) in {"……", "——"} else _MIN_CLAUSE_UNITS_PUNCT
        if subtitle_reading_units(left_chunk) >= min_units and subtitle_reading_units(right_chunk) >= min_units:
            split_points.append(rel_cut)
    split_points.append(len(text))

    pieces: list[tuple[int, int, str]] = []
    for left, right in itertools.pairwise(split_points):
        raw_piece = text[left:right]
        stripped = raw_piece.strip()
        if not stripped:
            continue
        lead_ws = len(raw_piece) - len(raw_piece.lstrip())
        piece_start = base_offset + left + lead_ws
        piece_end = piece_start + len(stripped)
        pieces.append((piece_start, piece_end, stripped))
    return pieces or [(base_offset, base_offset + len(text), text)]


def _locate_substrings(full_text: str, pieces: Sequence[str]) -> list[tuple[int, int, str]]:
    cursor = 0
    located: list[tuple[int, int, str]] = []
    for piece in pieces:
        idx = full_text.find(piece, cursor)
        if idx < 0:
            raise SubtitleAlignmentError(f"cue piece not found in formal utterance text: {piece!r}")
        located.append((idx, idx + len(piece), piece))
        cursor = idx + len(piece)
    return located


def build_aligned_cues(
    utterances: Sequence[SubtitleUtteranceEvidence],
    normalized: NormalizedAlignmentText,
    token_timestamps_us: Sequence[tuple[int, int]],
    *,
    boundary_microseconds: int,
) -> tuple[AlignedCueRecord, ...]:
    """Map validated token timestamps back to formal script cues with natural pause splitting."""
    if len(normalized.tokens) != len(token_timestamps_us):
        raise SubtitleAlignmentError("normalized token count does not match timestamp count")

    by_utterance: dict[int, list[tuple[AlignedTokenSpan, tuple[int, int]]]] = {}
    for span, ts in zip(normalized.tokens, token_timestamps_us, strict=True):
        by_utterance.setdefault(span.utterance_index, []).append((span, ts))

    cues: list[AlignedCueRecord] = []
    for u_idx, utterance in enumerate(utterances):
        u_tokens = by_utterance.get(u_idx, [])
        if not u_tokens:
            raise SubtitleAlignmentError(f"utterance {u_idx} has no aligned tokens")
        base_pieces = split_subtitle_cues(utterance.text)
        located_base = _locate_substrings(utterance.text, base_pieces)
        refined: list[tuple[int, int, str]] = []
        for start_pos, end_pos, piece_text in located_base:
            piece_tokens = [
                item for item in u_tokens if item[0].char_start >= start_pos and item[0].char_end <= end_pos
            ]
            refined.extend(_split_cue_on_real_pauses(piece_text, start_pos, piece_tokens))

        for start_pos, end_pos, cue_text in refined:
            cue_tokens = [ts for span, ts in u_tokens if span.char_start < end_pos and span.char_end > start_pos]
            if not cue_tokens:
                raise SubtitleAlignmentError(f"cue {cue_text!r} has no aligned tokens")
            cue_start = cue_tokens[0][0]
            cue_end = min(cue_tokens[-1][1], boundary_microseconds)
            if cues:
                cue_start = max(cue_start, cues[-1].end_microseconds)
            if cue_end <= cue_start:
                raise SubtitleAlignmentError(f"cue {cue_text!r} collapsed after monotonic clamp")
            cues.append(
                AlignedCueRecord(
                    start_microseconds=cue_start,
                    duration_microseconds=cue_end - cue_start,
                    text=cue_text,
                    owner=utterance.owner,
                    speaker=utterance.speaker,
                )
            )
    return tuple(cues)


def raw_utterances_from_preparation(preparation: SpeechPreparation) -> tuple[SubtitleUtteranceEvidence, ...]:
    """Extract ordered formal spoken utterances from a speech preparation (dialogue + inner monologue)."""
    values: list[SubtitleUtteranceEvidence] = []
    for utterance in preparation.utterances:
        text = utterance.text.strip()
        if not text:
            continue
        values.append(
            SubtitleUtteranceEvidence(
                owner=utterance.owner,
                speaker=utterance.speaker,
                text=text,
            )
        )
    return tuple(values)


def align_media_subtitles(
    *,
    project_path: Path,
    media_path: Path,
    media_digest: str,
    utterances: Sequence[SubtitleUtteranceEvidence],
    boundary_microseconds: int,
    force: bool = False,
    backend: AlignmentBackend = run_fa_zh_inference,
    audio_extractor: Callable[[Path], np.ndarray] = extract_pcm16k_mono,
) -> AlignmentCacheEntry | None:
    """Align one unit's spoken utterances to its media audio with versioned disk caching.

    Returns ``None`` when the unit has no alignable spoken text (silent unit).
    Returns an :class:`AlignmentCacheEntry` with ``status == "ok"`` or ``"failed"``
    otherwise; alignment failures are cached and never raise to callers.
    """
    if not utterances:
        return None
    normalized = normalize_utterances_for_alignment(utterances)
    if not normalized.tokens:
        return None

    text_digest = spoken_text_digest(utterances)
    if not force:
        cached = read_alignment_cache(project_path, media_digest, text_digest)
        if cached is not None:
            return cached

    try:
        audio = audio_extractor(media_path)
        if audio.size == 0:
            raise SubtitleAlignmentError("selected media has no audio samples")
        raw_timestamps_ms = backend(audio, normalized.model_text)
        token_timestamps_us = validate_and_clamp_token_timestamps(
            raw_timestamps_ms,
            len(normalized.tokens),
            boundary_microseconds=boundary_microseconds,
        )
        cues = build_aligned_cues(
            utterances,
            normalized,
            token_timestamps_us,
            boundary_microseconds=boundary_microseconds,
        )
        entry = AlignmentCacheEntry(
            status="ok",
            aligner_version=ALIGNER_VERSION,
            media_digest=media_digest,
            text_digest=text_digest,
            cues=cues,
        )
    except Exception as exc:
        logger.warning("subtitle alignment failed for media=%s: %s", media_path.name, exc)
        entry = AlignmentCacheEntry(
            status="failed",
            aligner_version=ALIGNER_VERSION,
            media_digest=media_digest,
            text_digest=text_digest,
            error=str(exc) or exc.__class__.__name__,
        )
        if is_transient_alignment_error(exc):
            return entry

    try:
        write_alignment_cache(project_path, entry)
    except OSError:
        logger.warning("failed to persist subtitle alignment cache for media=%s", media_path.name, exc_info=True)
    return entry


__all__ = [
    "ALIGNER_MODEL_NAME",
    "ALIGNER_MODEL_REPO",
    "ALIGNER_VERSION",
    "AlignedCueRecord",
    "AlignedTokenSpan",
    "AlignmentBackend",
    "AlignmentCacheEntry",
    "AlignmentStatus",
    "NormalizedAlignmentText",
    "SubtitleAlignmentError",
    "align_media_subtitles",
    "alignment_cache_key",
    "alignment_cache_path",
    "alignment_cpu_threads",
    "alignment_enabled",
    "alignment_model_dir",
    "build_aligned_cues",
    "extract_pcm16k_mono",
    "is_transient_alignment_error",
    "normalize_utterances_for_alignment",
    "raw_utterances_from_preparation",
    "read_alignment_cache",
    "run_fa_zh_inference",
    "spoken_text_digest",
    "validate_and_clamp_token_timestamps",
    "write_alignment_cache",
]
