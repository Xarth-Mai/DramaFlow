import json
from pathlib import Path

_path = Path(__file__).with_name("drama_short.json")
if not _path.exists():
    _path = _path.parents[1] / "presets" / _path.name
PRESET = json.loads(_path.read_text(encoding="utf-8"))
SHORT = PRESET["project_settings"]


async def short_defaults(sessions):
    from lib.custom_provider import make_provider_id
    from lib.db.repositories.custom_provider_repo import CustomProviderRepository

    async with sessions() as db:
        providers = await CustomProviderRepository(db).list_providers_with_models()
    settings = {
        key: SHORT[key]
        for key in (
            "character_voice_binding",
            "video_generate_audio",
            "speech_rate_units_per_second",
            "default_text_backend",
        )
    }
    for kind, key in (
        ("video", "video_provider_r2v"),
        ("image", "default_image_backend"),
        ("audio", "voice_design_backend"),
    ):
        spec = PRESET["providers"][kind][0]
        model = spec["voice_design_model"] if kind == "audio" else spec["models"][0]
        matches = [
            f"{make_provider_id(provider.id)}/{model}"
            for provider, models in providers
            if provider.display_name == spec["provider"]
            for candidate in models
            if candidate.is_enabled and candidate.model_id == model
        ]
        if len(matches) == 1:
            settings[key] = matches[0]
    if video := settings.get("video_provider_r2v"):
        settings["model_settings"] = {video: {"resolution": SHORT["preferred_video_resolution"]}}
    return settings
