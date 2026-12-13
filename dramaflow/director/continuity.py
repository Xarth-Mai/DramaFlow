"""Lightweight digital script-supervision and State + Delta continuity model.

Tracks four fact layers (Identity, Scene State, Action State, Narrative State)
across Planned, Observed (bound to video_version + timestamp), and Selected
(bound to real EditTimeline trim range) truth levels without a separate database.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["critical", "major", "minor", "creative"]
SeamType = Literal["independent", "same_scene", "continuous_action", "time_jump", "scene_change"]
TruthLevel = Literal["selected", "observed", "planned"]
ActionPhase = Literal["initial", "contact", "result"]
RepairStage = Literal["asset", "direction", "storyboard", "video", "timeline", "none"]

_POSTURE_REQUIRES_TRANSITION: frozenset[tuple[str, str]] = frozenset(
    {
        ("prone", "standing"),
        ("prone", "seated"),
        ("prone", "sitting"),
        ("lying", "standing"),
        ("lying", "seated"),
        ("lying", "sitting"),
        ("kneeling", "standing"),
        ("crouching", "prone"),
        ("standing", "prone"),
        ("standing", "lying"),
    }
)


class CharacterProportion(BaseModel):
    """Relative stature and age anchor for multi-character co-framing."""

    model_config = ConfigDict(extra="allow")

    character: str
    relative_height: str = ""
    build: str = ""
    age_band: str = ""
    lineup_ref: str | None = None


class SceneSpatialMap(BaseModel):
    """Lightweight Floor Plan / Blocking anchor for one physical set."""

    model_config = ConfigDict(extra="allow")

    scene: str
    entrances: list[str] = Field(default_factory=list)
    landmarks: list[str] = Field(default_factory=list)
    light_source: str = ""
    camera_axis: str = ""
    acoustic_boundary: str = ""
    overhead_ref: str | None = None


class CharacterActionState(BaseModel):
    """Sparse per-character dynamic state; omitted fields inherit from prior state."""

    model_config = ConfigDict(extra="allow")

    wardrobe: str | None = None
    pose: str | None = None
    location: str | None = None
    left_hand: str | None = None
    right_hand: str | None = None
    worn_items: dict[str, str] = Field(default_factory=dict)
    appearance_marks: list[str] | None = None
    emotion: str | None = None
    stillness_lock: bool | None = None


class PropState(BaseModel):
    """Sparse per-prop appearance, custody, and condition state."""

    model_config = ConfigDict(extra="allow")

    appearance: str | None = None
    holder: str | None = None
    location: str | None = None
    visibility: Literal["visible", "concealed", "unknown"] | None = None
    condition: str | None = None
    count: int | None = None


class ContinuityStateSnapshot(BaseModel):
    """Sparse State or Delta snapshot across Scene, Action, and Narrative facts."""

    model_config = ConfigDict(extra="allow")

    scene: str | None = None
    scene_state: dict[str, str] = Field(default_factory=dict)
    characters: dict[str, CharacterActionState] = Field(default_factory=dict)
    props: dict[str, PropState] = Field(default_factory=dict)
    completed_actions: list[str] = Field(default_factory=list)
    character_knowledge: dict[str, list[str]] = Field(default_factory=dict)
    pending_secrets: list[str] = Field(default_factory=list)


class UnitContinuityContract(BaseModel):
    """Minimal per-unit continuity contract (Planned layer)."""

    model_config = ConfigDict(extra="allow")

    unit_id: str
    seam_type: SeamType = "same_scene"
    predecessor: str | None = None
    entry: ContinuityStateSnapshot | None = None
    changes: ContinuityStateSnapshot | None = None
    exit: ContinuityStateSnapshot | None = None
    required_phases: list[ActionPhase] = Field(default_factory=list)
    performed_phases: list[ActionPhase] = Field(default_factory=list)
    wardrobe_change_motivated: bool = False
    perception_cues: dict[str, list[str]] = Field(default_factory=dict)
    replayed_actions: list[str] = Field(default_factory=list)
    intentional_repeats: list[str] = Field(default_factory=list)
    on_screen_speakers: list[str] = Field(default_factory=list)
    silent_on_screen: list[str] = Field(default_factory=list)
    storyboard_prop_traits: dict[str, str] = Field(default_factory=dict)
    stillness_drift_detected: bool = False


class ObservedUnitState(BaseModel):
    """Observed reality bound to a specific generated video version and timestamp."""

    model_config = ConfigDict(extra="allow")

    unit_id: str
    video_version: int = Field(ge=1)
    source_timestamp_s: float | None = Field(default=None, ge=0.0)
    seam_frame_s: float | None = Field(default=None, ge=0.0)
    state: ContinuityStateSnapshot = Field(default_factory=ContinuityStateSnapshot)
    outcome_timestamps_s: dict[str, float] = Field(default_factory=dict)
    notes: str = ""
    confirmed_at: str | None = None


class SelectedUnitState(BaseModel):
    """Confirmed closing state surviving real EditTimeline trims and version binding."""

    model_config = ConfigDict(extra="allow")

    timeline_id: str
    revision: int
    clip_id: str
    unit_id: str
    video_version: int
    source_in_us: int
    source_out_us: int
    exit_state: ContinuityStateSnapshot = Field(default_factory=ContinuityStateSnapshot)
    truth_level: TruthLevel = "selected"


class ContinuityFinding(BaseModel):
    """Deterministic script-supervision finding with severity and earliest repair stage."""

    model_config = ConfigDict(frozen=True)

    severity: Severity
    code: str
    unit_id: str | None = None
    detail: str
    repair_stage: RepairStage = "direction"
    params: dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class EpisodeContinuityLedger(BaseModel):
    """Sparse continuity ledger persisted directly inside episodes/ep_N/direction.json."""

    model_config = ConfigDict(extra="allow")

    initial_state: ContinuityStateSnapshot = Field(default_factory=ContinuityStateSnapshot)
    initial_truth_level: TruthLevel = "planned"
    character_proportions: list[CharacterProportion] = Field(default_factory=list)
    scene_maps: list[SceneSpatialMap] = Field(default_factory=list)
    unit_contracts: list[UnitContinuityContract] = Field(default_factory=list)
    observations: dict[str, ObservedUnitState] = Field(default_factory=dict)
    selected_closing: SelectedUnitState | None = None


def _dedupe_preserve(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def merge_character_state(
    base: CharacterActionState | None,
    delta: CharacterActionState | None,
) -> CharacterActionState:
    if base is None and delta is None:
        return CharacterActionState()
    if base is None:
        assert delta is not None
        return delta.model_copy(deep=True)
    if delta is None:
        return base.model_copy(deep=True)
    merged = base.model_copy(deep=True)
    for field in ("wardrobe", "pose", "location", "left_hand", "right_hand", "emotion", "stillness_lock"):
        val = getattr(delta, field)
        if val is not None:
            setattr(merged, field, val)
    if delta.worn_items:
        merged.worn_items = {**merged.worn_items, **delta.worn_items}
    if delta.appearance_marks is not None:
        merged.appearance_marks = _dedupe_preserve(delta.appearance_marks)
    return merged


def merge_prop_state(base: PropState | None, delta: PropState | None) -> PropState:
    if base is None and delta is None:
        return PropState()
    if base is None:
        assert delta is not None
        return delta.model_copy(deep=True)
    if delta is None:
        return base.model_copy(deep=True)
    merged = base.model_copy(deep=True)
    for field in ("appearance", "holder", "location", "visibility", "condition", "count"):
        val = getattr(delta, field)
        if val is not None:
            setattr(merged, field, val)
    return merged


def merge_state(
    base: ContinuityStateSnapshot,
    delta: ContinuityStateSnapshot | None,
) -> ContinuityStateSnapshot:
    """Apply a sparse Delta onto a base ContinuityStateSnapshot without mutating inputs."""
    if delta is None:
        return base.model_copy(deep=True)
    merged = base.model_copy(deep=True)
    if delta.scene is not None:
        merged.scene = delta.scene
    if delta.scene_state:
        merged.scene_state = {**merged.scene_state, **delta.scene_state}
    for char_name, char_delta in delta.characters.items():
        merged.characters[char_name] = merge_character_state(merged.characters.get(char_name), char_delta)
    for prop_name, prop_delta in delta.props.items():
        merged.props[prop_name] = merge_prop_state(merged.props.get(prop_name), prop_delta)
    if delta.completed_actions:
        merged.completed_actions = _dedupe_preserve([*merged.completed_actions, *delta.completed_actions])
    if delta.character_knowledge:
        knowledge = {k: list(v) for k, v in merged.character_knowledge.items()}
        for char_name, facts in delta.character_knowledge.items():
            knowledge[char_name] = _dedupe_preserve([*knowledge.get(char_name, []), *facts])
        merged.character_knowledge = knowledge
    if delta.pending_secrets:
        merged.pending_secrets = _dedupe_preserve(delta.pending_secrets)
    return merged


def _check_anatomical_consistency(
    unit_id: str,
    prev_state: ContinuityStateSnapshot,
    entry: ContinuityStateSnapshot | None,
    changes: ContinuityStateSnapshot | None,
    findings: list[ContinuityFinding],
) -> None:
    if entry is not None:
        for char_name, expected in entry.characters.items():
            prior = prev_state.characters.get(char_name)
            if prior is None:
                continue
            for item, site in expected.worn_items.items():
                prior_site = prior.worn_items.get(item)
                if prior_site and prior_site != site:
                    findings.append(
                        ContinuityFinding(
                            severity="critical",
                            code="anatomical_side_mismatch",
                            unit_id=unit_id,
                            detail=(
                                f"{unit_id}: {char_name}'s {item} switched from {prior_site} to {site} "
                                "at entry without a recorded transfer"
                            ),
                            repair_stage="direction",
                            params={"character": char_name, "item": item, "expected": prior_site, "actual": site},
                        )
                    )
            for hand_field in ("left_hand", "right_hand"):
                prior_hand = getattr(prior, hand_field)
                entry_hand = getattr(expected, hand_field)
                if prior_hand and entry_hand and prior_hand != entry_hand:
                    findings.append(
                        ContinuityFinding(
                            severity="major",
                            code="anatomical_hand_conflict",
                            unit_id=unit_id,
                            detail=(
                                f"{unit_id}: {char_name}.{hand_field} entered as '{entry_hand}' "
                                f"but predecessor exited as '{prior_hand}'"
                            ),
                            repair_stage="direction",
                            params={
                                "character": char_name,
                                "hand": hand_field,
                                "expected": prior_hand,
                                "actual": entry_hand,
                            },
                        )
                    )
    if changes is not None:
        for char_name, char_delta in changes.characters.items():
            # Self-contradiction: holding own left_wrist with left_hand or right_wrist with right_hand
            if char_delta.left_hand and "left_wrist" in char_delta.left_hand:
                findings.append(
                    ContinuityFinding(
                        severity="critical",
                        code="anatomical_hand_conflict",
                        unit_id=unit_id,
                        detail=f"{unit_id}: {char_name}.left_hand cannot hold own left_wrist ({char_delta.left_hand})",
                        repair_stage="direction",
                        params={"character": char_name, "hand": "left_hand", "value": char_delta.left_hand},
                    )
                )
            if char_delta.right_hand and "right_wrist" in char_delta.right_hand:
                findings.append(
                    ContinuityFinding(
                        severity="critical",
                        code="anatomical_hand_conflict",
                        unit_id=unit_id,
                        detail=f"{unit_id}: {char_name}.right_hand cannot hold own right_wrist ({char_delta.right_hand})",
                        repair_stage="direction",
                        params={"character": char_name, "hand": "right_hand", "value": char_delta.right_hand},
                    )
                )


def _check_wardrobe_and_pose(
    contract: UnitContinuityContract,
    prev_state: ContinuityStateSnapshot,
    next_state: ContinuityStateSnapshot,
    project: Mapping[str, Any] | None,
    findings: list[ContinuityFinding],
) -> None:
    characters_bucket = project.get("characters") if isinstance(project, Mapping) else None
    for char_name, after in next_state.characters.items():
        before = prev_state.characters.get(char_name)
        if before is None:
            continue
        if before.wardrobe and after.wardrobe and before.wardrobe != after.wardrobe:
            if not contract.wardrobe_change_motivated:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="unmotivated_wardrobe_change",
                        unit_id=contract.unit_id,
                        detail=(
                            f"{contract.unit_id}: {char_name} wardrobe changed from '{before.wardrobe}' "
                            f"to '{after.wardrobe}' without wardrobe_change_motivated=true"
                        ),
                        repair_stage="direction",
                        params={"character": char_name, "before": before.wardrobe, "after": after.wardrobe},
                    )
                )
            elif isinstance(characters_bucket, Mapping) and "/" in after.wardrobe:
                base_name, deriv_name = after.wardrobe.split("/", 1)
                base_asset = characters_bucket.get(base_name)
                derivs = base_asset.get("derivatives") if isinstance(base_asset, Mapping) else None
                deriv_names = {
                    str(d.get("name") or "")
                    for d in (derivs if isinstance(derivs, list) else [])
                    if isinstance(d, Mapping)
                }
                if isinstance(base_asset, Mapping) and deriv_name not in deriv_names:
                    findings.append(
                        ContinuityFinding(
                            severity="major",
                            code="unregistered_wardrobe_derivative",
                            unit_id=contract.unit_id,
                            detail=(
                                f"{contract.unit_id}: lasting wardrobe derivative '{after.wardrobe}' "
                                "is not registered on the base character asset"
                            ),
                            repair_stage="asset",
                            params={"character": base_name, "derivative": deriv_name},
                        )
                    )
        if before.pose and after.pose and before.pose != after.pose:
            pair = (before.pose.lower().strip(), after.pose.lower().strip())
            if pair in _POSTURE_REQUIRES_TRANSITION and contract.seam_type == "continuous_action":
                required = set(contract.required_phases or ("initial", "contact", "result"))
                performed = set(contract.performed_phases)
                missing = sorted(required - performed)
                if missing:
                    findings.append(
                        ContinuityFinding(
                            severity="major",
                            code="missing_pose_transition",
                            unit_id=contract.unit_id,
                            detail=(
                                f"{contract.unit_id}: continuous posture change {before.pose} -> {after.pose} "
                                f"for {char_name} is missing action phases: {', '.join(missing)}"
                            ),
                            repair_stage="storyboard",
                            params={
                                "character": char_name,
                                "before_pose": before.pose,
                                "after_pose": after.pose,
                                "missing_phases": missing,
                            },
                        )
                    )


def _check_props_knowledge_and_actions(
    contract: UnitContinuityContract,
    prev_state: ContinuityStateSnapshot,
    next_state: ContinuityStateSnapshot,
    findings: list[ContinuityFinding],
) -> None:
    # 1. Storyboard / unit prop appearance trait admission (e.g. red cap vs blue cap)
    for prop_name, board_trait in contract.storyboard_prop_traits.items():
        established = next_state.props.get(prop_name) or prev_state.props.get(prop_name)
        if established and established.appearance and established.appearance.strip() != board_trait.strip():
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="prop_trait_mismatch",
                    unit_id=contract.unit_id,
                    detail=(
                        f"{contract.unit_id}: storyboard depicts {prop_name} as '{board_trait}', "
                        f"conflicting with established trait '{established.appearance}'"
                    ),
                    repair_stage="storyboard",
                    params={
                        "prop": prop_name,
                        "expected": established.appearance,
                        "actual": board_trait,
                    },
                )
            )
    if contract.entry is not None:
        for prop_name, entry_prop in contract.entry.props.items():
            prior_prop = prev_state.props.get(prop_name)
            if prior_prop is None:
                continue
            if prior_prop.appearance and entry_prop.appearance and prior_prop.appearance != entry_prop.appearance:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="prop_trait_mismatch",
                        unit_id=contract.unit_id,
                        detail=(
                            f"{contract.unit_id}: {prop_name} appearance changed from '{prior_prop.appearance}' "
                            f"to '{entry_prop.appearance}' without cause"
                        ),
                        repair_stage="storyboard",
                        params={"prop": prop_name, "expected": prior_prop.appearance, "actual": entry_prop.appearance},
                    )
                )
            if prior_prop.holder and entry_prop.holder and prior_prop.holder != entry_prop.holder:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="prop_custody_conflict",
                        unit_id=contract.unit_id,
                        detail=(
                            f"{contract.unit_id}: {prop_name} entered held by '{entry_prop.holder}' "
                            f"but predecessor exited held by '{prior_prop.holder}'"
                        ),
                        repair_stage="direction",
                        params={"prop": prop_name, "expected": prior_prop.holder, "actual": entry_prop.holder},
                    )
                )

    # 2. Information / knowledge boundary (e.g. eavesdropping through door requires perception cue)
    for char_name, after_facts in next_state.character_knowledge.items():
        prior_facts = set(prev_state.character_knowledge.get(char_name, ()))
        new_facts = [fact for fact in after_facts if fact not in prior_facts]
        cues = contract.perception_cues.get(char_name, [])
        if new_facts and not cues:
            findings.append(
                ContinuityFinding(
                    severity="critical",
                    code="unmotivated_knowledge_leak",
                    unit_id=contract.unit_id,
                    detail=(
                        f"{contract.unit_id}: {char_name} gained knowledge {new_facts} "
                        "without a recorded perception cue (sight/hearing/dialogue)"
                    ),
                    repair_stage="direction",
                    params={"character": char_name, "facts": new_facts},
                )
            )

    # 3. Repeated completed actions
    prior_completed = set(prev_state.completed_actions)
    allowed_repeats = set(contract.intentional_repeats)
    for action in contract.replayed_actions:
        if action in prior_completed and action not in allowed_repeats:
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="repeated_completed_action",
                    unit_id=contract.unit_id,
                    detail=(
                        f"{contract.unit_id}: action '{action}' was already completed in an earlier unit "
                        "and is not marked as an intentional repeat"
                    ),
                    repair_stage="direction",
                    params={"action": action},
                )
            )

    # 4. Required storyboard key-action phases
    if contract.required_phases:
        missing_phases = [p for p in contract.required_phases if p not in contract.performed_phases]
        if missing_phases:
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="missing_action_phases",
                    unit_id=contract.unit_id,
                    detail=(
                        f"{contract.unit_id}: missing required key-action storyboard phases: "
                        + ", ".join(missing_phases)
                    ),
                    repair_stage="storyboard",
                    params={"missing_phases": missing_phases},
                )
            )


def _check_speech_and_stillness(
    contract: UnitContinuityContract,
    project: Mapping[str, Any] | None,
    unit_script: Mapping[str, Any] | None,
    findings: list[ContinuityFinding],
) -> None:
    # 1. Listener vs speaker conflict (silent listener must keep lips closed)
    overlap = sorted(set(contract.on_screen_speakers) & set(contract.silent_on_screen))
    if overlap:
        findings.append(
            ContinuityFinding(
                severity="major",
                code="listener_speaking_conflict",
                unit_id=contract.unit_id,
                detail=f"{contract.unit_id}: character(s) {', '.join(overlap)} listed as both speaking and silent",
                repair_stage="direction",
                params={"characters": overlap},
            )
        )
    if contract.stillness_drift_detected:
        findings.append(
            ContinuityFinding(
                severity="major",
                code="dialogue_stillness_drift",
                unit_id=contract.unit_id,
                detail=f"{contract.unit_id}: unnatural idle hand/body drift detected during quiet dialogue",
                repair_stage="video",
            )
        )

    # 2. Voice binding check for native drama audio projects
    if not isinstance(project, Mapping):
        return
    if project.get("character_voice_binding") != "reference_audio":
        return
    characters = project.get("characters")
    if not isinstance(characters, Mapping):
        return
    speakers: set[str] = set(contract.on_screen_speakers)
    if isinstance(unit_script, Mapping) and isinstance(unit_script.get("text"), str):
        from dramaflow.director.v3_validation import dialogue_speakers

        speakers.update(dialogue_speakers(unit_script["text"], native_only=True))
    for speaker in sorted(speakers):
        base_name = speaker.split("/", 1)[0]
        asset = characters.get(base_name)
        if not isinstance(asset, Mapping):
            findings.append(
                ContinuityFinding(
                    severity="critical",
                    code="speaker_voice_mismatch",
                    unit_id=contract.unit_id,
                    detail=f"{contract.unit_id}: speaker '{speaker}' is not a registered project character",
                    repair_stage="asset",
                    params={"speaker": speaker},
                )
            )
        elif not asset.get("reference_audio"):
            findings.append(
                ContinuityFinding(
                    severity="critical",
                    code="speaker_voice_mismatch",
                    unit_id=contract.unit_id,
                    detail=f"{contract.unit_id}: speaker '{base_name}' has no confirmed reference_audio bound",
                    repair_stage="asset",
                    params={"speaker": base_name},
                )
            )


def resolve_episode_continuity_states(
    ledger: EpisodeContinuityLedger,
    *,
    project: Mapping[str, Any] | None = None,
    units: Sequence[Mapping[str, Any]] | None = None,
    current_video_versions: Mapping[str, int] | None = None,
) -> tuple[dict[str, ContinuityStateSnapshot], list[ContinuityFinding]]:
    """Resolve inherited State + Delta across an episode and return deterministic findings.

    Prefers current Observed unit state (matching current_video_versions) over Planned
    exit state so downstream units inherit what actually happened on screen.
    """
    findings: list[ContinuityFinding] = []
    resolved: dict[str, ContinuityStateSnapshot] = {}
    versions = dict(current_video_versions or {})
    units_by_id: dict[str, Mapping[str, Any]] = {}
    for item in units or ():
        uid = str(item.get("unit_id") or "")
        if uid:
            units_by_id[uid] = item

    stale_units: set[str] = set()
    for uid, obs in ledger.observations.items():
        current_ver = versions.get(uid)
        if current_ver is not None and current_ver > 0 and obs.video_version != current_ver:
            stale_units.add(uid)
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="stale_unit_observation",
                    unit_id=uid,
                    detail=(
                        f"{uid}: recorded observation is bound to v{obs.video_version}, "
                        f"but current video version is v{current_ver}; re-inspect before trusting seam"
                    ),
                    repair_stage="video",
                    params={"observed_version": obs.video_version, "current_version": current_ver},
                )
            )

    running_state = ledger.initial_state.model_copy(deep=True)
    for idx, contract in enumerate(ledger.unit_contracts):
        pred_id = contract.predecessor or (ledger.unit_contracts[idx - 1].unit_id if idx > 0 else None)
        if pred_id and pred_id in resolved:
            prev_state = resolved[pred_id]
        else:
            prev_state = running_state

        if contract.seam_type == "continuous_action" and pred_id:
            pred_obs = ledger.observations.get(pred_id)
            if pred_id in stale_units:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="dependent_seam_invalidated",
                        unit_id=contract.unit_id,
                        detail=(
                            f"{contract.unit_id}: continuous_action predecessor {pred_id} was regenerated; "
                            "re-verify seam frame before keeping or generating this unit"
                        ),
                        repair_stage="video",
                        params={"predecessor": pred_id},
                    )
                )
            elif pred_obs is None and versions.get(pred_id, 0) > 0:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="continuous_seam_unconfirmed",
                        unit_id=contract.unit_id,
                        detail=(
                            f"{contract.unit_id}: continuous_action seam depends on {pred_id}, "
                            "which has video generated but no confirmed Observed state"
                        ),
                        repair_stage="video",
                        params={"predecessor": pred_id},
                    )
                )

        _check_anatomical_consistency(contract.unit_id, prev_state, contract.entry, contract.changes, findings)

        planned_after = merge_state(prev_state, contract.entry)
        planned_after = merge_state(planned_after, contract.changes)
        if contract.exit is not None:
            planned_after = merge_state(planned_after, contract.exit)

        _check_wardrobe_and_pose(contract, prev_state, planned_after, project, findings)
        _check_props_knowledge_and_actions(contract, prev_state, planned_after, findings)
        _check_speech_and_stillness(contract, project, units_by_id.get(contract.unit_id), findings)

        # Grounded truth: if a current Observed state exists, downstream units inherit Observed reality.
        obs = ledger.observations.get(contract.unit_id)
        if obs is not None and contract.unit_id not in stale_units:
            effective_exit = merge_state(prev_state, obs.state)
        else:
            effective_exit = planned_after

        resolved[contract.unit_id] = effective_exit
        running_state = effective_exit

    return resolved, findings


def _clip_effective_range_us(clip: Any) -> tuple[int, int, bool]:
    """Return (source_in_us, source_out_us, trim_stale) for a ClipView or mapping."""
    source_dur = int(getattr(clip, "source_duration", 0) or 0)
    trim = getattr(clip, "trim", None)
    video_version = getattr(clip, "video_version", None)
    if trim is None:
        return 0, source_dur, False
    basis_version = getattr(trim, "basis_version", None)
    trim_stale = video_version is not None and basis_version is not None and basis_version != video_version
    if trim_stale:
        return 0, source_dur, True
    return int(getattr(trim, "source_in", 0) or 0), int(getattr(trim, "source_out", source_dur) or source_dur), False


def audit_timeline_seams(
    readout: Any,
    ledger: EpisodeContinuityLedger,
    *,
    current_video_versions: Mapping[str, int] | None = None,
) -> tuple[list[ContinuityFinding], SelectedUnitState | None]:
    """Audit real EditTimeline clip seams (source_out/source_in/basis_version) and extract Selected closing state."""
    findings: list[ContinuityFinding] = []
    versions = dict(current_video_versions or {})
    contracts_by_id = {c.unit_id: c for c in ledger.unit_contracts}
    resolved_states, _ = resolve_episode_continuity_states(ledger, current_video_versions=versions)

    clips = list(getattr(readout, "clips", ()) or ())
    timeline = getattr(readout, "timeline", None)
    timeline_id = str(getattr(timeline, "id", "") or "")
    revision = int(getattr(readout, "revision", 0) or 0)

    selected_closing: SelectedUnitState | None = None
    prev_clip_effective_exit: ContinuityStateSnapshot | None = None
    prev_clip_unit_id: str | None = None

    for clip in clips:
        unit_id = str(getattr(clip, "unit_id", "") or "")
        clip_id = str(getattr(clip, "id", "") or "")
        status = str(getattr(clip, "status", "ready") or "ready")
        video_version = getattr(clip, "video_version", None)
        if video_version is None:
            video_version = versions.get(unit_id, 0)
        if status != "ready":
            findings.append(
                ContinuityFinding(
                    severity="critical",
                    code="timeline_clip_not_ready",
                    unit_id=unit_id or None,
                    detail=f"clip {clip_id} ({unit_id}) has status '{status}' on timeline {timeline_id}",
                    repair_stage="timeline",
                    params={"clip_id": clip_id, "status": status},
                )
            )
            continue

        in_us, out_us, trim_stale = _clip_effective_range_us(clip)
        in_s = in_us / 1_000_000.0
        out_s = out_us / 1_000_000.0

        if trim_stale:
            trim = getattr(clip, "trim", None)
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="trim_basis_stale",
                    unit_id=unit_id,
                    detail=(
                        f"clip {clip_id} ({unit_id}) trim was authored on v{getattr(trim, 'basis_version', '?')} "
                        f"but current video is v{video_version}; re-verify cut points"
                    ),
                    repair_stage="timeline",
                    params={
                        "clip_id": clip_id,
                        "basis_version": getattr(trim, "basis_version", None),
                        "current_version": video_version,
                    },
                )
            )

        obs = ledger.observations.get(unit_id)
        contract = contracts_by_id.get(unit_id)
        obs_usable = obs is not None and (video_version == 0 or obs.video_version == video_version)
        if obs is not None and not obs_usable:
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="stale_unit_observation",
                    unit_id=unit_id,
                    detail=(
                        f"clip {clip_id} ({unit_id}) plays v{video_version}, "
                        f"but continuity observation was recorded on v{obs.video_version}"
                    ),
                    repair_stage="video",
                    params={"clip_id": clip_id, "observed_version": obs.video_version, "current_version": video_version},
                )
            )

        clipped_outcomes: list[str] = []
        if obs_usable and obs is not None:
            if obs.source_timestamp_s is not None and (obs.source_timestamp_s < in_s - 0.05 or obs.source_timestamp_s > out_s + 0.05):
                clipped_outcomes.append(f"exit@{obs.source_timestamp_s:.2f}s")
            for outcome_name, ts in obs.outcome_timestamps_s.items():
                if ts < in_s - 0.05 or ts > out_s + 0.05:
                    clipped_outcomes.append(f"{outcome_name}@{ts:.2f}s")

        if clipped_outcomes:
            findings.append(
                ContinuityFinding(
                    severity="major",
                    code="trimmed_outcome_invalidated",
                    unit_id=unit_id,
                    detail=(
                        f"clip {clip_id} ({unit_id}) active range [{in_s:.2f}s, {out_s:.2f}s] "
                        f"cuts off observed outcome(s) {', '.join(clipped_outcomes)}; "
                        "downstream seam must not inherit the trimmed-off state"
                    ),
                    repair_stage="timeline",
                    params={
                        "clip_id": clip_id,
                        "source_in_s": round(in_s, 3),
                        "source_out_s": round(out_s, 3),
                        "clipped_outcomes": clipped_outcomes,
                    },
                )
            )
            # Do NOT inherit trimmed-off outcome: revert to entry/predecessor state instead of obs.state
            base_before = prev_clip_effective_exit or ledger.initial_state
            clip_exit = merge_state(base_before, contract.entry if contract else None)
            truth: TruthLevel = "planned"
        elif obs_usable and obs is not None:
            base_before = prev_clip_effective_exit or ledger.initial_state
            clip_exit = merge_state(base_before, obs.state)
            truth = "selected"
        else:
            clip_exit = deepcopy(resolved_states.get(unit_id) or prev_clip_effective_exit or ledger.initial_state)
            truth = "planned"

        # Seam check against immediately preceding clip on timeline
        if prev_clip_effective_exit is not None and contract is not None and contract.entry is not None:
            _check_anatomical_consistency(unit_id, prev_clip_effective_exit, contract.entry, None, findings)
            if prev_clip_unit_id and contract.seam_type == "continuous_action" and clipped_outcomes:
                findings.append(
                    ContinuityFinding(
                        severity="major",
                        code="seam_cut_mismatch",
                        unit_id=unit_id,
                        detail=(
                            f"timeline seam {prev_clip_unit_id} -> {unit_id} is affected by trimmed outcomes on {unit_id}"
                        ),
                        repair_stage="timeline",
                        params={"from_unit": prev_clip_unit_id, "to_unit": unit_id},
                    )
                )

        prev_clip_effective_exit = clip_exit
        prev_clip_unit_id = unit_id
        selected_closing = SelectedUnitState(
            timeline_id=timeline_id,
            revision=revision,
            clip_id=clip_id,
            unit_id=unit_id,
            video_version=int(video_version or 0),
            source_in_us=in_us,
            source_out_us=out_us,
            exit_state=clip_exit,
            truth_level=truth,
        )

    return findings, selected_closing


__all__ = [
    "ActionPhase",
    "CharacterActionState",
    "CharacterProportion",
    "ContinuityFinding",
    "ContinuityStateSnapshot",
    "EpisodeContinuityLedger",
    "ObservedUnitState",
    "PropState",
    "RepairStage",
    "SceneSpatialMap",
    "SeamType",
    "SelectedUnitState",
    "Severity",
    "TruthLevel",
    "UnitContinuityContract",
    "audit_timeline_seams",
    "merge_character_state",
    "merge_prop_state",
    "merge_state",
    "resolve_episode_continuity_states",
]
