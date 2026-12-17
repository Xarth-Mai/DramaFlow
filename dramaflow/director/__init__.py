"""Speech admission for native reference video."""

from lib.script.reference_video.text_parser import NATIVE_VOICE_TAGS, line_speech_marks
from lib.speech.speech_rate import estimate_spoken_seconds

SPEECH_OVERFLOW_TOLERANCE = 0.20


class DraftViolation(ValueError):
    def __init__(self, message: str, *, code: str, params: dict) -> None:
        super().__init__(message)
        self.code = code
        self.params = params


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
            params={"label": label},
        )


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
            params={
                "label": label,
                "spoken": f"{spoken:.1f}",
                "duration": duration_seconds,
                "tolerance": f"{SPEECH_OVERFLOW_TOLERANCE:.0%}",
                "budget": f"{budget:.1f}",
            },
        )
