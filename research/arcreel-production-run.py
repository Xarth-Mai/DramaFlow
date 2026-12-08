"""Summarize an ArcReel production session without exporting prompts, media, or credentials."""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path


def instant(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def seconds(end, start):
    return (end - start).total_seconds()


def phase(rows, indexed):
    starts = [instant(row["started_at"]) for row in rows if row["started_at"]]
    ends = [instant(row["finished_at"]) for row in rows if row["finished_at"]]
    intervals = [
        (instant(row["started_at"]), instant(row["finished_at"]))
        for row in rows
        if row["started_at"]
        and row["finished_at"]
        and row["started_at"] < row["finished_at"]
    ]
    events = sorted(
        (time, delta)
        for start, end in intervals
        for time, delta in ((start, 1), (end, -1))
    )
    busy = peak = 0
    for _, delta in events:
        busy += delta
        peak = max(peak, busy)
    queue = dependency = 0.0
    for row in rows:
        if not row["started_at"]:
            continue
        queued, started = instant(row["queued_at"]), instant(row["started_at"])
        upstream = indexed.get(row["dependency_task_id"])
        ready = instant(upstream["finished_at"]) if upstream else None
        available = min(started, max(queued, ready)) if ready else queued
        dependency += seconds(available, queued)
        queue += seconds(started, available)
    return {
        "states": dict(Counter(row["status"] for row in rows)),
        "wall_s": round(seconds(max(ends), min(starts)), 2)
        if starts and ends
        else None,
        "execution_s": round(sum(seconds(end, start) for start, end in intervals), 2),
        "queue_s": round(queue, 2),
        "recorded_task_dependency_wait_s": round(dependency, 2),
        "peak_execution_concurrency": peak,
        "repeated_successes": sum(
            count - 1
            for count in Counter(
                row["resource_id"] for row in rows if row["status"] == "succeeded"
            ).values()
        ),
    }


def calls_summary(rows):
    totals = defaultdict(float)
    charged = 0
    unpriced = 0
    for row in rows:
        if row["cost_amount"] is None:
            unpriced += 1
        else:
            totals[row["currency"]] += row["cost_amount"]
        response = json.loads(row["last_provider_response"] or "null")
        if isinstance(response, dict):
            task = response.get("task")
            billing = task.get("usage", {}) if isinstance(task, dict) else response
            credits = (
                billing.get("credits_charged") if isinstance(billing, dict) else None
            )
            if credits is not None:
                charged += float(credits)
    return {
        "calls": len(rows),
        "metered": {currency: round(amount, 5) for currency, amount in totals.items()},
        "provider_credits": charged,
        "unpriced_rows": unpriced,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("session_id", help="ArcReel session ID or provider session ID")
    args = parser.parse_args()
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        session = db.execute(
            "SELECT * FROM agent_sessions WHERE id=? OR sdk_session_id=?",
            (args.session_id, args.session_id),
        ).fetchone()
        if session is None:
            parser.error("session not found")
        aliases = (session["id"], session["sdk_session_id"])
        tasks = db.execute(
            """SELECT t.* FROM tasks t WHERE t.task_id IN (
                 SELECT bt.task_id FROM batch_tasks bt JOIN batches b ON b.batch_id=bt.batch_id
                 WHERE b.origin_session_id IN (?, ?) AND bt.deduped=0
               )""",
            aliases,
        ).fetchall()
        calls = db.execute(
            """SELECT * FROM api_calls WHERE session_id IN (?, ?) OR task_id IN (
                 SELECT bt.task_id FROM batch_tasks bt JOIN batches b ON b.batch_id=bt.batch_id
                 WHERE b.origin_session_id IN (?, ?) AND bt.deduped=0
               ) ORDER BY started_at, id""",
            (*aliases, *aliases),
        ).fetchall()
        events = db.execute(
            "SELECT entry_type, client_key, payload FROM agent_session_event_log WHERE session_id IN (?, ?) ORDER BY created_at, seq",
            aliases,
        ).fetchall()
        reused = db.execute(
            "SELECT COUNT(*) FROM batch_tasks bt JOIN batches b ON b.batch_id=bt.batch_id "
            "WHERE b.origin_session_id IN (?, ?) AND bt.deduped=1",
            aliases,
        ).fetchone()[0]

    indexed = {row["task_id"]: row for row in tasks}
    groups, costs, boards = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in tasks:
        groups[row["task_type"]].append(row)
        if row["task_type"] == "storyboard" and row["status"] == "succeeded":
            boards[row["resource_id"]].append(instant(row["finished_at"]))
    for row in calls:
        task = indexed.get(row["task_id"])
        costs[
            (
                row["purpose"],
                row["model"],
                row["status"],
                task["status"] if task else "unlinked",
            )
        ].append(row)
    leads = {}
    for row in calls:
        if row["call_type"] != "video" or not row["segment_id"]:
            continue
        started = instant(row["started_at"])
        prior = [end for end in boards[row["segment_id"]] if end and end <= started]
        if prior:
            leads.setdefault(row["segment_id"], round(seconds(started, max(prior)), 2))
    tools, timed_tools, user_messages = Counter(), [], 0
    for row in events:
        entry = json.loads(row["payload"])
        if row["entry_type"] == "assistant":
            names = [
                item["name"]
                for item in entry.get("content", [])
                if item.get("type") == "tool_use"
            ]
            tools.update(names)
            if names and entry.get("timestamp"):
                timed_tools.append((instant(entry["timestamp"]), names))
        elif row["entry_type"] == "user" and not (row["client_key"] or "").startswith(
            "wakeup:"
        ):
            user_messages += 1
    first = next(
        (
            instant(json.loads(row["payload"]).get("timestamp"))
            for row in events
            if row["entry_type"] == "user"
        ),
        None,
    )
    exports = [
        instant(row["finished_at"])
        for row in groups["render_final_cut"]
        if row["status"] == "succeeded"
    ]
    assistant = [row for row in calls if row["purpose"] == "assistant_session"]
    call_windows = []
    for position, row in enumerate(assistant):
        start = instant(row["started_at"])
        end = (
            instant(assistant[position + 1]["started_at"])
            if position + 1 < len(assistant)
            else None
        )
        actions = Counter(
            name
            for at, names in timed_tools
            if at >= start and (end is None or at < end)
            for name in names
        )
        call_windows.append(
            {
                "id": row["id"],
                "started_at": row["started_at"],
                "input_tokens": row["input_tokens"],
                "cached_input_tokens": row["cache_read_tokens"],
                "output_tokens": row["output_tokens"],
                "metered_cost": row["cost_amount"],
                "currency": row["currency"],
                "following_tool_calls": dict(actions),
            }
        )
    seen = set()
    repeats = []
    for row in calls:
        task = indexed.get(row["task_id"])
        if (
            task is None
            or row["status"] != "success"
            or row["call_type"] not in {"image", "video", "audio"}
        ):
            continue
        target = task["task_type"], task["resource_id"]
        if target in seen:
            repeats.append(row)
        seen.add(target)
    print(
        json.dumps(
            {
                "wall_s_to_first_export": round(seconds(min(exports), first), 2)
                if first and exports
                else None,
                "phases": {
                    kind: phase(rows, indexed) for kind, rows in groups.items() if rows
                },
                "costs": {
                    " / ".join(str(value) for value in key): calls_summary(rows)
                    for key, rows in costs.items()
                },
                "board_to_first_video_submit_s": leads,
                "deduped_batch_members": reused,
                "tool_calls": dict(tools),
                "repeat_media_costs": calls_summary(repeats),
                "assistant_call_windows": call_windows,
                "user_messages": user_messages,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
