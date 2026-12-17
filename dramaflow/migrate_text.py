"""Audit retired text routes or update an offline, backed-up ArcReel copy."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from dramaflow.preset import SHORT
from lib.config.model_setting_keys import TEXT_BACKEND_SETTING_KEYS
from lib.project.project_manager import ProjectManager

RETIRED = "chatgpt-subscription"


def changes(settings):
    return {
        key: SHORT["default_text_backend"]
        for key in TEXT_BACKEND_SETTING_KEYS
        if str(settings.get(key) or "").partition("/")[0] == RETIRED
    }


def migrate(database: Path, projects: Path, *, apply: bool = False):
    if projects.name != "projects" or projects.is_symlink():
        raise ValueError("Expected the native projects directory")
    if not projects.is_dir():
        raise NotADirectoryError(projects)
    mode = "rw" if apply else "ro"
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=" + mode, uri=True)) as db:
        settings = dict(db.execute("SELECT key, value FROM system_setting"))
        global_changes = changes(settings)
        sessions = db.execute(
            "SELECT engine_kind, status, count(*) FROM agent_sessions WHERE provider_id=? GROUP BY engine_kind, status",
            (RETIRED,),
        ).fetchall()
        pending = {}
        for path in sorted(projects.glob("*/project.json")):
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError(f"Unexpected symlink: {path}")
            if patch := changes(json.loads(path.read_text(encoding="utf-8"))):
                pending[path.parent.name] = list(patch)
        report = {
            "apply": apply,
            "global": list(global_changes),
            "projects": pending,
            "legacy_sessions": sessions,
            "agent_provider_retired": settings.get("agent_default_provider_id") == RETIRED,
        }
        if not apply:
            return report
        if sessions or report["agent_provider_retired"]:
            raise ValueError("Review legacy agent routes before switching text providers")
        manager = ProjectManager(projects.parent)
        for name in pending:
            manager.update_project(name, lambda project: project.update(changes(project)))
        with db:
            for key, value in global_changes.items():
                db.execute("UPDATE system_setting SET value=?, updated_at=CURRENT_TIMESTAMP WHERE key=?", (value, key))
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("projects", type=Path)
    parser.add_argument("--apply", action="store_true", help="Update the offline copy in place")
    args = parser.parse_args()
    print(json.dumps(migrate(args.database, args.projects, apply=args.apply), ensure_ascii=False))
