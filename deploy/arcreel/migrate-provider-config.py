"""Copy ArcReel v0.38 generation providers to an initialized v0.39 SQLite database."""

from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path
import sqlite3


PROVIDER_TABLES = {
    "provider_config": "id,provider,key,value,is_secret,updated_at",
    "provider_credential": (
        "id,provider,name,api_key,credentials_path,base_url,is_active,created_at,updated_at,access_key,secret_key"
    ),
    "custom_provider": (
        "id,display_name,base_url,api_key,created_at,updated_at,discovery_format,"
        "image_max_workers,video_max_workers,audio_max_workers"
    ),
    "custom_endpoint": "id,definition,kind,schema_version,media_type,display_name,created_at,updated_at",
    "catalog_user_entry": "id,maker,name,media_type,entry,created_at,updated_at,user_created",
    "custom_provider_model": (
        "id,provider_id,model_id,display_name,is_default,is_enabled,created_at,updated_at,resolution,"
        "endpoint,capability_overrides,path_overrides,multiplier,entry_binding"
    ),
}

BUILTIN_MODEL_FIELDS = (
    "enabled", "user_added", "media_type", "multiplier", "entry_binding",
    "capability_overrides", "created_at", "updated_at", "endpoint",
)

MODEL_SETTINGS = (
    "default_text_backend", "text_backend_simple", "text_backend_complex",
    "text_reasoning_effort_simple", "text_reasoning_effort_complex",
    "default_image_backend", "default_image_backend_t2i", "default_image_backend_i2i",
    "default_video_backend", "default_video_backend_i2v", "default_video_backend_r2v",
    "default_audio_backend",
)


def migrate(source: Path, target: Path) -> dict[str, int]:
    if source.samefile(target):
        raise ValueError("Source and target must be different databases")

    with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("ATTACH DATABASE ? AS legacy", (source.resolve().as_uri() + "?mode=ro",))

        with db:
            db.execute("BEGIN IMMEDIATE")
            file_credentials = db.execute(
                "SELECT 1 FROM legacy.provider_credential WHERE coalesce(credentials_path, '') <> '' LIMIT 1"
            )
            if file_credentials.fetchone():
                raise ValueError("Source contains file-backed provider credentials. Migrate their files and settings separately")

            counts = {}
            for table, columns in PROVIDER_TABLES.items():
                if db.execute(f"SELECT 1 FROM main.{table} LIMIT 1").fetchone():
                    raise ValueError(f"Target provider table already contains data: {table}")
                counts[table] = db.execute(
                    f"INSERT INTO main.{table} ({columns}) SELECT {columns} FROM legacy.{table}"
                ).rowcount

            # The target migrations seed models. Match overrides by model identity, not by row ID
            columns = ",".join(("provider_id", "model_id", *BUILTIN_MODEL_FIELDS))
            updates = ",".join(f"{field} = excluded.{field}" for field in BUILTIN_MODEL_FIELDS)
            counts["builtin_provider_model"] = db.execute(
                f"""
                INSERT INTO main.builtin_provider_model ({columns})
                SELECT {columns} FROM legacy.builtin_provider_model WHERE true
                ON CONFLICT (provider_id, model_id) DO UPDATE SET {updates}
                """
            ).rowcount

            placeholders = ",".join("?" for _ in MODEL_SETTINGS)
            counts["model_settings"] = db.execute(
                f"""
                INSERT INTO main.system_setting (key, value, updated_at)
                SELECT key, value, updated_at FROM legacy.system_setting WHERE key IN ({placeholders})
                ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                MODEL_SETTINGS,
            ).rowcount

            if db.execute("PRAGMA main.foreign_key_check").fetchone():
                raise ValueError("Target database has invalid references")

    return counts


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        for name, count in migrate(args.source, args.target).items():
            print(f"{name}: {count}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    except sqlite3.Error as error:
        parser.exit(1, f"SQLite migration rolled back ({error.sqlite_errorname})\n")
