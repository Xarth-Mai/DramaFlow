"""Character intro Lower-Third overlays and speech-window BGM ducking helpers.

Pure, stateless domain helpers kept inside DramaFlow so upstream ArcReel patches stay
minimal (schema, operations, ASS/Jianying hooks, and UI wiring only).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

OVERLAY_ID_PATTERN = r"^o[1-9][0-9]*$"
DEFAULT_INTRO_DURATION_US = 2_500_000
OverlayPosition = Literal["lower_left", "lower_right"]


@dataclass(frozen=True, slots=True)
class PlacedCharacterIntro:
    """One character intro overlay placed onto the final episode timeline."""

    id: str
    character: str
    clip_id: str
    start_us: int
    end_us: int
    title: str
    subtitle: str
    position: OverlayPosition

    @property
    def duration_us(self) -> int:
        return self.end_us - self.start_us


def merge_speech_windows(
    windows_us: Sequence[tuple[int, int]],
    *,
    merge_gap_us: int = 400_000,
) -> tuple[tuple[int, int], ...]:
    """Sort and coalesce adjacent recorded speech windows to prevent ducking pumping."""
    valid = sorted((max(0, start), end) for start, end in windows_us if end > start)
    if not valid:
        return ()
    merged: list[tuple[int, int]] = [valid[0]]
    for start, end in valid[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + merge_gap_us:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return tuple(merged)


def build_speech_window_duck_filter(
    windows_us: Sequence[tuple[int, int]],
    *,
    duck_gain: float = 0.42,
    lead_s: float = 0.12,
    release_s: float = 0.35,
) -> str | None:
    """Build an FFmpeg ``volume`` filter expression ducking BGM around recorded speech windows.

    Returns ``None`` when no valid speech windows exist (caller falls back to speech-band
    sidechain compression). Smoothly ramps down ``lead_s`` before each spoken window and
    ramps back up over ``release_s`` after speech ends, without ever truncating BGM tails.
    """
    merged = merge_speech_windows(windows_us)
    if not merged:
        return None
    attenuation = round(1.0 - duck_gain, 4)
    # Cap window count for FFmpeg expression depth safety (coalesce aggressively if huge).
    if len(merged) > 64:
        merged = merge_speech_windows(merged, merge_gap_us=1_000_000)

    terms: list[str] = []
    for start_us, end_us in merged:
        s = start_us / 1_000_000
        e = end_us / 1_000_000
        a0 = max(0.0, s - lead_s)
        r1 = e + release_s
        if s > a0 + 0.005:
            attack = f"if(between(t,{a0:.3f},{s:.3f}),(t-{a0:.3f})/{(s - a0):.3f},0)"
        else:
            attack = "0"
        hold = f"if(between(t,{s:.3f},{e:.3f}),1,0)"
        release = f"if(between(t,{e:.3f},{r1:.3f}),({r1:.3f}-t)/{release_s:.3f},0)"
        terms.append(f"max({attack},max({hold},{release}))")

    env = terms[0]
    for term in terms[1:]:
        env = f"max({env},{term})"
    expr = f"1-{attenuation}*{env}"
    return f"volume='{expr}':eval=frame"


def resolve_overlay_placement(
    *,
    overlay_id: str,
    character: str,
    clip_id: str,
    source_start_us: int,
    duration_us: int,
    title: str,
    subtitle: str,
    position: OverlayPosition,
    clip_timeline_start_us: int,
    clip_source_in_us: int,
    clip_source_out_us: int,
    timeline_duration_us: int | None = None,
) -> PlacedCharacterIntro | None:
    """Project a clip-bound character intro overlay onto the final timeline.

    Moves automatically with its bound clip and intersects with the clip's active trim window.
    Returns ``None`` if the overlay lies completely outside the visible clip window.
    """
    if duration_us <= 0 or clip_source_out_us <= clip_source_in_us:
        return None
    ov_start_src = source_start_us
    ov_end_src = source_start_us + duration_us
    vis_start_src = max(ov_start_src, clip_source_in_us)
    vis_end_src = min(ov_end_src, clip_source_out_us)
    if vis_end_src <= vis_start_src:
        return None
    tl_start = clip_timeline_start_us + (vis_start_src - clip_source_in_us)
    tl_end = clip_timeline_start_us + (vis_end_src - clip_source_in_us)
    if timeline_duration_us is not None:
        tl_end = min(tl_end, timeline_duration_us)
    if tl_end <= tl_start:
        return None
    return PlacedCharacterIntro(
        id=overlay_id,
        character=character,
        clip_id=clip_id,
        start_us=tl_start,
        end_us=tl_end,
        title=title,
        subtitle=subtitle,
        position=position,
    )


def _ass_timestamp(microseconds: int) -> str:
    centiseconds = max(0, round(microseconds / 10_000))
    hours, rem = divmod(centiseconds, 360_000)
    minutes, rem = divmod(rem, 6_000)
    seconds, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{cs:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def character_intro_ass_styles(width: int, height: int, font_family: str) -> tuple[str, ...]:
    """Generate dedicated Lower-Third ASS styles positioned cleanly above bottom dialogue subtitles."""
    short = min(width, height)
    title_em = max(24, round(short * 0.052))
    sub_em = max(18, round(short * 0.032))
    margin_x = round(width * 0.065)
    # Place Lower Third above bottom dialogue band (~22% from bottom) while staying clear of faces.
    sub_margin_v = round(height * 0.215)
    title_margin_v = sub_margin_v + round(sub_em * 1.35)
    outline_t = f"{max(1.5, title_em * 0.055):.2f}"
    outline_s = f"{max(1.2, sub_em * 0.055):.2f}"
    shadow_t = f"{max(1.2, title_em * 0.045):.2f}"
    shadow_s = f"{max(1.0, sub_em * 0.045):.2f}"
    return (
        (
            f"Style: IntroTitleL,{font_family},{title_em},&H00FFFFFF,&H00FFFFFF,&H00121212,&H66000000,"
            f"-1,0,0,0,100,100,1,0,1,{outline_t},{shadow_t},1,{margin_x},{margin_x},{title_margin_v},1"
        ),
        (
            f"Style: IntroSubL,{font_family},{sub_em},&H00D4ECFF,&H00D4ECFF,&H00121212,&H66000000,"
            f"0,0,0,0,100,100,0,0,1,{outline_s},{shadow_s},1,{margin_x},{margin_x},{sub_margin_v},1"
        ),
        (
            f"Style: IntroTitleR,{font_family},{title_em},&H00FFFFFF,&H00FFFFFF,&H00121212,&H66000000,"
            f"-1,0,0,0,100,100,1,0,1,{outline_t},{shadow_t},3,{margin_x},{margin_x},{title_margin_v},1"
        ),
        (
            f"Style: IntroSubR,{font_family},{sub_em},&H00D4ECFF,&H00D4ECFF,&H00121212,&H66000000,"
            f"0,0,0,0,100,100,0,0,1,{outline_s},{shadow_s},3,{margin_x},{margin_x},{sub_margin_v},1"
        ),
    )


def character_intro_ass_events(overlays: Sequence[PlacedCharacterIntro]) -> tuple[str, ...]:
    """Render placed character intro overlays as layered ASS dialogue events with gentle fades."""
    events: list[str] = []
    for ov in overlays:
        start = _ass_timestamp(ov.start_us)
        end = _ass_timestamp(ov.end_us)
        suffix = "R" if ov.position == "lower_right" else "L"
        events.append(f"Dialogue: 1,{start},{end},IntroTitle{suffix},,0,0,0,,{{\\fad(250,250)}}{_escape_ass(ov.title)}")
        if ov.subtitle.strip():
            events.append(
                f"Dialogue: 1,{start},{end},IntroSub{suffix},,0,0,0,,{{\\fad(250,250)}}{_escape_ass(ov.subtitle)}"
            )
    return tuple(events)


def jianying_overlay_transform(position: OverlayPosition) -> tuple[float, float]:
    """Return normalized Jianying (transform_x, transform_y) coordinates for a Lower Third overlay."""
    x = 0.28 if position == "lower_right" else -0.28
    y = -0.46  # Above bottom dialogue subtitle band (~-0.75) while staying in lower safe zone
    return x, y


def introduced_characters_from_timelines(
    timelines: Sequence[Mapping[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Extract formally introduced characters from explicitly selected official timeline contents.

    Callers should pass only formal/delivered timeline revisions (e.g. rendered final-cut
    revisions), never arbitrary unverified drafts.
    """
    records: dict[str, list[dict[str, Any]]] = {}
    for entry in timelines:
        episode = entry.get("episode")
        timeline_id = entry.get("timeline_id")
        overlays = entry.get("overlays")
        if not isinstance(overlays, Sequence):
            continue
        for ov in overlays:
            if not isinstance(ov, Mapping) or ov.get("kind") != "character_intro":
                continue
            char = str(ov.get("character") or "").strip()
            if not char:
                continue
            records.setdefault(char, []).append(
                {
                    "episode": episode,
                    "timeline_id": timeline_id,
                    "title": ov.get("title"),
                    "subtitle": ov.get("subtitle"),
                }
            )
    return records


__all__ = [
    "DEFAULT_INTRO_DURATION_US",
    "OVERLAY_ID_PATTERN",
    "OverlayPosition",
    "PlacedCharacterIntro",
    "build_speech_window_duck_filter",
    "character_intro_ass_events",
    "character_intro_ass_styles",
    "introduced_characters_from_timelines",
    "jianying_overlay_transform",
    "merge_speech_windows",
    "resolve_overlay_placement",
]
