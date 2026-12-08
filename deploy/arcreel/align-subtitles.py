#!/usr/bin/env python3
"""Prepare ArcReel subtitle evidence from an existing video or dub in a local ASR environment."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

import av
import numpy as np
from faster_whisper import WhisperModel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("media", type=Path)
    parser.add_argument("--model", default=os.environ.get("ARCREEL_SUBTITLE_MODEL", "small"))
    parser.add_argument("--language")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    if not args.project_dir.is_dir():
        parser.error("project_dir must already exist")
    with args.media.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    with av.open(str(args.media), options={"protocol_whitelist": "file"}) as container:
        has_audio = bool(container.streams.audio)
    words = []
    segments = ()
    if has_audio:
        model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
        decoded = subprocess.run(
            [
                args.ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", f"file:{args.media}",
                "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "-",
            ],
            check=True,
            capture_output=True,
        )
        segments, _ = model.transcribe(
            np.frombuffer(decoded.stdout, dtype=np.float32).copy(),
            language=args.language,
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,
        )
    for segment in segments:
        for word in segment.words or []:
            start, end = round(word.start * 1_000_000), round(word.end * 1_000_000)
            if end > start and word.word.strip():
                words.append((start, end, word.word))
    with args.media.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise RuntimeError("source media changed during transcription")
    target = args.project_dir / "subtitles" / "timing" / f"{digest}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as stream:
        temporary_path = Path(stream.name)
        try:
            json.dump(words, stream, ensure_ascii=False)
            stream.close()
            os.replace(temporary_path, target)
        finally:
            temporary_path.unlink(missing_ok=True)
    print(target)


if __name__ == "__main__":
    main()
