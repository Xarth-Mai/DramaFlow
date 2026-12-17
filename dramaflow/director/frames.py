"""Optional project-local references carried by a formal video unit."""

import asyncio
import io
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from lib.infra.path_safety import try_safe_join

PRISM_MIN_SHORT_EDGE = 720
DRAW = re.compile(r"^\[Keyframe\][ \t]+(.+)$", re.M)
MARKER = re.compile(r"^\[Keyframe: ([^\]\n]+)\](?=\s+\S)", re.M)
FRAME = re.compile(r"(E[1-9]\d*U\d+)-v([1-9]\d*)-(\d+)us\.png")


def resolve_frame(root: Path, name: str) -> Path | None:
    if not re.fullmatch(r"[\w-]+\.(?:png|jpe?g|webp)", name):
        return None
    if match := FRAME.fullmatch(name):
        from lib.artifacts.version_manager import VersionManager

        versions = VersionManager(root)
        if versions.get_current_version("reference_videos", match[1]) != int(match[2]):
            return None
    return try_safe_join(root, "keyframes", name)


class ExtractFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit_id: str = Field(pattern=r"^E[1-9]\d*U\d+$")
    version: int = Field(strict=True, ge=1)
    at_seconds: float = Field(ge=0, allow_inf_nan=False)


async def extract_frame(request, scope, caller, services):
    from lib.artifacts.version_manager import VersionManager, verify_version_snapshot
    from lib.final_cut.basis import version_snapshot
    from lib.infra.media_probe import probe_video_frame_times
    from lib.material.project_media import save_unversioned_media
    from lib.video_review.contact_sheet import _extract_frames
    from lib.video_review.signals import frame_index_at
    from server.services.runtime import ToolOutcome, ToolProblem

    args = request.value
    root = services.projects.get_project_path(scope.project_name)
    kind = "reference_videos"

    def snapshot():
        versions = VersionManager(root)
        if versions.get_current_version(kind, args.unit_id) != args.version:
            return None
        found = version_snapshot(root, versions, kind, args.unit_id, args.version)
        if found:
            path, record = found
            verify_version_snapshot(kind, args.unit_id, record, path)
            return path
        return None

    video = await asyncio.to_thread(snapshot)
    if video is None:
        return ToolOutcome(problem=ToolProblem("version_not_found", "请核对当前视频版本与本地快照"))
    times = await probe_video_frame_times(video)
    if not times or args.at_seconds > times[-1] + 0.001:
        return ToolOutcome(problem=ToolProblem("time_out_of_range", "请选择实际帧时间"))
    index = frame_index_at(times, args.at_seconds)
    (image,) = await _extract_frames(video, [index])
    name = f"{args.unit_id}-v{args.version}-{round(times[index] * 1_000_000)}us.png"
    def encode():
        from PIL import Image

        scale = max(1, PRISM_MIN_SHORT_EDGE / min(image.size))
        size = tuple(round(edge * scale) for edge in image.size)
        if max(size) > 8192:
            raise ValueError("Unsupported frame aspect ratio")
        data = io.BytesIO()
        image.resize(size, Image.Resampling.LANCZOS).save(data, format="PNG")
        return data.getvalue()

    data = await asyncio.to_thread(encode)
    await save_unversioned_media(
        scope.project_name, root, f"keyframes/{name}", data, session_factory=services.sessions
    )
    return ToolOutcome(value={"reference": f"[Keyframe: {name}]", "at_seconds": times[index]})
