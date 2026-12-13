"""Shared fixtures for DramaFlow unit and ArcReel integration tests."""

from __future__ import annotations

import importlib.util
import os
import sys
from collections.abc import Generator
from pathlib import Path

import pytest


def _load_arcreel_http_mock():
    arcreel_root = Path(
        os.environ.get("ARCREEL_ROOT")
        or Path(__file__).resolve().parents[1] / "tmp" / "arcreel-worktree"
    )
    module_path = arcreel_root / "tests" / "http_capture.py"
    spec = importlib.util.spec_from_file_location("_arcreel_http_mock", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load ArcReel http_mock from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["_arcreel_http_mock"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def http_mock() -> Generator:
    module = _load_arcreel_http_mock()
    with module.capture_http() as router:
        yield router
