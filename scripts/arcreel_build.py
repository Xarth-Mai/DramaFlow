#!/usr/bin/env python3
"""Reproducible ArcReel assembly, patch verification, testing, image build, and upstream check tool."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_LOCK = ROOT / "upstream.lock"
PATCHES_DIR = ROOT / "patches"
SKILLS_DIR = ROOT / "skills"
PROMPTS_DIR = ROOT / "prompts" / "templates"
STYLE_THUMBNAILS_DIR = ROOT / "presets" / "style-thumbnails"
DEPLOY_UV_LOCK = ROOT / "deploy" / "arcreel" / "uv.lock"
DEFAULT_CACHE_REPO = ROOT / "tmp" / "upstream-cache.git"
DEFAULT_BUILD_DIR = ROOT / "tmp" / "assembled-arcreel"


def _run(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=capture,
        check=False,
    )
    if result.returncode != 0:
        detail = ""
        if capture:
            detail = f"\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(cmd)}{detail}")
    return result


def load_upstream_lock() -> dict[str, str]:
    data = json.loads(UPSTREAM_LOCK.read_text(encoding="utf-8"))
    if not data.get("repository") or not data.get("commit"):
        raise ValueError("upstream.lock must define 'repository' and 'commit'")
    return data


def dramaflow_commit() -> str:
    try:
        out = _run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture=True).stdout.strip()
        dirty = bool(_run(["git", "-C", str(ROOT), "status", "--porcelain"], capture=True).stdout.strip())
        return f"{out}-dirty" if dirty else out
    except RuntimeError:
        return "unknown"


def _ensure_upstream_repo(repo_url: str, commit: str, *, local_reference: Path | None = None) -> Path:
    """Return a Git repo containing the requested upstream commit without touching user worktrees."""
    candidate_local = local_reference or (ROOT / "ArcReel")
    if candidate_local.is_dir() and (candidate_local / ".git").exists():
        check = subprocess.run(
            ["git", "-C", str(candidate_local), "cat-file", "-e", f"{commit}^{{commit}}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if check.returncode == 0:
            return candidate_local

    cache = DEFAULT_CACHE_REPO
    cache.parent.mkdir(parents=True, exist_ok=True)
    if not cache.exists():
        _run(["git", "init", "--bare", str(cache)])
        _run(["git", "-C", str(cache), "remote", "add", "upstream", repo_url])
    check = subprocess.run(
        ["git", "-C", str(cache), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode != 0:
        _run(["git", "-C", str(cache), "fetch", "--depth=1", "upstream", commit])
    return cache


def _extract_clean_tree(git_repo: Path, commit: str, target_dir: Path) -> None:
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    archive = subprocess.Popen(
        ["git", "-C", str(git_repo), "archive", "--format=tar", commit],
        stdout=subprocess.PIPE,
    )
    assert archive.stdout is not None
    extract = subprocess.Popen(
        ["tar", "-xf", "-", "-C", str(target_dir)],
        stdin=archive.stdout,
    )
    archive.stdout.close()
    rc_extract = extract.wait()
    rc_archive = archive.wait()
    if rc_archive != 0 or rc_extract != 0:
        raise RuntimeError(f"Failed to export clean tree for commit {commit}")
    _run(["git", "-C", str(target_dir), "init", "-q"])
    _run(["git", "-C", str(target_dir), "add", "-A"])
    _run(
        [
            "git",
            "-C",
            str(target_dir),
            "-c",
            "user.name=DramaFlow Builder",
            "-c",
            "user.email=builder@dramaflow.local",
            "commit",
            "-q",
            "-m",
            f"upstream baseline {commit}",
        ]
    )


def _assemble_dramaflow_package(target_dir: Path) -> None:
    pkg_dir = target_dir / "packages" / "dramaflow"
    if pkg_dir.exists():
        shutil.rmtree(pkg_dir)
    pkg_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        ROOT / "dramaflow",
        pkg_dir / "dramaflow",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    shutil.copy2(ROOT / "presets" / "drama_short.json", pkg_dir / "dramaflow" / "drama_short.json")
    shutil.copy2(ROOT / "pyproject.toml", pkg_dir / "pyproject.toml")
    shutil.copy2(ROOT / "README.md", pkg_dir / "README.md")


def _parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end == -1:
        return {}
    result: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" in line and not line.startswith(" "):
            key, val = line.split(":", 1)
            result[key.strip()] = val.strip()
    return result


def _assemble_skills(target_dir: Path) -> list[str]:
    skills_root = target_dir / "agent_runtime_profile" / ".agents" / "skills"
    if not skills_root.is_dir():
        raise RuntimeError(f"Upstream skills directory missing: {skills_root}")
    installed: list[str] = []
    for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            raise RuntimeError(f"DramaFlow skill missing SKILL.md: {skill_dir}")
        fm = _parse_frontmatter(skill_md)
        if fm.get("name") != skill_dir.name or not fm.get("description"):
            raise RuntimeError(f"Invalid skill frontmatter in {skill_md}")
        dest = skills_root / skill_dir.name
        if dest.exists():
            raise RuntimeError(f"Skill name collision with upstream skill: {skill_dir.name}")
        shutil.copytree(skill_dir, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        installed.append(skill_dir.name)
    return installed


def _assemble_prompts(target_dir: Path) -> list[str]:
    templates_root = target_dir / "lib" / "prompts" / "prompt_templates" / "templates"
    if not templates_root.is_dir():
        raise RuntimeError(f"Upstream prompt templates directory missing: {templates_root}")
    applied: list[str] = []
    for src in sorted(PROMPTS_DIR.rglob("*.md")):
        rel = src.relative_to(PROMPTS_DIR)
        dest = templates_root / rel
        if rel.parts[0] == "style":
            # Additive DramaFlow curated style templates under style/.
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            applied.append(rel.as_posix())
            continue
        if not dest.is_file():
            raise RuntimeError(f"Prompt override target missing in upstream (contract changed?): {rel}")
        up_fm = _parse_frontmatter(dest)
        df_fm = _parse_frontmatter(src)
        if up_fm.get("id") and df_fm.get("id") and up_fm["id"] != df_fm["id"]:
            raise RuntimeError(f"Prompt template id mismatch for {rel}: upstream={up_fm['id']} vs dramaflow={df_fm['id']}")
        shutil.copy2(src, dest)
        applied.append(rel.as_posix())
    return applied


def _assemble_style_thumbnails(target_dir: Path) -> list[str]:
    if not STYLE_THUMBNAILS_DIR.is_dir():
        return []
    dest_root = target_dir / "frontend" / "public" / "style-thumbnails"
    dest_root.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for src in sorted(STYLE_THUMBNAILS_DIR.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(STYLE_THUMBNAILS_DIR)
        dest = dest_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied.append(rel.as_posix())
    return copied


def _apply_patches(target_dir: Path, *, check_only: bool = False) -> list[str]:
    patch_files = sorted(PATCHES_DIR.glob("*.patch"))
    if not patch_files:
        raise RuntimeError(f"No patches found in {PATCHES_DIR}")
    applied: list[str] = []
    for patch in patch_files:
        # Strict git apply check without fuzz or whitespace coercion.
        try:
            _run(["git", "-C", str(target_dir), "apply", "--check", str(patch)], capture=True)
        except RuntimeError as exc:
            raise RuntimeError(f"Patch conflict in {patch.name}:\n{exc}") from exc
        if not check_only:
            _run(["git", "-C", str(target_dir), "apply", str(patch)], capture=True)
        applied.append(patch.name)
    return applied


def _normalize_permissions(target_dir: Path) -> None:
    """Ensure assembled files and directories are readable by non-root container users."""
    for root, dirs, files in os.walk(target_dir):
        root_path = Path(root)
        if ".git" in root_path.parts:
            dirs[:] = []
            continue
        root_path.chmod(root_path.stat().st_mode | 0o755)
        for name in files:
            path = root_path / name
            if path.is_symlink():
                continue
            mode = path.stat().st_mode
            path.chmod(mode | (0o755 if (mode & 0o100) else 0o644))


def prepare(
    *,
    output_dir: Path,
    commit: str | None = None,
    sync_uv_lock: bool = True,
    refresh_uv_lock: bool = False,
) -> dict[str, object]:
    lock = load_upstream_lock()
    target_commit = commit or lock["commit"]
    git_repo = _ensure_upstream_repo(lock["repository"], target_commit)
    _extract_clean_tree(git_repo, target_commit, output_dir)
    _assemble_dramaflow_package(output_dir)
    skills = _assemble_skills(output_dir)
    prompts = _assemble_prompts(output_dir)
    _assemble_style_thumbnails(output_dir)
    patches = _apply_patches(output_dir, check_only=False)

    if refresh_uv_lock:
        _run(["uv", "lock"], cwd=output_dir)
        DEPLOY_UV_LOCK.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output_dir / "uv.lock", DEPLOY_UV_LOCK)
    elif sync_uv_lock and target_commit == lock["commit"] and DEPLOY_UV_LOCK.is_file():
        shutil.copy2(DEPLOY_UV_LOCK, output_dir / "uv.lock")

    _normalize_permissions(output_dir)

    df_sha = dramaflow_commit()
    dirty_suffix = "-dirty" if df_sha.endswith("-dirty") else ""
    build_id = f"{target_commit[:8]}+df-{df_sha[:8]}{dirty_suffix}"
    metadata = {
        "upstream_repository": lock["repository"],
        "upstream_commit": target_commit,
        "dramaflow_commit": df_sha,
        "build_id": build_id,
        "assembled_at": datetime.now(UTC).isoformat(),
        "skills": skills,
        "prompts": prompts,
        "patches": patches,
    }
    (output_dir / ".dramaflow-build.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def cmd_prepare(args: argparse.Namespace) -> int:
    meta = prepare(
        output_dir=args.output,
        commit=args.commit,
        sync_uv_lock=not args.no_lock,
        refresh_uv_lock=args.refresh_lock,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


def cmd_check_patches(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory(prefix="dramaflow-check-") as tmp:
        out = Path(tmp) / "arcreel"
        meta = prepare(output_dir=out, commit=args.commit, sync_uv_lock=False, refresh_uv_lock=False)
        print(
            f"OK: commit={meta['upstream_commit'][:12]} "
            f"patches={len(meta['patches'])} skills={len(meta['skills'])} prompts={len(meta['prompts'])}"
        )
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    work = args.workdir.resolve()
    if not (work / ".dramaflow-build.json").is_file():
        prepare(output_dir=work, commit=args.commit)
    sync_cmd = ["uv", "sync", "--locked"] if (work / "uv.lock").is_file() and not args.no_locked else ["uv", "sync"]
    _run(sync_cmd, cwd=work)

    # 1. DramaFlow independent package tests
    env = {**os.environ, "ARCREEL_ROOT": str(work), "PYTHONPATH": str(work)}
    _run(
        [str(work / ".venv" / "bin" / "pytest"), "-c", str(ROOT / "pyproject.toml"), str(ROOT / "tests"), "-q"],
        cwd=ROOT,
        env=env,
    )
    # 2. Core ArcReel compatibility tests across every patched boundary
    arc_tests = [
        "tests/unit/lib/backends/audio_backends/test_minimax_audio_backend.py",
        "tests/unit/lib/backends/text_backends/test_openai_responses_text_backend.py",
        "tests/unit/lib/references/test_reference_compression.py",
        "tests/unit/lib/speech/test_speech_presentation.py",
        "tests/unit/lib/speech/test_speech_rate.py",
        "tests/unit/lib/speech/test_subtitle_sentences.py",
        "tests/unit/lib/script/test_script_models.py",
        "tests/unit/lib/script/reference_video/test_reference_video_prompt_render.py",
        "tests/integration/lib/video_review/test_contact_sheet.py",
        "tests/unit/lib/video_review/test_sampling.py",
        "tests/unit/server/routers/agent/test_assistant_routes.py",
        "tests/integration/lib/script/test_blank_script.py",
        "tests/integration/lib/script/test_script_batch_edit.py",
        "tests/integration/lib/generation/test_generation_queue_batches.py",
        "tests/integration/server/services/tasks/test_execute_reference_video_task.py",
        "tests/integration/lib/script/reference_video/test_reference_unit_request_projection.py",
        "tests/integration/server/services/presentation/test_timeline_final_cut.py",
        "tests/integration/server/mcp/test_remote_mcp.py",
        "tests/integration/server/agent_runtime/test_wakeup_delivery.py",
    ]
    _run(["uv", "run", "pytest", *arc_tests, "-q"], cwd=work)
    _run(
        [
            str(work / ".venv" / "bin" / "pytest"),
            "-o",
            "addopts=",
            "packages/arcreel-market-core/tests/endpoint_definition/test_endpoint_definition_validator.py",
            "-q",
        ],
        cwd=work,
        env={**os.environ, "PYTHONPATH": str(work / "packages" / "arcreel-market-core" / "tests")},
    )
    return 0


def cmd_build_image(args: argparse.Namespace) -> int:
    work = args.workdir.resolve()
    meta = prepare(output_dir=work, commit=args.commit, sync_uv_lock=True, refresh_uv_lock=args.refresh_lock)
    _run(["uv", "lock", "--check"], cwd=work)
    tag = args.tag or f"localhost/dramaflow-arcreel:{meta['build_id']}"
    cmd = [
        "podman",
        "build",
        "--file",
        str(work / "Dockerfile"),
        "--build-arg",
        f"BUILD_COMMIT={meta['build_id']}",
        "--label",
        f"org.dramaflow.upstream_commit={meta['upstream_commit']}",
        "--label",
        f"org.dramaflow.commit={meta['dramaflow_commit']}",
        "--label",
        f"org.dramaflow.build_id={meta['build_id']}",
        "-t",
        tag,
        str(work),
    ]
    _run(cmd, cwd=work)
    print(f"BUILT_IMAGE={tag}")
    print(f"BUILD_ID={meta['build_id']}")
    return 0


def cmd_upstream_check(args: argparse.Namespace) -> int:
    lock = load_upstream_lock()
    target_commit = args.commit
    if not target_commit:
        out = _run(["git", "ls-remote", lock["repository"], f"refs/heads/{lock.get('ref', 'main')}"], capture=True).stdout
        target_commit = out.split()[0]
    with tempfile.TemporaryDirectory(prefix="dramaflow-upstream-check-") as tmp:
        out_dir = Path(tmp) / "arcreel"
        meta = prepare(output_dir=out_dir, commit=target_commit, sync_uv_lock=False, refresh_uv_lock=False)
        print(json.dumps({"status": "compatible_patches", **meta}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Assemble a clean ArcReel build tree from upstream.lock + DramaFlow")
    p_prep.add_argument("--output", type=Path, default=DEFAULT_BUILD_DIR)
    p_prep.add_argument("--commit", default=None, help="Override upstream commit SHA")
    p_prep.add_argument("--no-lock", action="store_true", help="Do not copy deploy/arcreel/uv.lock")
    p_prep.add_argument("--refresh-lock", action="store_true", help="Run uv lock and update deploy/arcreel/uv.lock")
    p_prep.set_defaults(func=cmd_prepare)

    p_check = sub.add_parser("check-patches", help="Verify all patches, skills, and prompts on a clean temp tree")
    p_check.add_argument("--commit", default=None, help="Override upstream commit SHA")
    p_check.set_defaults(func=cmd_check_patches)

    p_test = sub.add_parser("test", help="Run DramaFlow and ArcReel compatibility tests on an assembled tree")
    p_test.add_argument("--workdir", type=Path, default=DEFAULT_BUILD_DIR)
    p_test.add_argument("--commit", default=None)
    p_test.add_argument("--no-locked", action="store_true")
    p_test.set_defaults(func=cmd_test)

    p_build = sub.add_parser("build-image", help="Assemble and build a reproducible Podman production image")
    p_build.add_argument("--workdir", type=Path, default=DEFAULT_BUILD_DIR)
    p_build.add_argument("--commit", default=None)
    p_build.add_argument("--tag", default=None)
    p_build.add_argument("--refresh-lock", action="store_true")
    p_build.set_defaults(func=cmd_build_image)

    p_up = sub.add_parser("upstream-check", help="Dry-run assembly and patch compatibility against a candidate upstream SHA")
    p_up.add_argument("--commit", default=None, help="Candidate upstream commit SHA (defaults to remote HEAD)")
    p_up.set_defaults(func=cmd_upstream_check)

    args = parser.parse_args()
    try:
        return args.func(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
