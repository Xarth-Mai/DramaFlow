"""Native Agent tool declarations for DramaFlow episode direction and digital script supervision."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from dramaflow.director.continuity import (
    ContinuityFinding,
    ContinuityStateSnapshot,
    EpisodeContinuityLedger,
    ObservedUnitState,
    audit_timeline_seams,
    resolve_episode_continuity_states,
)
from dramaflow.director.episode_direction import (
    EpisodeDirectionContext,
    _direction_lock,
    extract_episode_continuity_ledger,
    load_episode_direction,
    record_unit_observation_in_direction,
    save_episode_direction,
)
from lib.artifacts.version_manager import VersionManager
from lib.edit_timeline import EditTimelineError, EditTimelineService
from server.agent_toolset.declaration import BLOCKED, ToolDeclaration, ToolRisk
from server.services.runtime import (
    CallerContext,
    PositiveEpisode,
    ProjectScope,
    Services,
    ToolOutcome,
    ToolRequest,
    tool_problem,
)


class SaveEpisodeDirectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    episode: PositiveEpisode = Field(description="Episode number (1-based).")
    direction: EpisodeDirectionContext = Field(
        description=(
            "Unified episode directing context and optional sparse continuity ledger "
            "(character_proportions, scene_maps, unit_contracts, initial_state, observations, selected_closing)."
        )
    )
    merge: bool = Field(
        default=True,
        description="Merge with existing direction.json (preserving prior observations unless overwritten).",
    )


class RecordUnitObservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    episode: PositiveEpisode = Field(description="Episode number (1-based).")
    unit_id: str = Field(min_length=1, description="Video unit ID, e.g. E1U03.")
    video_version: int | None = Field(
        default=None,
        ge=1,
        description="Observed video version. Omit to bind automatically to the unit's current VersionManager version.",
    )
    source_timestamp_s: float | None = Field(
        default=None,
        ge=0.0,
        description="Timestamp (seconds) inside the unit where the observed exit/key state occurs.",
    )
    seam_frame_s: float | None = Field(
        default=None,
        ge=0.0,
        description="Selected clean seam frame timestamp (seconds) verified via inspect_video_units.",
    )
    state: ContinuityStateSnapshot = Field(
        default_factory=ContinuityStateSnapshot,
        description="Sparse Delta of what actually occurred on screen in this video version.",
    )
    outcome_timestamps_s: dict[str, float] = Field(
        default_factory=dict,
        description="Optional map of key action outcome names to timestamps in seconds (used for timeline trim audit).",
    )
    notes: str = Field(default="", description="Concise script-supervisor observation note.")


class AuditEpisodeContinuityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    episode: PositiveEpisode = Field(description="Episode number (1-based).")
    timeline_id: str | None = Field(
        default=None,
        min_length=1,
        description="Optional EditTimeline ID to audit real cut points (source_in/source_out/basis_version).",
    )
    include_timeline: bool = Field(
        default=True,
        description="When timeline_id is omitted, automatically audit the episode's latest timeline if one exists.",
    )


def _load_episode_script(services: Services, project_name: str, project: dict[str, Any], episode: int) -> dict[str, Any] | None:
    episodes = project.get("episodes")
    if not isinstance(episodes, list):
        return None
    entry = next((ep for ep in episodes if isinstance(ep, dict) and ep.get("episode") == episode), None)
    if not entry or not isinstance(entry.get("script_file"), str) or not entry["script_file"]:
        return None
    try:
        return services.projects.load_script(project_name, entry["script_file"])
    except Exception:
        return None


def _current_versions_for_episode(
    services: Services,
    project_name: str,
    script: dict[str, Any] | None,
    ledger: EpisodeContinuityLedger,
) -> dict[str, int]:
    project_path = services.projects.get_project_path(project_name)
    vm = VersionManager(project_path)
    unit_ids: set[str] = {c.unit_id for c in ledger.unit_contracts} | set(ledger.observations)
    if isinstance(script, dict):
        for item in script.get("video_units") or ():
            if isinstance(item, dict) and item.get("unit_id"):
                unit_ids.add(str(item["unit_id"]))
    return {uid: vm.get_current_version("reference_videos", uid) for uid in sorted(unit_ids)}


def _severity_counts(findings: list[ContinuityFinding]) -> dict[str, int]:
    counts = {"critical": 0, "major": 0, "minor": 0, "creative": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
    return counts


async def handle_save_episode_direction(
    request: ToolRequest[SaveEpisodeDirectionRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome:
    args = request.value
    project_name = scope.project_name
    project_path = services.projects.get_project_path(project_name)

    def _save() -> dict[str, Any]:
        project = services.projects.load_project(project_name)
        script = _load_episode_script(services, project_name, project, args.episode)
        incoming = args.direction.model_dump(mode="json", exclude_none=True)
        with _direction_lock(project_path, args.episode):
            if args.merge:
                existing = load_episode_direction(project_path, args.episode) or {}
                merged = {**existing, **incoming}
                if isinstance(existing.get("continuity"), dict) and isinstance(incoming.get("continuity"), dict):
                    prev_obs = existing["continuity"].get("observations") or {}
                    new_obs = incoming["continuity"].get("observations") or {}
                    merged_cont = {**existing["continuity"], **incoming["continuity"]}
                    merged_cont["observations"] = {**prev_obs, **new_obs}
                    merged["continuity"] = merged_cont
                payload = merged
            else:
                payload = incoming
            saved_path = save_episode_direction(project_path, args.episode, payload)
        ledger = extract_episode_continuity_ledger(payload)
        versions = _current_versions_for_episode(services, project_name, script, ledger)
        units = list(script.get("video_units") or []) if isinstance(script, dict) else []
        _, findings = resolve_episode_continuity_states(
            ledger, project=project, units=units, current_video_versions=versions
        )
        return {
            "episode": args.episode,
            "path": saved_path.relative_to(project_path).as_posix(),
            "unit_contracts": len(ledger.unit_contracts),
            "observations": len(ledger.observations),
            "finding_counts": _severity_counts(findings),
            "findings": [f.to_dict() for f in findings],
        }

    result = await asyncio.to_thread(_save)
    return ToolOutcome(value=result)


async def handle_record_unit_observation(
    request: ToolRequest[RecordUnitObservationRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome:
    args = request.value
    project_name = scope.project_name
    project_path = services.projects.get_project_path(project_name)

    def _record() -> ToolOutcome:
        project = services.projects.load_project(project_name)
        script = _load_episode_script(services, project_name, project, args.episode)
        vm = VersionManager(project_path)
        current_ver = vm.get_current_version("reference_videos", args.unit_id)
        video_version = args.video_version if args.video_version is not None else current_ver
        if video_version <= 0:
            return tool_problem(
                f"Unit {args.unit_id} has no generated reference video version yet; pass video_version explicitly or generate first.",
                code="video_version_missing",
            )
        obs = ObservedUnitState(
            unit_id=args.unit_id,
            video_version=video_version,
            source_timestamp_s=args.source_timestamp_s,
            seam_frame_s=args.seam_frame_s,
            state=args.state,
            outcome_timestamps_s=args.outcome_timestamps_s,
            notes=args.notes,
            confirmed_at=datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        )
        saved_path, ledger = record_unit_observation_in_direction(project_path, args.episode, obs)
        versions = _current_versions_for_episode(services, project_name, script, ledger)
        units = list(script.get("video_units") or []) if isinstance(script, dict) else []
        _, findings = resolve_episode_continuity_states(
            ledger, project=project, units=units, current_video_versions=versions
        )
        return ToolOutcome(
            value={
                "episode": args.episode,
                "unit_id": args.unit_id,
                "video_version": video_version,
                "current_video_version": current_ver,
                "path": saved_path.relative_to(project_path).as_posix(),
                "finding_counts": _severity_counts(findings),
                "findings": [f.to_dict() for f in findings],
            }
        )

    return await asyncio.to_thread(_record)


async def handle_audit_episode_continuity(
    request: ToolRequest[AuditEpisodeContinuityRequest],
    scope: ProjectScope,
    _caller: CallerContext,
    services: Services,
) -> ToolOutcome:
    args = request.value
    project_name = scope.project_name
    project_path = services.projects.get_project_path(project_name)

    def _load_base() -> tuple[dict[str, Any], dict[str, Any] | None, EpisodeContinuityLedger, dict[str, int]]:
        project = services.projects.load_project(project_name)
        script = _load_episode_script(services, project_name, project, args.episode)
        direction = load_episode_direction(project_path, args.episode, script=script)
        ledger = extract_episode_continuity_ledger(direction)
        versions = _current_versions_for_episode(services, project_name, script, ledger)
        return project, script, ledger, versions

    project, script, ledger, versions = await asyncio.to_thread(_load_base)
    units = list(script.get("video_units") or []) if isinstance(script, dict) else []
    resolved, findings = resolve_episode_continuity_states(
        ledger, project=project, units=units, current_video_versions=versions
    )

    timeline_findings: list[ContinuityFinding] = []
    selected_closing = None
    audited_timeline_id = args.timeline_id
    if audited_timeline_id or args.include_timeline:
        tl_service = EditTimelineService(services.projects)
        try:
            if audited_timeline_id is None:
                timelines = await tl_service.list_timelines(project_name, episode=args.episode)
                if timelines:
                    audited_timeline_id = timelines[-1].id
            if audited_timeline_id is not None:
                readout = await tl_service.read(project_name, audited_timeline_id)
                timeline_findings, selected_closing = audit_timeline_seams(
                    readout, ledger, current_video_versions=versions
                )
        except EditTimelineError as exc:
            if args.timeline_id is not None:
                return tool_problem(str(exc), code=exc.code)

    all_findings = [*findings, *timeline_findings]
    return ToolOutcome(
        value={
            "episode": args.episode,
            "timeline_id": audited_timeline_id,
            "unit_contracts": len(ledger.unit_contracts),
            "observations": len(ledger.observations),
            "current_video_versions": versions,
            "finding_counts": _severity_counts(all_findings),
            "findings": [f.to_dict() for f in all_findings],
            "resolved_exit_states": {
                uid: snap.model_dump(mode="json", exclude_none=True) for uid, snap in resolved.items()
            },
            "selected_closing": selected_closing.model_dump(mode="json", exclude_none=True)
            if selected_closing is not None
            else None,
        }
    )


def _direction_summary(result: dict[str, Any]) -> str:
    counts = result.get("finding_counts") or {}
    return (
        f"Episode {result['episode']} direction saved ({result['unit_contracts']} contracts, "
        f"{result['observations']} observations; findings: "
        f"critical={counts.get('critical', 0)}, major={counts.get('major', 0)}, minor={counts.get('minor', 0)})"
    )


def _observation_summary(result: dict[str, Any]) -> str:
    counts = result.get("finding_counts") or {}
    return (
        f"Recorded observation for {result['unit_id']} v{result['video_version']} "
        f"(critical={counts.get('critical', 0)}, major={counts.get('major', 0)})"
    )


def _audit_summary(result: dict[str, Any]) -> str:
    counts = result.get("finding_counts") or {}
    tl = f" timeline={result['timeline_id']}" if result.get("timeline_id") else ""
    return (
        f"Continuity audit ep{result['episode']}{tl}: "
        f"critical={counts.get('critical', 0)}, major={counts.get('major', 0)}, "
        f"minor={counts.get('minor', 0)}, creative={counts.get('creative', 0)}"
    )


SAVE_EPISODE_DIRECTION = ToolDeclaration(
    name="save_episode_direction",
    risk=ToolRisk.EDIT,
    description=(
        "Save or merge unified episode directing context and sparse State+Delta continuity ledger "
        "(character_proportions, scene_maps, unit_contracts, observations, selected_closing) into "
        "episodes/ep_N/direction.json, and immediately run deterministic continuity validation."
    ),
    request_model=SaveEpisodeDirectionRequest,
    migration=BLOCKED,
    domain_key="episode_direction",
    handler=handle_save_episode_direction,
    summary=_direction_summary,
)

RECORD_UNIT_OBSERVATION = ToolDeclaration(
    name="record_unit_observation",
    risk=ToolRisk.EDIT,
    description=(
        "Record the Observed on-screen state of a generated video unit bound to its video_version, "
        "seam_frame_s, and outcome timestamps inside episodes/ep_N/direction.json so downstream "
        "continuous_action seams and next-episode handoffs inherit actual footage rather than unverified plans."
    ),
    request_model=RecordUnitObservationRequest,
    migration=BLOCKED,
    domain_key="episode_continuity",
    handler=handle_record_unit_observation,
    summary=_observation_summary,
)

AUDIT_EPISODE_CONTINUITY = ToolDeclaration(
    name="audit_episode_continuity",
    risk=ToolRisk.READ_ONLY,
    description=(
        "Run deterministic digital script-supervision audit across an episode's State+Delta continuity ledger, "
        "current video versions, and optional EditTimeline cut points (source_in/source_out/basis_version). "
        "Returns graded findings (critical/major/minor/creative) and the confirmed Selected closing state."
    ),
    request_model=AuditEpisodeContinuityRequest,
    migration=BLOCKED,
    domain_key="episode_continuity",
    handler=handle_audit_episode_continuity,
    summary=_audit_summary,
)

CONTINUITY_TOOLS = (
    SAVE_EPISODE_DIRECTION,
    RECORD_UNIT_OBSERVATION,
    AUDIT_EPISODE_CONTINUITY,
)

__all__ = [
    "AUDIT_EPISODE_CONTINUITY",
    "CONTINUITY_TOOLS",
    "RECORD_UNIT_OBSERVATION",
    "SAVE_EPISODE_DIRECTION",
    "AuditEpisodeContinuityRequest",
    "RecordUnitObservationRequest",
    "SaveEpisodeDirectionRequest",
]
