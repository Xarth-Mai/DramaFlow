from math import isfinite


def _positive_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
        and value > 0
    )


def _covered_seconds(spans, duration):
    intervals = []
    for span in spans:
        start, end = span.get("start"), span.get("end")
        if start == 0 or _positive_number(start):
            if _positive_number(end) and start < end:
                intervals.append((min(start, duration), min(end, duration)))

    covered = 0.0
    previous_end = 0.0
    for start, end in sorted(intervals):
        covered += max(0, end - max(start, previous_end))
        previous_end = max(previous_end, end)
    return covered


def review_units(native_payload, expected_ids):
    units_by_id = {unit["unit_id"]: unit for unit in native_payload["units"]}
    report = {"units": [], "unresolved": [], "rework_ids": []}
    for unit_id in expected_ids:
        result = units_by_id.get(unit_id, {})
        unit = {
            "unit_id": unit_id,
            "version": result.get("version"),
            "status": result.get("status", "inspection_missing"),
            "flags": [],
        }
        report["units"].append(unit)
        if unit["status"] != "ok":
            field = "rework_ids" if unit["status"] == "video_unreadable" else "unresolved"
            report[field].append(unit_id)
            continue

        signals = result.get("signals") or {}
        duration = signals.get("duration_seconds")
        if not _positive_number(duration):
            unit["flags"].append("duration_unknown")
            report["unresolved"].append(unit_id)
            continue

        unit["duration_seconds"] = duration
        # Container-encoded clips can exceed their nominal length by a few frames
        if duration > 15.12:
            unit["flags"].append("duration_exceeds_standard")
        for kind in ("black", "freeze"):
            seconds = _covered_seconds(signals.get(kind, []), duration)
            if seconds >= duration * 0.8:
                unit["flags"].append(f"mostly_{kind}")
            elif seconds >= 2.0:
                unit["flags"].append(f"review_{kind}")

        if any(not flag.startswith("review_") for flag in unit["flags"]):
            report["rework_ids"].append(unit_id)
        elif unit["flags"]:
            report["unresolved"].append(unit_id)
    return report
