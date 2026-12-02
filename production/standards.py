#!/usr/bin/env python3
"""Inspect and dry-run versioned DramaFlow standards."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from factory import client_from_env, digest, load_standard

STAGES = ("generate_script_plan", "generate_episode_script")


def describe(standard):
    return {"version": standard["version"], "digest": digest(standard), "project": standard["project"]}


def change_summary(base, candidate):
    stages = sorted(base["instructions"].keys() | candidate["instructions"].keys())
    return {
        "base": describe(base),
        "candidate": describe(candidate),
        "project_changed": base["project"] != candidate["project"],
        "changed_stages": [key for key in stages if base["instructions"].get(key) != candidate["instructions"].get(key)],
    }


def contains_text(item, text):
    if isinstance(item, str):
        return text in item
    if isinstance(item, list):
        return any(contains_text(value, text) for value in item)
    if isinstance(item, dict):
        return any(contains_text(value, text) for value in item.values())
    return False


def verify(client, standard, project, stage, episode):
    if not project.startswith(("dramaflow-factory-ab-", "dramaflow-factory-test-")):
        raise ValueError("使用独立的 dramaflow-factory-ab- 或 dramaflow-factory-test- 验收项目")
    instruction = standard["instructions"][stage]
    result = client.tool(stage, {
        "project": project, "episode_id": episode, "instructions": instruction, "dry_run": True,
    })
    if not contains_text(result, instruction):
        raise ValueError("原生 dry_run 返回内容中缺少完整的附加指令")
    return {
        **describe(standard), "project_name": project, "episode": episode, "stage": stage,
        "dry_run": True, "prompt_receipt_digest": digest(result), "instructions_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--active", type=Path, default=ROOT / "production" / "standard.json")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    sub = parser.add_subparsers(dest="cmd", required=True)
    show = sub.add_parser("show")
    show.add_argument("file", type=Path, nargs="?")
    compare = sub.add_parser("compare")
    compare.add_argument("file", type=Path)
    check = sub.add_parser("verify")
    check.add_argument("file", type=Path)
    check.add_argument("--project", required=True)
    check.add_argument("--stage", choices=STAGES, required=True)
    check.add_argument("--episode", type=int, default=1)
    args = parser.parse_args()
    try:
        active = load_standard(args.active)
        candidate = load_standard(args.file) if args.file else active
        if active["version"] == candidate["version"] and active != candidate:
            raise ValueError("不同内容应使用不同的生产标准版本")
        if args.cmd == "show":
            result = {**candidate, "digest": digest(candidate)}
        elif args.cmd == "compare":
            result = change_summary(active, candidate)
        else:
            result = verify(client_from_env(args.env_file), candidate, args.project, args.stage, args.episode)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
