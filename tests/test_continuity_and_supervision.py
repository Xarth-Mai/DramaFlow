"""Zero-cost regression suite for DramaFlow Continuity & Script Supervision Upgrade.

Covers all 11 historical continuity regression samples plus unified direction loading,
cross-episode Selected/Observed/Planned handoff, and native Agent toolset registration.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from dramaflow.director import (
    CharacterActionState,
    CharacterProportion,
    ContinuityStateSnapshot,
    EpisodeContinuityLedger,
    EpisodeDirectionContext,
    ObservedUnitState,
    PropState,
    SceneSpatialMap,
    SelectedUnitState,
    UnitContinuityContract,
    audit_timeline_seams,
    load_episode_direction,
    record_unit_observation_in_direction,
    resolve_episode_continuity_states,
    save_episode_direction,
    summarize_prior_episode_closing,
    validate_reference_video_units,
)
from lib.episode.episode_source_commands import EpisodeSource
from lib.project.project_manager import ProjectManager
from lib.script.script_writer import ScriptWriter
from server.agent_toolset.toolset import (
    ARCREEL_MCP_TOOL_IDS,
    READ_ONLY_TOOL_IDS,
    REVIEW_ROLE_TOOL_IDS,
    SESSION_ALLOWED_TOOL_IDS,
)


def _make_project(tmp_path: Path) -> tuple[ProjectManager, str]:
    pm = ProjectManager(tmp_path)
    name = "continuity-regression"
    with pm.creating_project(name, content_mode="drama", publish=False):
        pm.create_project_metadata(
            name,
            "连续性回归测试",
            style="写实古风短剧",
            content_mode="drama",
            aspect_ratio="9:16",
            episode_target_duration=75,
            extras={
                "generation_mode": "reference_video",
                "grid_storyboard": True,
                "character_voice_binding": "reference_audio",
                "video_generate_audio": True,
                "speech_rate_units_per_second": 7.0,
            },
        )
    project = pm.load_project(name)
    project["characters"] = {
        "昭昭": {
            "description": "古风小女孩，素布衣",
            "reference_audio": "characters/refs_audio/zz.wav",
            "derivatives": [{"name": "冬装", "description": "棉袄冬装"}],
        },
        "父亲": {
            "description": "中年男子",
            "reference_audio": "characters/refs_audio/father.wav",
        },
        "无声配角": {
            "description": "未绑定音色的角色",
        },
    }
    project["scenes"] = {"内室门外": {"description": "木门紧闭的古风廊道"}}
    project["props"] = {
        "玉镯": {"description": "青玉手镯"},
        "药瓶": {"description": "红盖瓷瓶"},
    }
    project["episodes"] = [
        {"episode": 1, "title": "第一集", "script_file": "episode_1.json"},
        {"episode": 2, "title": "第二集", "script_file": "episode_2.json"},
    ]
    pm.save_project(name, project)
    return pm, name


def test_regression_01_bracelet_anatomical_hand_and_worn_item():
    """Sample 1 (手镯抓握): State+Delta inherits right_wrist bracelet and catches left/right swap."""
    ledger = EpisodeContinuityLedger(
        initial_state=ContinuityStateSnapshot(
            characters={
                "昭昭": CharacterActionState(
                    wardrobe="昭昭/素布衣",
                    pose="standing",
                    left_hand="free",
                    worn_items={"玉镯": "right_wrist"},
                )
            }
        ),
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U01",
                seam_type="independent",
                changes=ContinuityStateSnapshot(
                    characters={"昭昭": CharacterActionState(left_hand="holds_right_wrist")}
                ),
            ),
            UnitContinuityContract(
                unit_id="E1U02",
                seam_type="continuous_action",
                predecessor="E1U01",
                changes=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(pose="crouching")}),
            ),
        ],
    )
    resolved, findings = resolve_episode_continuity_states(ledger)
    assert findings == []
    # Unchanged wardrobe, bracelet site, and left_hand grip are inherited automatically
    assert resolved["E1U02"].characters["昭昭"].wardrobe == "昭昭/素布衣"
    assert resolved["E1U02"].characters["昭昭"].worn_items["玉镯"] == "right_wrist"
    assert resolved["E1U02"].characters["昭昭"].left_hand == "holds_right_wrist"
    assert resolved["E1U02"].characters["昭昭"].pose == "crouching"

    # Now introduce an anatomical flip: bracelet jumps to left_wrist & left_hand holds left_wrist
    bad_ledger = ledger.model_copy(deep=True)
    bad_ledger.unit_contracts.append(
        UnitContinuityContract(
            unit_id="E1U03",
            seam_type="continuous_action",
            predecessor="E1U02",
            entry=ContinuityStateSnapshot(
                characters={"昭昭": CharacterActionState(worn_items={"玉镯": "left_wrist"})}
            ),
            changes=ContinuityStateSnapshot(
                characters={"昭昭": CharacterActionState(left_hand="holds_left_wrist")}
            ),
        )
    )
    _, bad_findings = resolve_episode_continuity_states(bad_ledger)
    codes = {f.code for f in bad_findings}
    assert "anatomical_side_mismatch" in codes
    assert "anatomical_hand_conflict" in codes


def test_regression_02_prone_to_seated_pose_transition():
    """Sample 2 (趴伏转坐起): continuous_action posture jump requires initial/contact/result phases."""
    ledger = EpisodeContinuityLedger(
        initial_state=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(pose="prone")}),
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U02",
                seam_type="continuous_action",
                changes=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(pose="seated")}),
                required_phases=["initial", "contact", "result"],
                performed_phases=["result"],
            )
        ],
    )
    _, findings = resolve_episode_continuity_states(ledger)
    codes = {f.code for f in findings}
    assert "missing_pose_transition" in codes
    assert "missing_action_phases" in codes

    # Supplying all three phases resolves the transition defect
    ledger.unit_contracts[0].performed_phases = ["initial", "contact", "result"]
    _, clean_findings = resolve_episode_continuity_states(ledger)
    assert clean_findings == []


def test_regression_03_eavesdropping_perception_and_acoustic_boundary():
    """Sample 3 (门外偷听): character cannot know a secret without a perception cue."""
    ledger = EpisodeContinuityLedger(
        scene_maps=[
            SceneSpatialMap(
                scene="内室门外",
                entrances=["south_wooden_door"],
                landmarks=["corridor_pillar"],
                light_source="lantern_east",
                camera_axis="corridor_west_to_east",
                acoustic_boundary="closed wooden door allows muffled interior dialogue to be heard outside",
            )
        ],
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U04",
                seam_type="same_scene",
                changes=ContinuityStateSnapshot(character_knowledge={"昭昭": ["father_hidden_identity"]}),
            )
        ],
    )
    _, findings = resolve_episode_continuity_states(ledger)
    assert any(f.code == "unmotivated_knowledge_leak" and f.severity == "critical" for f in findings)

    # Recording the through-door perception cue makes the causal chain valid
    ledger.unit_contracts[0].perception_cues = {"昭昭": ["overheard_father_through_closed_door"]}
    _, clean_findings = resolve_episode_continuity_states(ledger)
    assert clean_findings == []


def test_regression_04_red_cap_to_blue_cap_storyboard_admission():
    """Sample 4 (红盖变蓝盖): storyboard prop appearance mismatch is caught before H3."""
    ledger = EpisodeContinuityLedger(
        initial_state=ContinuityStateSnapshot(props={"药瓶": PropState(appearance="red_cap", holder="昭昭")}),
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U05",
                seam_type="same_scene",
                storyboard_prop_traits={"药瓶": "blue_cap"},
            )
        ],
    )
    _, findings = resolve_episode_continuity_states(ledger)
    assert any(f.code == "prop_trait_mismatch" and f.repair_stage == "storyboard" for f in findings)


def test_regression_05_premature_wardrobe_change_and_derivative(tmp_path: Path):
    """Sample 5 (提前换装): unmotivated wardrobe jump and unregistered derivative are both caught."""
    pm, name = _make_project(tmp_path)
    project = pm.load_project(name)
    ledger = EpisodeContinuityLedger(
        initial_state=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(wardrobe="昭昭/素布衣")}),
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U06",
                seam_type="same_scene",
                changes=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(wardrobe="昭昭/锦袍")}),
                wardrobe_change_motivated=False,
            )
        ],
    )
    _, findings = resolve_episode_continuity_states(ledger, project=project)
    assert any(f.code == "unmotivated_wardrobe_change" for f in findings)

    # Motivated change to an unregistered derivative -> repair_stage="asset"
    ledger.unit_contracts[0].wardrobe_change_motivated = True
    _, deriv_findings = resolve_episode_continuity_states(ledger, project=project)
    assert any(f.code == "unregistered_wardrobe_derivative" and f.repair_stage == "asset" for f in deriv_findings)

    # Motivated change to registered derivative "昭昭/冬装" -> clean
    ledger.unit_contracts[0].changes = ContinuityStateSnapshot(
        characters={"昭昭": CharacterActionState(wardrobe="昭昭/冬装")}
    )
    _, ok_findings = resolve_episode_continuity_states(ledger, project=project)
    assert ok_findings == []


def test_regression_06_dialogue_stillness_and_silent_listener():
    """Sample 6 (对白人物乱动): listener speaking conflict and idle hand/body drift are flagged."""
    ledger = EpisodeContinuityLedger(
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U07",
                seam_type="same_scene",
                on_screen_speakers=["父亲"],
                silent_on_screen=["父亲", "昭昭"],
                stillness_drift_detected=True,
            )
        ]
    )
    _, findings = resolve_episode_continuity_states(ledger)
    codes = {f.code for f in findings}
    assert "listener_speaking_conflict" in codes
    assert "dialogue_stillness_drift" in codes


def test_regression_07_speaker_voice_mismatch(tmp_path: Path):
    """Sample 7 (角色声音错配): speaker without bound reference_audio is flagged critical."""
    pm, name = _make_project(tmp_path)
    project = pm.load_project(name)
    ledger = EpisodeContinuityLedger(
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U08",
                seam_type="same_scene",
                on_screen_speakers=["无声配角"],
            )
        ]
    )
    _, findings = resolve_episode_continuity_states(ledger, project=project)
    assert any(f.code == "speaker_voice_mismatch" and f.severity == "critical" for f in findings)


def test_regression_08_repeated_completed_action():
    """Sample 8 (动作重复): replaying an already-completed action is blocked unless intentional."""
    ledger = EpisodeContinuityLedger(
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U01",
                changes=ContinuityStateSnapshot(completed_actions=["placed_cup_on_table"]),
            ),
            UnitContinuityContract(
                unit_id="E1U02",
                replayed_actions=["placed_cup_on_table"],
            ),
        ]
    )
    _, findings = resolve_episode_continuity_states(ledger)
    assert any(f.code == "repeated_completed_action" for f in findings)

    ledger.unit_contracts[1].intentional_repeats = ["placed_cup_on_table"]
    _, clean_findings = resolve_episode_continuity_states(ledger)
    assert clean_findings == []


def test_regression_09_cross_episode_handoff_selected_observed_planned(tmp_path: Path):
    """Sample 9 (上一集状态变化): cross-episode handoff prefers Selected -> Observed -> Planned and merges direction."""
    pm, name = _make_project(tmp_path)
    project_path = pm.get_project_path(name)
    project = pm.load_project(name)

    ep1_script = {
        "episode": 1,
        "title": "第一集",
        "content_mode": "drama",
        "direction": {
            "arc": "昭昭在门外偷听并握紧玉镯",
            "scenes": [
                {
                    "title": "内室门外",
                    "staging": "木门朝南，东侧灯笼主光",
                    "shots": ["昭昭在木门外握紧右腕上的玉镯。"],
                }
            ],
        },
        "video_units": [
            {
                "unit_id": "E1U01",
                "duration_seconds": 8,
                "source_text": "昭昭在门外握紧右腕上的玉镯。",
                "text": "@[内室门外]，@[昭昭]左手紧握右腕@[玉镯]。\n[Native inner monologue] @[昭昭]{原来如此。}",
            }
        ],
    }
    pm.save_script(name, ep1_script, "episode_1.json")

    # 1. Unified direction merges script["direction"] + direction.json
    ep1_dir = EpisodeDirectionContext(
        narrative_goal="门外听见秘密",
        continuity=EpisodeContinuityLedger(
            character_proportions=[CharacterProportion(character="昭昭", relative_height="waist_high_to_adult")],
            unit_contracts=[
                UnitContinuityContract(
                    unit_id="E1U01",
                    changes=ContinuityStateSnapshot(
                        characters={"昭昭": CharacterActionState(pose="crouching", left_hand="holds_right_wrist")}
                    ),
                )
            ],
        ),
    )
    save_episode_direction(project_path, 1, ep1_dir)
    merged = load_episode_direction(project_path, 1, script=ep1_script)
    assert merged["arc"] == "昭昭在门外偷听并握紧玉镯"
    assert merged["narrative_goal"] == "门外听见秘密"

    # Without Observed or Selected, handoff is Planned
    planned_summary = json.loads(summarize_prior_episode_closing(pm, name, project, 2))
    assert planned_summary["truth_level"] == "planned"
    assert planned_summary["closing_state"]["characters"]["昭昭"]["pose"] == "crouching"

    # 2. Recording Observed state upgrades handoff to Observed (actual footage over plan)
    record_unit_observation_in_direction(
        project_path,
        1,
        ObservedUnitState(
            unit_id="E1U01",
            video_version=1,
            source_timestamp_s=7.6,
            seam_frame_s=7.6,
            state=ContinuityStateSnapshot(
                characters={"昭昭": CharacterActionState(pose="standing_braced", left_hand="holds_right_wrist")}
            ),
        ),
    )
    observed_summary = json.loads(summarize_prior_episode_closing(pm, name, project, 2))
    assert observed_summary["truth_level"] == "observed"
    assert observed_summary["closing_state"]["characters"]["昭昭"]["pose"] == "standing_braced"

    # 3. Recording Selected timeline closing upgrades handoff to Selected
    record_unit_observation_in_direction(
        project_path,
        1,
        ObservedUnitState(
            unit_id="E1U01",
            video_version=1,
            source_timestamp_s=7.6,
            state=ContinuityStateSnapshot(
                characters={"昭昭": CharacterActionState(pose="standing_braced", left_hand="holds_right_wrist")}
            ),
        ),
        selected_closing=SelectedUnitState(
            timeline_id="tl-ep1",
            revision=2,
            clip_id="c1",
            unit_id="E1U01",
            video_version=1,
            source_in_us=0,
            source_out_us=7_000_000,
            exit_state=ContinuityStateSnapshot(
                characters={"昭昭": CharacterActionState(pose="kneeling_at_door", left_hand="holds_right_wrist")}
            ),
            truth_level="selected",
        ),
    )
    selected_summary = json.loads(summarize_prior_episode_closing(pm, name, project, 2))
    assert selected_summary["truth_level"] == "selected"
    assert selected_summary["closing_state"]["characters"]["昭昭"]["pose"] == "kneeling_at_door"

    # 4. ScriptWriter.prompt() injects unified direction + Selected prior closing state
    ep2_script = {
        "episode": 2,
        "title": "第二集",
        "content_mode": "drama",
        "direction": {
            "arc": "第二集推进",
            "scenes": [{"title": "内室门外", "staging": "推门进入内室", "shots": ["昭昭推开木门。"]}],
        },
        "video_units": [],
    }
    pm.save_script(name, ep2_script, "episode_2.json")
    snapshot = EpisodeSource(episode_id=2, text="昭昭推开门。", revision="rev-1", source_kind="novel")
    prompt = ScriptWriter(pm, name, snapshot, task_id="task-ep2", redo=None).prompt()
    assert "第二集推进" in prompt
    assert "kneeling_at_door" in prompt
    assert '"truth_level": "selected"' in prompt


def test_regression_10_video_regeneration_invalidates_observation_and_dependent_seam():
    """Sample 10 (素材重新生成): regenerating v1 -> v2 invalidates Observed state and continuous_action dependent."""
    ledger = EpisodeContinuityLedger(
        unit_contracts=[
            UnitContinuityContract(unit_id="E1U01", seam_type="independent"),
            UnitContinuityContract(unit_id="E1U02", seam_type="continuous_action", predecessor="E1U01"),
            UnitContinuityContract(unit_id="E1U03", seam_type="scene_change", predecessor="E1U02"),
        ],
        observations={
            "E1U01": ObservedUnitState(
                unit_id="E1U01",
                video_version=1,
                source_timestamp_s=7.5,
                state=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(pose="crouching")}),
            )
        },
    )
    # On v1, everything is current
    _, ok_findings = resolve_episode_continuity_states(ledger, current_video_versions={"E1U01": 1, "E1U02": 1})
    assert ok_findings == []

    # After E1U01 is regenerated to v2, E1U01 observation is stale AND continuous_action E1U02 is invalidated
    _, stale_findings = resolve_episode_continuity_states(ledger, current_video_versions={"E1U01": 2, "E1U02": 1})
    by_unit = {(f.unit_id, f.code) for f in stale_findings}
    assert ("E1U01", "stale_unit_observation") in by_unit
    assert ("E1U02", "dependent_seam_invalidated") in by_unit
    # scene_change E1U03 is NOT falsely invalidated
    assert not any(f.unit_id == "E1U03" for f in stale_findings)


@dataclass
class _StubTrim:
    source_in: int
    source_out: int
    basis_version: int


@dataclass
class _StubClip:
    id: str
    unit_id: str
    status: str
    video_version: int
    source_duration: int
    trim: _StubTrim | None = None


def test_regression_11_timeline_trim_cuts_off_observed_outcome():
    """Sample 11 (修改剪辑切点): trimming away an observed outcome blocks inheriting it and flags stale basis."""
    ledger = EpisodeContinuityLedger(
        initial_state=ContinuityStateSnapshot(
            characters={"昭昭": CharacterActionState(left_hand="holds_right_wrist")}
        ),
        unit_contracts=[
            UnitContinuityContract(
                unit_id="E1U01",
                entry=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(left_hand="holds_right_wrist")}),
                changes=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(left_hand="free")}),
            ),
            UnitContinuityContract(
                unit_id="E1U02",
                seam_type="continuous_action",
                predecessor="E1U01",
                entry=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(left_hand="free")}),
            ),
        ],
        observations={
            "E1U01": ObservedUnitState(
                unit_id="E1U01",
                video_version=1,
                source_timestamp_s=8.6,
                outcome_timestamps_s={"released_wrist": 8.6},
                state=ContinuityStateSnapshot(characters={"昭昭": CharacterActionState(left_hand="free")}),
            )
        },
    )
    # Timeline trims E1U01 to [0, 7.5s], cutting off released_wrist@8.6s!
    readout = SimpleNamespace(
        timeline=SimpleNamespace(id="tl-trim-test"),
        revision=3,
        clips=[
            _StubClip(
                id="c1",
                unit_id="E1U01",
                status="ready",
                video_version=1,
                source_duration=10_000_000,
                trim=_StubTrim(source_in=0, source_out=7_500_000, basis_version=1),
            ),
            _StubClip(
                id="c2",
                unit_id="E1U02",
                status="ready",
                video_version=1,
                source_duration=8_000_000,
                trim=None,
            ),
        ],
    )
    findings, selected = audit_timeline_seams(readout, ledger, current_video_versions={"E1U01": 1, "E1U02": 1})
    codes = {f.code for f in findings}
    assert "trimmed_outcome_invalidated" in codes
    # Because E1U01's release was cut off, E1U02 entering with left_hand="free" triggers anatomical_hand_conflict!
    assert "anatomical_hand_conflict" in codes
    assert selected is not None

    # Stale trim basis (trim authored on v1, video regenerated to v2) is also caught
    stale_readout = SimpleNamespace(
        timeline=SimpleNamespace(id="tl-trim-test"),
        revision=3,
        clips=[
            _StubClip(
                id="c1",
                unit_id="E1U01",
                status="ready",
                video_version=2,
                source_duration=10_000_000,
                trim=_StubTrim(source_in=0, source_out=7_500_000, basis_version=1),
            ),
        ],
    )
    stale_findings, _ = audit_timeline_seams(stale_readout, ledger, current_video_versions={"E1U01": 2})
    assert any(f.code == "trim_basis_stale" for f in stale_findings)
    assert any(f.code == "stale_unit_observation" for f in stale_findings)


def test_continuity_tools_registered_and_validate_reference_video_units_signature(tmp_path: Path):
    """Verify native Agent toolset registration and fixed validate_reference_video_units signature."""
    for tool_name in ("save_episode_direction", "record_unit_observation", "audit_episode_continuity"):
        assert tool_name in ARCREEL_MCP_TOOL_IDS
        assert tool_name in SESSION_ALLOWED_TOOL_IDS
    assert "audit_episode_continuity" in READ_ONLY_TOOL_IDS
    assert "audit_episode_continuity" in REVIEW_ROLE_TOOL_IDS
    assert "save_episode_direction" not in READ_ONLY_TOOL_IDS

    pm, name = _make_project(tmp_path)
    project = pm.load_project(name)
    units = [
        {
            "unit_id": "E1U01",
            "duration_seconds": 8,
            "source_text": "昭昭在门外握紧玉镯。",
            "text": "@[内室门外]，@[昭昭]握紧@[玉镯]。\n@[昭昭]{外面有人吗？}",
        }
    ]
    # Must not raise TypeError on segment_boards=True (fixes earlier validate_v3_storyboard_prompt signature mismatch)
    problems = validate_reference_video_units(project, units, source_text="昭昭在门外握紧玉镯。")
    assert problems == []
