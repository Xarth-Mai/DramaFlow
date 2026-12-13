"""Deterministic validation for DramaFlow reference-video scripts and V3 prompts.

Pure functions with explicit inputs and outputs; does not own database, queue,
or project lifecycle state.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Container
from typing import Any

from lib.project.asset_types import asset_name_comparison_key
from lib.references.reference_catalog import build_reference_catalog
from lib.script.reference_video.text_parser import (
    NATIVE_VOICE_TAGS,
    SpeechMark,
    derive_references_from_text,
    find_malformed_mention,
    leading_mention_before_colon,
    line_speech_marks,
    speech_line_description,
    speech_speaker_references,
    split_speech_line,
    strip_speech_marks,
)
from lib.script.script_models import ReferenceResource
from lib.speech.character_voice import uses_native_drama_audio
from lib.speech.speech_composition import admit_script_unit
from lib.speech.speech_rate import estimate_spoken_seconds

SPEECH_OVERFLOW_TOLERANCE = 0.20
_FULLWIDTH_BRACES = "｛｝"


class DraftViolation(ValueError):
    """Structured deterministic validation failure for a script unit or V3 prompt."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        label: str = "",
        line: int | None = None,
        params: dict[str, Any] | None = None,
        item_index: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.label = label
        self.line = line
        self.params = dict(params or {})
        self.item_index = item_index

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.label:
            payload["label"] = self.label
        if self.line is not None:
            payload["line"] = self.line
        if self.params:
            payload["params"] = dict(self.params)
        return payload


class DraftViolations(ValueError):
    """Collection of deterministic validation failures."""

    def __init__(self, violations: Collection[DraftViolation]) -> None:
        self.violations = tuple(violations)
        super().__init__("; ".join(v.message for v in self.violations))


def _normalize_for_anchor(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def is_verbatim_source_anchor(source_text: str, novel_text: str) -> bool:
    anchor = _normalize_for_anchor(source_text)
    return bool(anchor) and anchor in _normalize_for_anchor(novel_text)


def validate_source_text_anchor(label: str, source_text: str, novel_text: str) -> None:
    anchor = _normalize_for_anchor(source_text)
    if not anchor:
        raise DraftViolation(
            f"{label} 的 source_text 为空：每个 unit 必须摘录其所依据的原文片段作为追溯锚",
            code="source_text_empty",
            label=label,
            params={"label": label},
        )
    if not is_verbatim_source_anchor(source_text, novel_text):
        raise DraftViolation(
            f"{label} 的 source_text 不是原文的逐字片段：{source_text.strip()[:40]!r}",
            code="source_text_not_verbatim",
            label=label,
            params={"label": label, "excerpt": repr(source_text.strip()[:40])},
        )


def _assert_line_syntax(label: str, text: str, character_references: Container[str]) -> None:
    for idx, line in enumerate(text.splitlines()):
        if any(ch in line for ch in _FULLWIDTH_BRACES):
            raise DraftViolation(
                f"{label} 使用了全角花括号：{line.strip()[:40]!r}",
                code="fullwidth_braces",
                label=label,
                line=idx,
                params={"label": label, "excerpt": repr(line.strip()[:40])},
            )
        malformed = find_malformed_mention(line)
        if malformed is not None:
            raise DraftViolation(
                f"{label} 有写坏的资产引用：{malformed!r}",
                code="malformed_mention",
                label=label,
                line=idx,
                params={"label": label, "excerpt": repr(malformed)},
            )
        parts = split_speech_line(line)
        leads_with_speech = bool(parts) and isinstance(parts[0], SpeechMark) and bool(parts[0].speaker)
        if not leads_with_speech and (leading_mention_before_colon(line) or "") in character_references:
            raise DraftViolation(
                f"{label} 的台词写法不合法：{line.strip()[:40]!r}",
                code="dialogue_line_syntax",
                label=label,
                line=idx,
                params={"label": label, "excerpt": repr(line.strip()[:40])},
            )
        rest = speech_line_description(parts)
        if "{" not in rest and "}" not in rest:
            continue
        excerpt = line.strip()[:40]
        if rest.count("{") != rest.count("}"):
            raise DraftViolation(
                f"{label} 有未闭合的花括号：{excerpt!r}",
                code="unclosed_brace",
                label=label,
                line=idx,
                params={"label": label, "excerpt": repr(excerpt)},
            )
        raise DraftViolation(
            f"{label} 在画面描述里使用了花括号：{excerpt!r}",
            code="braces_in_description",
            label=label,
            line=idx,
            params={"label": label, "excerpt": repr(excerpt)},
        )


def _has_description_line(text: str) -> bool:
    return any(strip_speech_marks(line).strip() for line in text.splitlines())


def dialogue_speakers(text: str, *, native_only: bool = False) -> list[str]:
    seen: set[str] = set()
    speakers: list[str] = []
    for line in text.splitlines():
        for mark in line_speech_marks(line):
            if native_only and mark.post_production:
                continue
            if mark.speaker and mark.speaker not in seen:
                seen.add(mark.speaker)
                speakers.append(mark.speaker)
    return speakers


def normative_lines(text: str) -> list[tuple[str, str, str]]:
    result: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        result.extend((mark.delivery, mark.speaker, mark.text) for mark in line_speech_marks(line))
    return result


def validate_native_drama_speech(label: str, text: str) -> None:
    if any(delivery not in NATIVE_VOICE_TAGS for delivery, _, _ in normative_lines(text)):
        raise DraftViolation(
            f"{label} 含旧式独立旁白。请保留必要信息，为发声指定角色并改用原生发声，或由画面表达。",
            code="native_drama_speech_required",
            label=label,
            params={"label": label},
        )


def validate_unit_text(
    label: str,
    text: str,
    project: dict[str, Any],
    *,
    unit_id: str | None = None,
    max_refs: int | None,
    max_speakers: int | None = None,
    tolerated_speakers: Collection[str] = (),
) -> list[ReferenceResource]:
    if not text.strip():
        raise DraftViolation(f"{label} 的正文为空", code="empty_text", label=label, params={"label": label})

    if uses_native_drama_audio(project):
        validate_native_drama_speech(label, text)
    catalog = build_reference_catalog(project)
    _assert_line_syntax(label, text, catalog.reference_names("character"))

    if not _has_description_line(text):
        raise DraftViolation(f"{label} 没有画面描述", code="blank_description", label=label, params={"label": label})

    refs, missing = derive_references_from_text(text, project)
    if missing:
        raise DraftViolation(
            f"{label} 引用了未登记的资产名: {missing}",
            code="unregistered_asset",
            label=label,
            params={"label": label, "field": "text", "names": missing},
        )

    tolerated = {asset_name_comparison_key(name) for name in tolerated_speakers}
    registered_speakers = catalog.asset_names("character")
    bad_speakers = sorted({s for s in dialogue_speakers(text) if s not in registered_speakers and s not in tolerated})
    if bad_speakers:
        raise DraftViolation(
            f"{label} 的台词说话人未登记为角色资产: {bad_speakers}",
            code="unregistered_speaker",
            label=label,
            params={"label": label, "names": bad_speakers},
        )

    character_references = catalog.reference_names("character")
    bad_forms = sorted(
        {name for name in speech_speaker_references(text) if name not in character_references and name not in tolerated}
    )
    if bad_forms:
        raise DraftViolation(
            f"{label} 的台词说话人写了该角色没有的衍生: {bad_forms}",
            code="unregistered_speaker_derivative",
            label=label,
            params={"label": label, "names": bad_forms},
        )

    if max_refs is not None and len(refs) > max_refs:
        raise DraftViolation(
            f"{label} 的参考图数 {len(refs)} 超过模型上限 {max_refs}",
            code="refs_over_limit",
            label=label,
            params={"label": label, "count": len(refs), "limit": max_refs},
        )
    if max_speakers is not None and (speaker_count := len(dialogue_speakers(text, native_only=True))) > max_speakers:
        raise DraftViolation(
            f"{label} 的说话人数 {speaker_count} 超过模型参考音频段数上限 {max_speakers}",
            code="speakers_over_limit",
            label=label,
            params={"label": label, "count": speaker_count, "limit": max_speakers},
        )

    canonical_unit_id = unit_id if unit_id is not None else label.removeprefix("unit ").strip()
    admission = admit_script_unit("video_units", {"unit_id": canonical_unit_id, "text": text})
    if not admission.allowed:
        raise DraftViolations(
            [
                DraftViolation(
                    f"unit {problem.unit_id}: {problem.code.value}",
                    code=problem.code.value,
                    label=f"unit {problem.unit_id}",
                )
                for problem in admission.problems
            ]
        )
    return refs


def dialogue_spoken_seconds(text: str, language: object, speech_rate_override: float | None = None) -> float:
    language = language if isinstance(language, str) else None
    return sum(estimate_spoken_seconds(line[2], language, speech_rate_override) for line in normative_lines(text))


def validate_dialogue_load(
    label: str,
    text: str,
    duration_seconds: int,
    language: object,
    speech_rate_override: float | None = None,
) -> None:
    spoken = dialogue_spoken_seconds(text, language, speech_rate_override)
    budget = duration_seconds * (1 + SPEECH_OVERFLOW_TOLERANCE)
    if spoken > budget:
        raise DraftViolation(
            f"{label} 的台词念完约需 {spoken:.1f} 秒，超过该 unit 的 {duration_seconds} 秒（上限 {budget:.1f} 秒）",
            code="dialogue_overload",
            label=label,
            params={
                "label": label,
                "spoken": f"{spoken:.1f}",
                "duration": duration_seconds,
                "tolerance": f"{SPEECH_OVERFLOW_TOLERANCE:.0%}",
                "budget": f"{budget:.1f}",
            },
        )


def format_dialogue_line(line: tuple[str, str, str]) -> str:
    delivery, speaker, spoken = line
    if not speaker:
        return f"{{{spoken}}}"
    prefix = {
        "inner_monologue": "[Inner monologue] ",
        **{kind: f"{tag} " for kind, tag in NATIVE_VOICE_TAGS.items() if kind != "dialogue"},
        "voiceover": "[Voice-over] ",
    }.get(delivery, "")
    return f"{prefix}@[{speaker}]{{{spoken}}}"


def assert_dialogue_preserved(label: str, before_text: str, after_text: str) -> None:
    before = normative_lines(before_text)
    after = normative_lines(after_text)
    if before == after:
        return
    if len(before) != len(after):
        raise DraftViolation(
            f"{label} 的台词条数被改动（原 {len(before)} 条，现 {len(after)} 条）",
            code="dialogue_line_count_changed",
            label=label,
            params={"label": label, "before": len(before), "after": len(after)},
        )
    for index, (old, new) in enumerate(zip(before, after, strict=True), start=1):
        if old != new:
            raise DraftViolation(
                f"{label} 第 {index} 条台词被改写（原：{format_dialogue_line(old)}，现：{format_dialogue_line(new)}）",
                code="dialogue_rewritten",
                label=label,
                params={
                    "label": label,
                    "index": index,
                    "before": format_dialogue_line(old),
                    "after": format_dialogue_line(new),
                },
            )
