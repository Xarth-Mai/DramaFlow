"""导演镜头分组、时码与 V3 故事板提示词校验（DramaFlow 扩展）。"""

import re
from collections.abc import Collection, Iterable, Mapping
from math import ceil

from dramaflow.director.v3_validation import (
    DraftViolation,
    assert_dialogue_preserved,
    dialogue_speakers,
    normative_lines,
)
from lib.script.reference_video.text_parser import NATIVE_VOICE_TAGS, split_speech_line
from lib.script.storyboard_sequence import STORYBOARD_FRAME_LINE
from lib.speech.speech_rate import estimate_spoken_seconds, project_speech_rate_override

_SHOT_MARKER = re.compile(
    r"^[ \t]*\[Shot ([1-9][0-9]*)\](?:[ \t]+At[ \t]+([0-9]{2}:[0-9]{2}\.[0-9]{3}))?", re.MULTILINE
)
_DIRECTOR_SHOT_ID = re.compile(r"\[D([1-9][0-9]*)\]")
_PLANNED_SHOT_REFS = re.compile(r"(?m)^[ \t]*本镜参考：[^\r\n]+")
_PLAN_INLINE_MARKER = re.compile(
    r'(?P<literal>@\[[^\]\r\n]*\]|\{[^{}]*\}|｛[^｛｝]*｝|“[^”\r\n]*”|"[^"\r\n]*")'
    r"|(?<=[^ \t\r\n])[ \t]*(?:\\n[ \t]*)?(?=\[Shot [1-9][0-9]*\][ \t]+(?:At[ \t]+)?[0-9]{2}:[0-9]{2}\.[0-9]{3}\b"
    r"|(?:故事板定格|本镜末态|段末交接|可交接状态|下一段接手状态|台本)[:：])"
)
_PLAN_SHOT_RANGE = re.compile(r"(?m)^([ \t]*\[Shot [1-9][0-9]*\])[ \t]+(?=[0-9]{2}:[0-9]{2}\.[0-9]{3}\b)")
_V3_SECTIONS = (
    "summary",
    "retention_analysis",
    "eyeline_lock",
    "dialogue_lock",
    "detailed_description",
    "SHOT EXECUTION",
    "Total duration and ending",
    "Negative prompt",
    "overall_soundscape",
    "non_diegetic_music",
)
_V3_SHOT_FIELDS = ("Composite camera move", "Action and performance", "Environmental response and sound")
_V3_SPOKEN_LINE = re.compile(r"^[ \t]*(?:" + "|".join(map(re.escape, NATIVE_VOICE_TAGS.values())) + ")", re.IGNORECASE)
_V3_SPEECH_CUE = re.compile(r"\bAt\s+([0-9]{2}):([0-5][0-9])\.([0-9]{3})[,，]?\s*$", re.IGNORECASE)
_SPEECH_TAIL_SECONDS = 0.25
_TAKE_END_SPEECH_TAIL_SECONDS = 1.0
_V3_SHOT_HEADING = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]+)?(?:\*\*)?\[?Shot[ \t]+([1-9][0-9]*)\]?(?:\*\*)?([^\r\n]*)",
    re.MULTILINE | re.IGNORECASE,
)
_V3_SHOT_START = re.compile(
    r"^[ \t,，:|—-]*(?:At[ \t]+)?([0-9]{1,2}):([0-9]{2})(?:\.([0-9]{1,3}))?[ \t]*[,，]?",
    re.IGNORECASE,
)
_V3_INLINE_MARKER = re.compile(
    r"\{[^}]*\}|[ \t]*("
    + "|".join(re.escape(section) + r"[:：]" for section in _V3_SECTIONS if section != "SHOT EXECUTION")
    + r"|SHOT EXECUTION\b|\[Shot [1-9][0-9]*\]|\[(?:"
    + "|".join((*_V3_SHOT_FIELDS, "Spoken dialogue", "Native inner monologue"))
    + r")\])"
)
_PLANNED_CAMERA_MOTION = re.compile(r"(?m)^[ \t]*Camera movement:[ \t]*(\S[^\r\n]*)")
_AUTHORED_CAMERA_LINE = re.compile(r"(?m)^[ \t]*\[Composite camera move\][ \t]*")


def canonicalize_reference_plan_lines(text: str) -> str:
    """恢复生成稿压平的镜头行和故事板定格行，保留台词与时码。"""
    text = _PLAN_INLINE_MARKER.sub(lambda marker: marker["literal"] or "\n", text)
    return _PLAN_SHOT_RANGE.sub(r"\1 At ", text)


def canonicalize_registered_dialogue(text: str, names: Iterable[str]) -> str:
    text = re.sub(r"@[ \t]+(?=\[[^\]\n]+\][ \t]*[:：]?[ \t]*\{)", "@", text)
    for name in names:
        text = text.replace(f"@{name}{{", f"@[{name}]{{")
    return re.sub(r"@([^\s@\[\]{}，。；：！？:]+)(?=\{)", r"@[\1]", text)


def _shot_cut_ms(cut: str) -> int:
    minutes, seconds, milliseconds = map(int, re.split(r"[:.]", cut))
    return (minutes * 60 + seconds) * 1000 + milliseconds


def validate_shot_timeline(label: str, text: str, duration_seconds: int) -> None:
    markers = list(_SHOT_MARKER.finditer(text))
    if not any(marker[2] for marker in markers):
        return
    has_explicit_opening = markers[0][2] is not None
    previous_start = -1
    for number, marker in enumerate(markers, start=1):
        cut = marker[2]
        if cut:
            start = _shot_cut_ms(cut)
            valid_start = int(cut[3:5]) < 60 and previous_start < start < duration_seconds * 1000
            valid_start = valid_start and (start == 0 if number == 1 else start > 0)
            if valid_start and int(marker[1]) == number:
                previous_start = start
                continue
        elif not has_explicit_opening and int(marker[1]) == number:
            previous_start = max(previous_start, 0)
            continue
        raise DraftViolation(
            f"{label} 的第 {number} 镜缺少有效镜号或段内切点；"
            f"从第 1 镜和 00:00.000 起算，其余切点递增且早于本段结束（{duration_seconds} 秒）",
            code="shot_timeline_invalid",
            label=label,
            line=text.count("\n", 0, marker.start()),
            params={"label": label, "number": number, "duration": duration_seconds},
        )


def assert_shot_markers_preserved(label: str, script_plan_text: str, prompt_authoring_text: str) -> None:
    before = _SHOT_MARKER.findall(script_plan_text)
    if not before:
        return
    after = _SHOT_MARKER.findall(prompt_authoring_text)
    if before != after:
        expected = "、".join(f"[Shot {number}] At {cut}," if cut else f"[Shot {number}]" for number, cut in before)
        raise DraftViolation(
            f"{label} 的逐镜标记被改动，请按原顺序逐行保留：{expected}",
            code="shot_markers_changed",
            label=label,
            params={"label": label, "before": before, "after": after},
        )


def assert_shot_dialogue_preserved(label: str, plan: str, authored: str) -> None:
    def bodies(text: str) -> list[str]:
        markers = list(_SHOT_MARKER.finditer(text))
        ends = [marker.start() for marker in markers[1:]] + [len(text)]
        return [text[marker.end() : end] for marker, end in zip(markers, ends, strict=False)]

    for number, (old, new) in enumerate(zip(bodies(plan), bodies(authored), strict=True), 1):
        assert_dialogue_preserved(f"{label} 第 {number} 镜", old, new)


def validate_director_shot_packing(director_shots: list[str], units: list[dict]) -> None:
    packed_shots: list[str] = []
    for unit in units:
        text = canonicalize_reference_plan_lines(unit["text"])
        validate_shot_timeline("导演镜头分组", text, unit["duration_seconds"])
        markers = list(_SHOT_MARKER.finditer(text))
        if not markers or any(not marker[2] for marker in markers):
            raise ValueError("导演镜头分组要求每镜有段内时码")
        for index, marker in enumerate(markers):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
            shot = text[marker.start() : end]
            expected_id = f"D{len(packed_shots) + 1}"
            if re.findall(r"\[(D[1-9][0-9]*)\]", shot.splitlines()[0]) != [expected_id]:
                raise ValueError(f"导演镜头分组缺少或重排了镜号 [{expected_id}]")
            packed_shots.append(shot)
    if len(packed_shots) != len(director_shots):
        raise ValueError(f"导演镜头分组改变了全剧镜头数量（{len(director_shots)} → {len(packed_shots)}）")
    for number, (planned, packed) in enumerate(zip(director_shots, packed_shots, strict=True), start=1):
        assert_dialogue_preserved(f"导演镜头 D{number}", planned, packed)
    assert_dialogue_preserved("整集导演镜头", "\n".join(director_shots), "\n".join(unit["text"] for unit in units))


def source_anchor_lines(source: str) -> list[str]:
    return [line for line in source.split("\n") if line.strip()]


def render_source_anchor_lines(source: str) -> str:
    return "\n".join(f"L{index}: {line}" for index, line in enumerate(source_anchor_lines(source), 1))


def render_direction_coverage(direction: dict | None, text: str) -> str:
    shot_ids = {
        int(number)
        for marker in _SHOT_MARKER.finditer(text)
        for number in _DIRECTOR_SHOT_ID.findall(text[marker.end() :].split("\n", 1)[0])
    }
    lines = []
    for beat in (direction or {}).get("coverage", []):
        local = [f"D{number}" for number in beat["shots"] if number in shot_ids]
        if beat["required"] and local:
            lines.append(f"L{beat['source_line']}｜{'、'.join(local)}｜{beat['fact']}")
    return "\n".join(lines)


def _split_voice_reference_budget(
    unit: dict,
    director_shots: list[str],
    supported_durations: Collection[int],
    reference_seconds: Mapping[str, float],
    limit: float,
    shot_source_lines: Mapping[int, int],
) -> list[dict]:
    shots = unit["shots"]
    starts = [shot["start_ms"] for shot in shots]
    end = unit["duration_seconds"] * 1000
    if starts[0] != 0 or starts != sorted(set(starts)) or starts[-1] >= end:
        raise ValueError("生成分组切点必须从零开始、严格递增且早于本段结束")

    cuts = [0]
    speakers: set[str] = set()
    for index, shot in enumerate(shots):
        number = shot["number"]
        native = set(dialogue_speakers(director_shots[number - 1], native_only=True))
        total = sum(reference_seconds.get(name, 0.0) for name in sorted(native))
        if total > limit:
            raise ValueError(f"导演镜头 D{number} 的参考音频合计 {total:.3f}s，超过 {limit:g}s。请调整该镜的发声安排。")
        if sum(reference_seconds.get(name, 0.0) for name in sorted(speakers | native)) <= limit:
            speakers.update(native)
        else:
            cuts.append(index)
            speakers = native
    if len(cuts) == 1:
        return [unit]

    boundaries = [*starts, end]
    groups = []
    for first, stop in zip(cuts, [*cuts[1:], len(shots)], strict=True):
        start_ms = starts[first]
        length_ms = boundaries[stop] - start_ms
        duration = min((tier for tier in supported_durations if tier * 1000 >= length_ms), default=None)
        if duration is None:
            raise ValueError(f"导演镜头 D{shots[first]['number']} 起的分组没有可用的生成时长")
        opening = shots[first]["number"]
        closing = shots[stop - 1]["number"]
        groups.append(
            {
                **unit,
                "duration_seconds": duration,
                "source_line": next(
                    (shot_source_lines[n] for n in range(opening, closing + 1) if n in shot_source_lines),
                    unit["source_line"],
                )
                if first
                else unit["source_line"],
                "setup": unit["setup"] if not first else f"按 D{opening} 的起始定格继承已确认的人物、空间及动作状态。",
                "shots": [{**shot, "start_ms": shot["start_ms"] - start_ms} for shot in shots[first:stop]],
                "handoff": (
                    unit["handoff"]
                    if stop == len(shots)
                    else f"保留 D{closing} 结束状态，交接到 D{shots[stop]['number']}。"
                ),
                "boundary_reason": (
                    unit.get("boundary_reason", "")
                    if stop == len(shots)
                    else f"沿既有切点拆分以满足参考音频 {limit:g}s 上限"
                ),
            }
        )
    return groups


def project_director_shot_packing(
    director_shots: list[str],
    placements: list[dict],
    source_lines: list[str],
    source_language: str | None = None,
    speech_rate_override: float | None = None,
    supported_durations: Collection[int] = (),
    *,
    voice_reference_seconds: Mapping[str, float] | None = None,
    voice_reference_limit_seconds: float | None = None,
    shot_source_lines: Mapping[int, int] | None = None,
) -> list[dict]:
    ordered = [shot["number"] for unit in placements for shot in unit["shots"]]
    if ordered != list(range(1, len(director_shots) + 1)):
        raise ValueError(f"生成分组改变了整集导演镜序：{ordered}")

    if voice_reference_seconds and voice_reference_limit_seconds is not None:
        placements = [
            group
            for unit in placements
            for group in _split_voice_reference_budget(
                unit,
                director_shots,
                supported_durations,
                voice_reference_seconds,
                voice_reference_limit_seconds,
                shot_source_lines or {},
            )
        ]

    projected = []
    for unit in placements:
        source_line = unit["source_line"]
        if not 1 <= source_line <= len(source_lines):
            raise ValueError(f"生成分组引用了不存在的原文行 L{source_line}")
        lines = [unit["setup"]]
        shots = [dict(shot) for shot in unit["shots"]]
        duration = unit["duration_seconds"]
        speech_windows = []
        for index, shot in enumerate(shots):
            native_lines = [
                text
                for delivery, speaker, text in normative_lines(director_shots[shot["number"] - 1])
                if speaker and delivery in NATIVE_VOICE_TAGS
            ]
            if native_lines:
                spoken = sum(
                    estimate_spoken_seconds(text, source_language, speech_rate_override) for text in native_lines
                )
                speech_windows.append((index, spoken + (len(native_lines) - 1) * _SPEECH_TAIL_SECONDS))
        next_speakers = [index for index, _ in speech_windows[1:]] + [len(shots)]
        required_duration_ms = duration * 1000
        last_deficit = None
        for (index, spoken), next_index in zip(speech_windows, next_speakers, strict=False):
            start_ms = shots[index]["start_ms"]
            end_ms = shots[next_index]["start_ms"] if next_index < len(shots) else required_duration_ms
            needed = spoken + (_TAKE_END_SPEECH_TAIL_SECONDS if next_index == len(shots) else _SPEECH_TAIL_SECONDS)
            if (missing_ms := start_ms + ceil(needed * 1000) - end_ms) > 0:
                required_duration_ms += missing_ms
                last_deficit = (shots[index]["number"], (end_ms - start_ms) / 1000, needed)
                for later in shots[next_index:]:
                    later["start_ms"] += missing_ms
        if last_deficit is not None:
            new_duration = min(
                (tier for tier in supported_durations if tier * 1000 >= required_duration_ms), default=None
            )
            if new_duration is None:
                number, window_seconds, needed = last_deficit
                raise ValueError(
                    f"导演镜头 D{number} 的原对白可用 {window_seconds:g} 秒，自然发声约需 {needed:.1f} 秒。"
                    f"本段合计至少需要 {required_duration_ms / 1000:g} 秒，请在既有切点分组。"
                )
            duration = new_duration
        for local_number, shot in enumerate(shots, start=1):
            number = shot["number"]
            planned = canonicalize_reference_plan_lines(director_shots[number - 1])
            seconds, millis = divmod(shot["start_ms"], 1000)
            minutes, seconds = divmod(seconds, 60)
            lines.append(f"[Shot {local_number}] At {minutes:02}:{seconds:02}.{millis:03}, [D{number}]")
            frame = STORYBOARD_FRAME_LINE.search(planned)
            lines.append(STORYBOARD_FRAME_LINE.sub("", planned).strip() if frame else planned)
            if references := shot.get("references"):
                lines.append("本镜参考：" + "、".join(f"@[{name}]" for name in dict.fromkeys(references)))
            still = frame[1].strip() if frame else shot.get("frame")
            if not still:
                raise ValueError(f"导演镜头 D{number} 缺少故事板定格，请补该镜的可见构图")
            lines.append(f"故事板定格：{still}")
        lines.append(f"段末交接：{unit['handoff']}")
        projected.append(
            {
                "text": "\n".join(lines),
                "duration_seconds": duration,
                "source_text": source_lines[source_line - 1],
                "last_director_shot": shots[-1]["number"],
                "boundary_reason": unit.get("boundary_reason", ""),
            }
        )
    validate_director_shot_packing(director_shots, projected)
    return projected


def validate_v3_storyboard_prompt(
    label: str,
    text: str,
    duration_seconds: int,
    *,
    project: dict | None = None,
    require_speech_cues: bool = False,
) -> None:
    pattern = "|".join(map(re.escape, _V3_SECTIONS))
    sections = list(re.finditer(rf"^[ \t]*({pattern})(?=[:：]|\s+—|\s*$)", text, re.MULTILINE))
    if tuple(section[1] for section in sections) != _V3_SECTIONS:
        raise DraftViolation(
            f"{label} 请按规定顺序写齐 V3 小节：{'、'.join(_V3_SECTIONS)}",
            code="v3_sections_invalid",
            label=label,
            params={"label": label, "sections": "、".join(_V3_SECTIONS)},
        )
    execution = text[sections[5].end() : sections[6].start()]
    shots = list(_SHOT_MARKER.finditer(execution))
    if not shots:
        raise DraftViolation(
            f"{label} 的 SHOT EXECUTION 缺少逐镜正文",
            code="v3_shots_missing",
            label=label,
            params={"label": label},
        )
    validate_shot_timeline(label, execution, duration_seconds)
    ends = [shot.start() for shot in shots[1:]] + [len(execution)]
    cut_times = [_shot_cut_ms(shot[2]) if shot[2] else None for shot in shots]
    cut_times[0] = 0
    next_cuts = [*cut_times[1:], duration_seconds * 1000]
    cues = []
    for shot, end, shot_start, next_cut in zip(shots, ends, cut_times, next_cuts, strict=True):
        body = execution[shot.end() : end]
        missing = [field for field in _V3_SHOT_FIELDS if not re.search(rf"(?m)^[ \t]*\[{field}\]", body)]
        if missing:
            raise DraftViolation(
                f"{label} 的第 {shot[1]} 镜缺少：{'、'.join(missing)}",
                code="v3_shot_fields_missing",
                label=label,
                params={"label": label, "number": shot[1], "fields": "、".join(missing)},
            )
        for line in body.splitlines():
            spoken_line = _V3_SPOKEN_LINE.match(line)
            if not spoken_line and not require_speech_cues:
                continue
            prefix = ""
            for part in split_speech_line(line):
                if isinstance(part, str):
                    prefix = part
                    continue
                if part.speaker and not part.post_production:
                    tag = NATIVE_VOICE_TAGS[part.delivery]
                    cue = _V3_SPEECH_CUE.search(prefix) if prefix.lstrip().lower().startswith(tag.lower()) else None
                    if cue:
                        minutes, seconds, millis = map(int, cue.groups())
                        start_ms = (minutes * 60 + seconds) * 1000 + millis
                        if (shot_start is not None and start_ms < shot_start) or (
                            next_cut is not None and start_ms >= next_cut
                        ):
                            raise DraftViolation(
                                f"{label} 第 {shot[1]} 镜的开口点 {start_ms / 1000:.3f}s 不在本镜时段内",
                                code="dialogue_cue_outside_shot",
                                label=label,
                                params={"label": label, "number": shot[1], "start": start_ms / 1000},
                            )
                        cues.append((int(shot[1]), start_ms / 1000, part.text))
                    elif require_speech_cues or any(
                        native_tag.lower() in line.lower()
                        for delivery, native_tag in NATIVE_VOICE_TAGS.items()
                        if delivery != "dialogue"
                    ):
                        raise DraftViolation(
                            f"{label} 第 {shot[1]} 镜请为 {part.text!r} 单独写发声行，"
                            f"用 {tag} 开头，并标注段内开口时间 At MM:SS.mmm",
                            code="dialogue_cue_missing",
                            label=label,
                            params={"label": label, "number": shot[1]},
                        )
                prefix = ""

    language = (project or {}).get("source_language")
    rate = project_speech_rate_override(project)
    for (number, start, line), end in zip(cues, [*(cue[1] for cue in cues[1:]), duration_seconds], strict=False):
        deadline = min(end, duration_seconds)
        tail = _TAKE_END_SPEECH_TAIL_SECONDS if deadline == duration_seconds else _SPEECH_TAIL_SECONDS
        needed = estimate_spoken_seconds(line, language, rate) + tail
        if deadline - start < needed:
            raise DraftViolation(
                f"{label} 第 {number} 镜台词 {line!r} 在 {start:.3f}s 开口，"
                f"距下一句或段末仅 {max(0, deadline - start):.2f}s，需约 {needed:.2f}s（含句尾余量）；"
                "请提前开口或回到正式分镜调整段落，保留原句",
                code="dialogue_window_overflow",
                label=label,
                params={"label": label, "number": number, "start": start, "end": deadline, "needed": needed},
            )


def canonicalize_v3_shot_headings(plan: str, text: str) -> str:
    """恢复 V3 换行并带入定稿镜号、时码、绑定与明确运镜。"""
    normalized = _V3_INLINE_MARKER.sub(
        lambda m: "\n" + m[1] if m[1] and m.start() and text[m.start() - 1] not in "\r\n" else m[0], text
    )
    expected = list(_SHOT_MARKER.finditer(plan))
    if _PLANNED_SHOT_REFS.search(plan):
        normalized = _PLANNED_SHOT_REFS.sub("", normalized)
    actual = list(_V3_SHOT_HEADING.finditer(normalized))
    if not expected or [s[1] for s in expected] != [s[1] for s in actual]:
        return normalized

    if not re.search(r"(?m)^[ \t]*SHOT EXECUTION\b", normalized):
        scope = re.search(r"(?ms)^detailed_description[:：].*?(?=^Total duration and ending[:：])", normalized)
        first = actual[0].start()
        if scope and scope.start() < first < scope.end() and actual[-1].start() < scope.end():
            normalized = normalized[:first] + "SHOT EXECUTION\n" + normalized[first:]
            actual = list(_V3_SHOT_HEADING.finditer(normalized))

    edits = []
    shot_ends = [marker.start() for marker in expected[1:]] + [len(plan)]
    authored_ends = [row.start() for row in actual[1:]] + [len(normalized)]
    for marker, end, row, authored_end in zip(expected, shot_ends, actual, authored_ends, strict=True):
        number, cut = marker.groups()
        tail = row[2]
        start = _V3_SHOT_START.match(tail)
        if start:
            minutes, seconds, fraction = start.groups()
            actual_cut = f"{int(minutes):02}:{seconds}.{(fraction or '').ljust(3, '0')}"
            if actual_cut != cut:
                return normalized
            tail = tail[start.end() :]
        prefix = f"[Shot {number}] At {cut}," if cut else f"[Shot {number}]"
        director_id = _DIRECTOR_SHOT_ID.search(plan[marker.end() :].split("\n", 1)[0])
        if director_id:
            prefix += f" {director_id[0]}"
            tail = _DIRECTOR_SHOT_ID.sub("", tail)
        header = f"{prefix} {tail.strip()}".rstrip()
        if refs := _PLANNED_SHOT_REFS.search(plan, marker.end(), end):
            header += "\n" + refs[0].strip()
        edits.append((row.start(), row.end(), header))
        motion = _PLANNED_CAMERA_MOTION.search(plan, marker.end(), end)
        camera = _AUTHORED_CAMERA_LINE.search(normalized, row.end(), authored_end)
        if motion and camera:
            instruction = motion[1].strip()
            if not normalized[camera.end() : authored_end].startswith(instruction):
                edits.append((camera.end(), camera.end(), instruction + " "))
    for start, end, item in reversed(edits):
        normalized = normalized[:start] + item + normalized[end:]
    return normalized


__all__ = [
    "assert_shot_dialogue_preserved",
    "assert_shot_markers_preserved",
    "canonicalize_reference_plan_lines",
    "canonicalize_registered_dialogue",
    "canonicalize_v3_shot_headings",
    "project_director_shot_packing",
    "render_direction_coverage",
    "render_source_anchor_lines",
    "source_anchor_lines",
    "validate_director_shot_packing",
    "validate_shot_timeline",
    "validate_v3_storyboard_prompt",
]
