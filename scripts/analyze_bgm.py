#!/usr/bin/env python3
"""Offline CLI to analyze and ingest fixed BGM audio tracks into DramaFlow's shared catalog."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dramaflow.bgm.analysis import ingest_bgm_directory
from dramaflow.bgm.shared_catalog import shared_bgm_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze and ingest BGM tracks into DramaFlow shared catalog.")
    parser.add_argument("--input", required=True, type=Path, help="Directory containing source audio files")
    parser.add_argument(
        "--catalog-dir",
        type=Path,
        default=None,
        help="Target shared BGM directory (defaults to ARCREEL_SHARED_BGM_DIR or <data_root>/global_assets/bgm)",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=None,
        help="Optional JSON mapping filename/stem -> confirmed semantic & license metadata",
    )
    parser.add_argument("--ffmpeg", type=str, default=None, help="Optional explicit ffmpeg binary path")
    args = parser.parse_args(argv)

    if not args.input.is_dir():
        print(f"ERROR: input directory not found: {args.input}", file=sys.stderr)
        return 2

    metadata_map = None
    if args.metadata is not None:
        metadata_map = json.loads(args.metadata.read_text(encoding="utf-8"))
        if not isinstance(metadata_map, dict):
            print("ERROR: --metadata JSON must be an object keyed by filename or stem", file=sys.stderr)
            return 2

    target_dir = args.catalog_dir or shared_bgm_dir()
    catalog, stats = ingest_bgm_directory(
        args.input,
        target_dir,
        metadata_map=metadata_map,
        ffmpeg=args.ffmpeg,
    )
    print(
        json.dumps(
            {
                "catalog_dir": str(target_dir),
                "track_count": catalog.track_count,
                **stats,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
