#!/usr/bin/env python3
"""Prepare ArcReel subtitle evidence from an existing video or dub in a local ASR environment."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from faster_whisper import WhisperModel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("media", type=Path)
    parser.add_argument("--model", default="small")
    parser.add_argument("--language", default="zh")
    args = parser.parse_args()
    if not args.project_dir.is_dir():
        parser.error("project_dir must already exist")
    with args.media.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(args.media), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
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
    words = []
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
