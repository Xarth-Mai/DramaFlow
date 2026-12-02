#!/usr/bin/env python3
"""Durable, headless dispatch of factory-owned ArcReel projects."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.parse import quote

from arcreel_client import ArcReel, ArcReelError
from factory_quality import review_units

DEFAULT_STANDARD = Path(__file__).resolve().parents[1] / "production/standard.json"
TIMELINE_NAME = "DramaFlow 成片"
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, source_hash TEXT NOT NULL,
    source_role TEXT NOT NULL, source_kind TEXT NOT NULL, standard TEXT NOT NULL,
    desired TEXT NOT NULL, state TEXT NOT NULL, stage TEXT NOT NULL, detail TEXT NOT NULL,
    priority INTEGER NOT NULL, retry_at REAL NOT NULL DEFAULT 0, changed REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS operations (
    job_id TEXT NOT NULL REFERENCES jobs(id), digest TEXT NOT NULL, tool TEXT NOT NULL,
    args TEXT NOT NULL, phase TEXT NOT NULL, started REAL NOT NULL, receipt TEXT,
    PRIMARY KEY (job_id, digest)
);
CREATE TABLE IF NOT EXISTS approvals (
    job_id TEXT NOT NULL REFERENCES jobs(id), digest TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY (job_id, digest)
);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS jobs_dispatch ON jobs(desired, state, priority, changed);
"""
TERMINAL = {"complete", "cancelled"}
TAGS = ("plan_episodes", "generate_script_plan", "generate_episode_script")
INPUT_LIMIT = 8 * 1024 * 1024
NO_SCORE = re.compile(r"non_diegetic_music\s*[:：]\s*N\s*/\s*A\b", re.IGNORECASE)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def money(value):
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0:
        raise ValueError("金额必须为有限非负数")
    return amount


def source_text(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("gb18030")


class State:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as cx:
            cx.execute("PRAGMA journal_mode=WAL")
            cx.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        cx = sqlite3.connect(self.path, timeout=20)
        cx.row_factory = sqlite3.Row
        cx.execute("PRAGMA foreign_keys=ON")
        try:
            with cx:
                yield cx
        finally:
            cx.close()

    def read(self, sql, params=()):
        with self.connect() as cx:
            return [dict(r) for r in cx.execute(sql, params)]

    def write(self, sql, params=()):
        with self.connect() as cx:
            return cx.execute(sql, params).rowcount

    def job(self, job_id):
        rows = self.read("SELECT * FROM jobs WHERE id=?", (job_id,))
        if not rows:
            raise ValueError(f"工单不存在 {job_id}")
        return rows[0]

    def save(self, job_id, state, stage, detail=None, retry_seconds=0):
        now = time.time()
        self.write("UPDATE jobs SET state=?,stage=?,detail=?,retry_at=?,changed=? WHERE id=?",
                   (state, stage, canonical(detail or {}), now + retry_seconds, now, job_id))

    def operations(self, job_id):
        return self.read("SELECT * FROM operations WHERE job_id=? ORDER BY started", (job_id,))

    def receipt(self, item, phase, value, *, state=None, stage=None):
        with self.connect() as cx:
            cx.execute("UPDATE operations SET phase=?,receipt=? WHERE job_id=? AND digest=?",
                       (phase, canonical(value), item["job_id"], item["digest"]))
            if state is not None:
                cx.execute("UPDATE jobs SET state=?,stage=?,detail=?,retry_at=0,changed=? WHERE id=?",
                           (state, stage, canonical(value), time.time(), item["job_id"]))

    def position(self, job_id, requested):
        with self.connect() as cx:
            cx.execute("BEGIN IMMEDIATE")
            job = cx.execute("SELECT state FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job or job["state"] in TERMINAL:
                raise ValueError("工单不存在或已经结束")
            next_state = job["state"]
            if requested in {"cancel", "run"}:
                next_state = "ready"
            cx.execute("UPDATE jobs SET desired=?,state=?,retry_at=0,changed=? WHERE id=?",
                       (requested, next_state, time.time(), job_id))

    def concurrency(self, fallback, value=None):
        if value is not None:
            if not 1 <= value <= 20:
                raise ValueError("并发数必须为 1–20")
            self.write("INSERT OR REPLACE INTO settings VALUES ('concurrency',?)", (value,))
        rows = self.read("SELECT value FROM settings WHERE name='concurrency'")
        return rows[0]["value"] if rows else fallback

    def priority(self, job_id, value):
        changed = self.write("UPDATE jobs SET priority=? WHERE id=? AND state NOT IN ('complete','cancelled')",
                             (value, job_id))
        if not changed:
            raise ValueError("工单不存在或已经结束")

    def status(self, job_id=None):
        query = "SELECT id,title,desired,state,stage,detail,priority,standard FROM jobs"
        rows = (self.read(query + " WHERE id=?", (job_id,)) if job_id else
                self.read(query + " ORDER BY priority DESC,changed DESC"))
        for row in rows:
            standard = json.loads(row.pop("standard"))
            row["standard"] = standard["version"]
            row["standard_digest"] = digest(standard)
            row["detail"] = json.loads(row["detail"])
            if job_id:
                row["operations"] = []
                for op in self.operations(job_id):
                    receipt = json.loads(op["receipt"] or "{}")
                    row["operations"].append({
                        "tool": op["tool"], "phase": op["phase"], "digest": op["digest"],
                        "batch_id": receipt.get("batch_id"), "native_receipt": receipt,
                    })
                row["approvals"] = self.read("SELECT digest,evidence FROM approvals WHERE job_id=?", (job_id,))
                for approved in row["approvals"]:
                    approved["evidence"] = json.loads(approved["evidence"])
        return rows

    def approve(self, job_id, token, max_cost=None, currency=None, quote_note=None):
        with self.connect() as cx:
            cx.execute("BEGIN IMMEDIATE")
            job = cx.execute("SELECT detail,state FROM jobs WHERE id=?", (job_id,)).fetchone()
            gate = json.loads(job["detail"]).get("approval") if job and job["state"] == "action_required" else None
            if not gate or gate["digest"] != token:
                raise ValueError("工单没有这个待批准版本，先查 status")
            approval = {"kind": gate["kind"], "max_cost": max_cost, "currency": currency, "quote_note": quote_note,
                        "estimated_total": gate.get("estimated_total"), "at_utc": datetime.now(timezone.utc).isoformat()}
            if gate["kind"] in {"media_quote", "image_quote"}:
                if max_cost is None or not currency:
                    raise ValueError("需要 --max-cost 和 --currency")
                cap = money(max_cost)
                estimate = gate.get("estimated_total")
                if estimate is None or gate.get("unpriced_count", 0):
                    if gate["kind"] != "image_quote" or not (quote_note or "").strip() or cap <= 0:
                        raise ValueError("图像需带可核对的外部报价 --quote-note，视频需完整原生报价")
                if estimate and (set(estimate) != {currency} or money(estimate[currency]) > cap):
                    raise ValueError("报价金额或币种超出授权范围")
                if gate["kind"] == "image_quote":
                    approval.update(unit_ids=gate.get("unit_ids"), unpriced_count=gate.get("unpriced_count"))
            cx.execute("INSERT INTO approvals VALUES (?,?,?) ON CONFLICT DO NOTHING",
                       (job_id, token, canonical(approval)))
            cx.execute("UPDATE jobs SET state='ready',retry_at=0,changed=? WHERE id=?",
                       (time.time(), job_id))

    def rework(self, job_id, unit_ids):
        unit_ids = list(dict.fromkeys(unit_ids))
        with self.connect() as cx:
            cx.execute("BEGIN IMMEDIATE")
            job = cx.execute("SELECT detail,state,desired FROM jobs WHERE id=?", (job_id,)).fetchone()
            quality = json.loads(job["detail"]).get("rework") if job and job["state"] == "action_required" else None
            if not quality or job["desired"] != "run" or not set(unit_ids) <= set(quality["eligible_ids"]):
                raise ValueError("返工仅接受当前质检回执中的可返工单元")
            jobs = cx.execute("SELECT args FROM operations WHERE job_id=? AND tool='generate_videos'", (job_id,))
            attempts = dict.fromkeys(unit_ids, 0)
            for item in jobs:
                args = json.loads(item["args"])
                if args.get("force"):
                    for unit in args["target"]["ids"]:
                        if unit in attempts:
                            attempts[unit] += 1
            if any(attempts.values()):
                raise ValueError("单个视频单元已到一次局部返工上限")
            detail = {"rework_request": {"episode": quality["episode"], "unit_ids": unit_ids}}
            cx.execute("UPDATE jobs SET state='ready',stage='rework',detail=?,retry_at=0,changed=? WHERE id=?",
                       (canonical(detail), time.time(), job_id))

    def import_sources(self, files, standard, role, kind, priority, paused, label=None):
        imported = []
        for path in files:
            if path.name.startswith(".") or path.suffix.lower() != ".txt":
                raise ValueError(f"需要普通 .txt 文件 {path.name}")
            with path.open("rb") as stream:
                data = stream.read(INPUT_LIMIT + 1)
            if len(data) > INPUT_LIMIT:
                raise ValueError(f"TXT 文件超过 8 MiB {path.name}")
            source = source_text(data).replace("\r\n", "\n").replace("\r", "\n").strip()
            if not source or "\0" in source:
                raise ValueError(f"TXT 文件没有正文 {path.name}")
            source_hash = digest(source)
            job_id = "dramaflow-" + digest([source_hash, role, kind, digest(standard), label])[:28]
            title = (label or path.stem)[:100] + " [" + job_id[-8:] + "]"
            imported.append((job_id, title, source, source_hash, role, kind, canonical(standard),
                             "paused" if paused else "run", "ready", "intake", "{}", priority, time.time()))
        with self.connect() as cx:
            results = []
            for row in imported:
                added = cx.execute(
                    """INSERT INTO jobs(id,title,source,source_hash,source_role,source_kind,standard,desired,
                    state,stage,detail,priority,changed) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT DO NOTHING""", row).rowcount
                results.append({"id": row[0], "inserted": bool(added)})
        return results


class Worker:
    def __init__(self, db, client):
        self.db = db
        self.client = client

    def tool(self, job, name, **args):
        return self.client.tool(name, {"project": job["id"], **args})

    def get_plan(self, job):
        plan = self.tool(job, "get_workflow_plan")["workflow_plan"]
        if plan.get("schema_version") != 3:
            raise ValueError("不支持的 ArcReel 工作流版本")
        return plan

    def gate(self, job, tool, args, basis, kind=None, details=None, context=None):
        token = digest([tool, args, basis])
        if kind:
            approved = self.db.read("SELECT 1 FROM approvals WHERE job_id=? AND digest=?", (job["id"], token))
            if not approved:
                self.db.save(job["id"], "action_required", tool, {
                    "approval": {"digest": token, "kind": kind, **(details or {})},
                    **(context or {}),
                })
                return
        self.submit(job, tool, args, token)

    def submit(self, job, tool, args, token=None):
        job_id = job["id"]
        token = token or digest([tool, args])
        with self.db.connect() as cx:
            cx.execute("BEGIN IMMEDIATE")
            desired = cx.execute("SELECT desired FROM jobs WHERE id=?", (job_id,)).fetchone()[0]
            if desired != "run":
                return
            added = cx.execute(
                """INSERT INTO operations (job_id,digest,tool,args,phase,started)
                VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                (job_id, token, tool, canonical(args), "sending", time.time())).rowcount
        if not added:
            self.db.save(job_id, "action_required", tool, {"reason": "ArcReel 状态停在已执行的操作", "digest": token})
            return
        operation = {"job_id": job_id, "digest": token}
        try:
            if tool == "create_project":
                if args.get("style"):
                    value = self.client.create_styled_project(args)
                    if value.get("name") != job_id or value.get("project", {}).get("style") != args["style"]:
                        raise ArcReelError("project_style_not_confirmed")
                else:
                    value = self.client.tool(tool, args)
            elif tool == "upload_source":
                value = self.tool(job, tool, **args, content=job["source"])
            else:
                value = self.tool(job, tool, **args)
        except ArcReelError as exc:
            self.db.receipt(operation, "sending", {"error": exc.code})
            self.db.save(job_id, "waiting", tool, {"reason": "等待核对原生回执", "error": exc.code}, 10)
            return
        if batch := value.get("generation_batch"):
            if batch.get("project") != job_id or batch.get("operation") != tool or not batch.get("batch_id"):
                self.db.receipt(operation, "sending", {"error": "unexpected_generation_batch"})
                self.db.save(job_id, "waiting", tool, {"reason": "等待核对原生回执"}, 10)
                return
            self.db.receipt(operation, "batch", {"batch_id": batch["batch_id"]})
        else:
            # Native write returned a structured receipt; store the identity needed for recovery
            result = value.get("generation_result") or {}
            if result.get("blocked") or result.get("failed"):
                self.db.receipt(operation, "failed", {"result": result}, state="action_required", stage=tool)
                return
            self.db.receipt(operation, "done", {"keys": sorted(value)})
        self.db.save(job_id, "waiting" if "generation_batch" in value else "ready", tool)

    def project_exists(self, job):
        matches = [item for item in self.client.tool("list_projects", {})["projects"] if item["name"] == job["id"]]
        if matches and matches[0]["title"] != job["title"]:
            raise ValueError("项目 ID 已被其他项目使用")
        return bool(matches)

    def read_cut(self, job, timeline):
        return self.client.get(f"projects/{quote(job['id'], safe='')}/edit-timelines/{quote(timeline, safe='')}/final-cut",
                               narration="without_narration")

    def reconcile(self, job, op):
        tool, args = op["tool"], json.loads(op["args"])
        if tool == "create_project":
            if self.project_exists(job):
                if args.get("style"):
                    created = self.client.get(f"projects/{quote(job['id'], safe='')}")["project"]
                    if created.get("style") != args["style"]:
                        raise ValueError("恢复时项目风格与工单快照不一致")
                return {"phase": "done", "value": {"reconciled": True}}
        elif tool == "upload_source":
            files = self.tool(job, "list_source_files")["source_files"]["files"]
            for item in files:
                path = item.get("path", "")
                if job["source_role"] == "whole_source" and path != f"source/{args['filename']}":
                    continue
                if not path.startswith("source/"):
                    continue
                value = self.tool(job, "get_source_text", path=path)["source_text"]
                if digest(value["text"].strip()) == job["source_hash"]:
                    return {"phase": "done", "value": {"path": path, "reconciled": True}}
        elif tool == "create_timeline":
            timelines = self.tool(job, "list_timelines", episode=args["episode"])["edit_timelines"]
            if any(item["name"] == args["name"] for item in timelines):
                return {"phase": "done", "value": {"reconciled": True}}
        elif tool == "render_final_cut":
            if self.read_cut(job, args["timeline"]).get("status") == "current":
                return {"phase": "done", "value": {"reconciled": True}}
        elif tool == "confirm_script_review":
            plan = self.tool(job, "get_workflow_plan", episode_id=args["episode_id"])["workflow_plan"]
            if plan["status"].get("content", {}).get("formal_script") == "present":
                return {"phase": "done", "value": {"reconciled": True}}
        else:
            match = self.recover_batch(job, op)
            if match:
                return {"phase": "batch", "value": {"batch_id": match, "reconciled": True}}
        return None

    def recover_batch(self, job, op):
        plan = self.get_plan(job)
        active = plan["next_action"]
        batch_ids = set(active.get("args", {}).get("batch_ids", []))
        for step in plan["steps"]:
            batch_ids.update(task["batch_id"] for task in step.get("tasks", []) if task.get("batch_id"))
        prior = {json.loads(item["receipt"] or "{}").get("batch_id") for item in self.db.operations(job["id"])}
        matches = []
        args = json.loads(op["args"])
        for batch_id in batch_ids - prior:
            batch = self.tool(job, "get_generation_batch", batch_id=batch_id)["generation_batch"]
            if batch["operation"] != op["tool"] or batch["project"] != job["id"]:
                continue
            units = {m["unit_id"] for m in batch["members"]} | {m["unit_id"] for m in batch["skipped"]}
            selected = set(args.get("target", {}).get("ids", []))
            if selected and selected != units:
                continue
            created = datetime.fromisoformat(batch["created_at"].replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if created.timestamp() >= op["started"] - 1:
                matches.append(batch_id)
        return matches[0] if len(matches) == 1 else None

    def poll(self, job, op):
        handle = json.loads(op["receipt"])["batch_id"]
        cancellation = None
        if job["desired"] == "cancel":
            cancellation = self.tool(job, "cancel_generation_batch", batch_id=handle)["generation_batch_cancellation"]
        batch = self.tool(job, "get_generation_batch", batch_id=handle)["generation_batch"]
        if batch["batch_id"] != handle or batch["project"] != job["id"] or batch["operation"] != op["tool"]:
            raise ValueError("ArcReel 批次回执身份不匹配")
        counts = batch["counts"]
        details = {"batch_id": handle, "counts": counts}
        if cancellation is not None:
            details["cancellation"] = cancellation
        if not batch["done"]:
            self.db.save(job["id"], "waiting", op["tool"], details, batch.get("poll_after_seconds") or 8)
            return
        bad = any(counts.get(name, 0) for name in ("failed", "blocked", "cancelled"))
        bad = bad or any(m.get("outcome") == "partial" for m in batch.get("members", []))
        if bad:
            details["problems"] = [{"unit_id": m["unit_id"], "status": m["status"],
                                    "code": (m.get("problem") or {}).get("code"),
                                    "failed_units": m.get("failed_units", [])}
                                   for m in batch.get("members", []) if m["status"] != "succeeded"
                                   or m.get("outcome") == "partial"]
        if job["desired"] == "cancel":
            state = "cancelled"
        else:
            state = "action_required" if bad else "ready"
        self.db.receipt(op, "failed" if bad else "done", details, state=state, stage=op["tool"])

    def render(self, job, plan):
        finished = []
        timelines = self.tool(job, "list_timelines")["edit_timelines"]
        for timeline in timelines:
            if timeline["name"] != TIMELINE_NAME:
                continue
            timeline_id = timeline["id"]
            readout = self.tool(job, "read_timeline", timeline=timeline_id)["edit_timeline"]
            if readout["bgm"]:
                self.db.save(job["id"], "action_required", "render_final_cut",
                             {"reason": "剪辑时间线含背景音乐", "timeline": timeline_id})
                return
            if any(issue["severity"] == "blocking" for issue in readout["issues"]):
                self.db.save(job["id"], "action_required", "render_final_cut",
                             {"reason": "剪辑时间线有阻断项", "timeline": timeline_id, "issues": readout["issues"]})
                return
            status = self.read_cut(job, timeline_id)
            if status["status"] == "current" and status["download_url"]:
                finished.append({key: status[key] for key in ("episode", "timeline_id", "version", "download_url")})
                continue
            args = {"timeline": timeline_id, "revision": readout["revision"], "narration": "without_narration"}
            units = list(dict.fromkeys(clip["unit_id"] for clip in readout["clips"]))
            report = {"units": [], "unresolved": [], "rework_ids": []}
            for offset in range(0, len(units), 4):
                subset = units[offset:offset + 4]
                native = self.tool(job, "inspect_video_units", unit_ids=subset, frames=3)["inspect_video_units"]
                scoped = review_units(native, subset)
                for key in report:
                    report[key].extend(scoped[key])
            context = {"quality": report, "rework": {"episode": timeline["episode"],
                                                     "eligible_ids": report["rework_ids"]}}
            if report["unresolved"] or report["rework_ids"]:
                can_review = all(item["status"] == "ok" and not {"duration_unknown", "duration_exceeds_standard"}
                                 .intersection(item["flags"]) for item in report["units"])
                if can_review:
                    self.gate(job, "render_final_cut", args, report, "quality_review",
                              {"timeline": timeline_id, "unit_ids": report["unresolved"] + report["rework_ids"]},
                              context)
                else:
                    self.db.save(job["id"], "action_required", "render_final_cut", context)
            else:
                self.gate(job, "render_final_cut", args, report)
            return
        expected = plan["status"]["content"]["episode_count"]
        if len(finished) != expected:
            self.db.save(job["id"], "action_required", "render_final_cut",
                         {"reason": "项目已有其他来源的时间线，需确认剪辑交付版本",
                          "episodes": expected, "deliverables": finished})
            return
        self.db.save(job["id"], "complete", "final_cuts", {
            "deliverables": finished,
            "quality_review": "ffmpeg 已生成，画面、声音及衔接仍需抽检",
        })

    def video(self, job, action, script, episode, status, rework=None):
        ids = action["requested_ids"]
        target = {"scope": "selected", "ids": ids} if ids else {"scope": "episode", "episode_id": episode}
        args = {"script": script, "target": target}
        context = {}
        if rework:
            args["force"] = True
            context["rework_request"] = rework
        quote_data = self.tool(job, "generate_videos", **args, preview=True)["video_quote"]
        units = quote_data["units"]
        submitting = [unit for unit in units if unit["outcome"] == "generate"]
        if (not quote_data["submittable"] or not submitting or quote_data["unpriced_count"]
                or not quote_data["estimated_total"] or any(unit["outcome"] == "blocked" for unit in units)
                or any(not 0 < (unit["request_duration_seconds"] or 0) <= 15 for unit in submitting)):
            self.db.save(job["id"], "action_required", "generate_videos",
                         {"reason": "视频预检失败、报价不完整或实际请求时长超出15秒", "quote": quote_data, **context})
            return
        prompts = {}
        for unit in submitting:
            unit_id = unit["unit_id"]
            preview = self.tool(job, "get_prompt_preview", script=script, item_id=unit_id)["prompt_preview"]["video"]
            if not preview or preview.get("unavailable") or not preview.get("text"):
                self.db.save(job["id"], "action_required", "generate_videos",
                             {"reason": "原生视频提示词预览不可用", "unit_id": unit_id, **context})
                return
            if not NO_SCORE.search(preview["text"]):
                self.db.save(job["id"], "action_required", "generate_videos",
                             {"reason": "实际送模提示词缺少 non_diegetic_music: N/A", "unit_id": unit_id, **context})
                return
            prompts[unit_id] = digest(preview)
        confirms = quote_data["confirmed_request_durations"]
        if confirms:
            args["confirmed_request_durations"] = confirms
        # The fresh native preview and exact priced units are bound to a one-use approval
        attempt = sum(json.loads(op["args"]).get("force", False) for op in self.db.operations(job["id"])) if rework else 0
        self.gate(job, "generate_videos", args, [status["project_revision"], quote_data, prompts, attempt],
                  "media_quote", {"estimated_total": quote_data["estimated_total"],
                                  "quote": quote_data, "prompt_digests": prompts}, context)

    def assets(self, job, episode, basis):
        # REST preview and the MCP submit share ArcReel's episode-scoped asset planner
        preview = self.client.preview_asset_sheets(job["id"], episode)
        targets, skipped = preview["targets"], preview["skipped"]
        estimate, unpriced = preview["estimated_cost"], preview["unpriced_count"]
        if not isinstance(targets, list) or not isinstance(skipped, list):
            raise ValueError("资产预检目标格式无效")
        unit_ids = [target["unit_id"] for target in targets]
        if (any(not isinstance(unit_id, str) or not unit_id for unit_id in unit_ids)
                or len(set(unit_ids)) != len(unit_ids) or type(unpriced) is not int or not 0 <= unpriced <= len(unit_ids)):
            raise ValueError("资产预检目标或未定价项数无效")
        if estimate is not None:
            if not isinstance(estimate, dict) or not estimate:
                raise ValueError("资产预检金额格式无效")
            for currency, amount in estimate.items():
                if not currency or type(amount) not in (int, float):
                    raise ValueError("资产预检金额格式无效")
                money(amount)
        if bool(estimate) != (len(unit_ids) > unpriced):
            raise ValueError("原生资产预检金额和未定价数量不匹配")
        details = {"episode_id": episode, "unit_ids": unit_ids, "estimated_total": estimate,
                   "unpriced_count": unpriced, "targets": targets, "skipped": skipped}
        if not unit_ids:
            if skipped and all(item["reason"] == "generating" for item in skipped):
                self.db.save(job["id"], "waiting", "generate_assets", details, 10)
            else:
                self.db.save(job["id"], "action_required", "generate_assets",
                             {**details, "reason": "原生预检没有可生成的资产"})
            return
        self.gate(job, "generate_assets", {"episode_id": episode}, [basis, details], "image_quote", details)

    def advance(self, job, plan, standard):
        action = plan["next_action"]
        kind = action["type"]
        status = plan["status"]
        args = action["args"]
        target = status.get("target") or {}
        script = target.get("script_filename")
        episode = args.get("episode_id") or target.get("episode")
        instructions = standard["instructions"]
        basis = [status["project_revision"], status.get("source_revision"), args, action["requested_ids"]]

        if kind == "plan_episodes":
            self.gate(job, kind, {"instructions": instructions[kind]}, basis)
        elif kind == "prepare_script_plan":
            self.gate(job, "generate_script_plan",
                      {"episode_id": episode, "instructions": instructions["generate_script_plan"]}, basis)
        elif kind == "confirm_script_plan":
            content = self.tool(job, "get_script_plan_content", episode_id=episode)["script_plan_content"]
            if (status.get("content") or {}).get("formal_script") not in (None, "absent"):
                self.db.save(job["id"], "action_required", kind, {"reason": "项目已有正式脚本，需要人工处理覆盖"})
                return
            review = {"episode_id": episode, "script_plan_revision": content["revision"],
                      "blocking_issues": content["blocking_issues"], "soft_violations": content["soft_violations"]}
            units = content["content"].get("units", []) if isinstance(content["content"], dict) else []
            invalid_units = [item.get("unit_id", "?") for item in units if type(item.get("duration_seconds")) is not int
                             or not 1 <= item["duration_seconds"] <= 15]
            if review["blocking_issues"] or invalid_units or (
                    status["project"]["generation_mode"] == "reference_video" and not units):
                self.db.save(job["id"], "action_required", kind,
                             {**review, "reason": "剧本预审需修正", "invalid_duration_units": invalid_units})
                return
            self.gate(job, "confirm_script_review", {"episode_id": episode}, [basis, content],
                      "script_review", review)
        elif kind in {"author_prompts", "generate_script"}:
            tool = "generate_episode_script"
            request = {"episode_id": episode, "instructions": instructions[tool]}
            if kind == "author_prompts" and action["requested_ids"]:
                request["entry_ids"] = action["requested_ids"]
            self.gate(job, tool, request, basis)
        elif kind == "generate_asset_sheets":
            self.assets(job, episode, basis)
        elif kind == "generate_storyboards":
            self.gate(job, kind, {"script": script}, basis, "image_quote",
                      {"episode_id": episode, "unit_ids": action["requested_ids"], "estimated_total": None})
        elif kind in {"generate_videos", "confirm_request_duration"} and script:
            self.video(job, action, script, episode, status)
        elif kind == "create_edit_timeline":
            self.gate(job, "create_timeline", {"from": "script", "episode": episode, "name": TIMELINE_NAME}, basis)
        elif kind == "wait_for_task":
            self.db.save(job["id"], "waiting", kind, args, args.get("poll_after_seconds") or 10)
        elif kind == "none" and (status.get("content") or {}).get("project_complete"):
            self.render(job, plan)
        else:
            self.db.save(job["id"], "action_required", kind, {
                "reason": action["reason"], "args": args, "blockers": plan["blockers"], "episode_id": episode,
            })

    def process(self, job):
        job_id = job["id"]
        operations = self.db.operations(job_id)
        for op in operations:
            if op["phase"] == "sending":
                started_ago = time.time() - op["started"]
                result = self.reconcile(job, op)
                if result:
                    self.db.receipt(op, result["phase"], result["value"])
                    self.db.save(job_id, "ready", op["tool"])
                else:
                    self.db.save(job_id, "action_required" if started_ago > 120 else "waiting", op["tool"], {
                        "reason": "原生回执待核对，工厂保留发送记录", "digest": op["digest"],
                        **json.loads(op["receipt"] or "{}"),
                    }, 10)
                return
            if op["phase"] == "batch":
                self.poll(job, op)
                return

        if job["desired"] == "cancel":
            self.db.save(job_id, "cancelled", job["stage"], {"reason": "工厂已停止后续步骤，已完成产物保留"})
            return
        if job["desired"] != "run":
            return
        standard = json.loads(job["standard"])
        finished_tools = {op["tool"] for op in operations if op["phase"] == "done"}
        if "create_project" not in finished_tools:
            if self.project_exists(job):
                raise ValueError("同名项目存在，工厂没有创建凭据")
            self.submit(job, "create_project", {
                **standard["project"], "name": job_id, "title": job["title"],
            })
        elif "upload_source" not in finished_tools:
            self.submit(job, "upload_source", {
                "filename": "novel.txt", "role": job["source_role"], "source_kind": job["source_kind"],
            })
        else:
            if request := json.loads(job["detail"]).get("rework_request"):
                episode = request["episode"]
                plan = self.tool(job, "get_workflow_plan", episode_id=episode)["workflow_plan"]
                status = plan["status"]
                script = status["target"]["script_filename"]
                self.video(job, {"requested_ids": request["unit_ids"]}, script, episode, status, rework=request)
            else:
                self.advance(job, self.get_plan(job), standard)

    def process_safely(self, job):
        try:
            self.process(job)
        except ArcReelError as exc:
            context = {k: v for k, v in json.loads(job["detail"]).items() if k == "rework_request"}
            self.db.save(job["id"], "waiting", job["stage"],
                         {"reason": "原生查询暂时失败", "error": exc.code, **context}, 15)
        except (KeyError, TypeError, ValueError) as exc:
            self.db.save(job["id"], "action_required", job["stage"],
                         {"reason": "原生回执需要核对", "error": str(exc)})

    def tick(self, concurrency):
        concurrency = self.db.concurrency(concurrency)
        lock_path = self.db.path.with_suffix(self.db.path.suffix + ".lock")
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"processed": [], "busy": True}
            # Active projects occupy media concurrency even between native poll ticks
            pending = self.db.read(
                """SELECT * FROM jobs WHERE state NOT IN ('complete','cancelled') AND (
                desired='cancel' OR EXISTS(SELECT 1 FROM operations WHERE job_id=jobs.id AND phase IN ('sending','batch')))
                ORDER BY changed""")
            due = time.time()
            selected = [job for job in pending if job["retry_at"] <= due and job["state"] != "action_required"]
            slots = max(0, concurrency - len(pending))
            if slots:
                selected.extend(self.db.read(
                    """SELECT * FROM jobs WHERE desired='run' AND state IN ('ready','waiting') AND retry_at<=?
                    AND NOT EXISTS(SELECT 1 FROM operations WHERE job_id=jobs.id AND phase IN ('sending','batch'))
                    ORDER BY priority DESC,changed LIMIT ?""", (due, slots)))
            if selected:
                with ThreadPoolExecutor(max_workers=concurrency) as pool:
                    list(pool.map(self.process_safely, selected))
            return {"processed": [job["id"] for job in selected], "concurrency": concurrency}


def load_standard(path):
    standard = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(standard.get("version"), str)
            or not isinstance(standard.get("project"), dict)
            or not all(isinstance(standard.get("instructions", {}).get(key), str) for key in TAGS)):
        raise ValueError("生产标准缺少 version、project 或三阶段 instructions")
    return standard


def client_from_env(path):
    values = {name: os.environ.get(name) for name in ("ARCREEL_MCP_URL", "ARCREEL_API_KEY")}
    if path:
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, val = line.strip().partition("=")
            if sep and key in values and values[key] is None:
                values[key] = val.strip().strip("'\"")
    if not all(values.values()):
        raise ValueError("需要 ARCREEL_MCP_URL 和 ARCREEL_API_KEY")
    return ArcReel(values["ARCREEL_MCP_URL"], values["ARCREEL_API_KEY"])


def wait_batch(client, project, batch_id, timeout):
    deadline = time.monotonic() + timeout
    args = {"project": project, "batch_id": batch_id}
    while True:
        value = client.tool("get_generation_batch", args)["generation_batch"]
        if value["project"] != project or value["batch_id"] != batch_id:
            raise ValueError("ArcReel 批次回执身份不匹配")
        result = {**args, "operation": value["operation"], "done": value["done"], "counts": value["counts"]}
        if value["done"]:
            result["problems"] = [
                {"unit_id": item["unit_id"], "status": item["status"],
                 "code": (item.get("problem") or {}).get("code"), "failed_units": item.get("failed_units", [])}
                for item in value["members"] if item["status"] != "succeeded" or item.get("outcome") == "partial"
            ]
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {**result, "wait_timed_out": True}
        time.sleep(min(max(value.get("poll_after_seconds") or 15, 5), remaining))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--standard", type=Path, default=DEFAULT_STANDARD)
    parser.add_argument("--env-file", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("import")
    ingest.add_argument("files", nargs="+", type=Path)
    ingest.add_argument("--priority", type=int, default=0)
    ingest.add_argument("--paused", action="store_true")
    ingest.add_argument("--label", help="单文件样片编号；允许为同一原文登记独立对比项目")
    ingest.add_argument("--source-role", choices=("whole_source", "episode"), default="whole_source")
    ingest.add_argument("--source-kind", choices=("novel", "screenplay"), default="novel")
    status = commands.add_parser("status")
    status.add_argument("id", nargs="?")
    watch = commands.add_parser("wait-batch", help="只读等待已提交的原生 ArcReel 批次")
    watch.add_argument("project")
    watch.add_argument("batch_id")
    watch.add_argument("--timeout", type=int, default=1800)
    for command in ("pause", "resume", "cancel", "cost"):
        commands.add_parser(command).add_argument("id")
    concurrency = commands.add_parser("concurrency")
    concurrency.add_argument("value", type=int, nargs="?")
    priority = commands.add_parser("priority")
    priority.add_argument("id")
    priority.add_argument("value", type=int)
    rework = commands.add_parser("rework")
    rework.add_argument("id")
    rework.add_argument("unit_ids", nargs="+")
    approval = commands.add_parser("approve")
    approval.add_argument("id")
    approval.add_argument("digest")
    approval.add_argument("--max-cost")
    approval.add_argument("--currency")
    approval.add_argument("--quote-note")
    for command in ("tick", "run"):
        dispatch = commands.add_parser(command)
        dispatch.add_argument("--concurrency", type=int, default=2)
        if command == "run":
            dispatch.add_argument("--interval", type=float, default=5)
    opts = parser.parse_args(argv)
    os.umask(0o077)
    try:
        if opts.command == "wait-batch":
            if not 0 <= opts.timeout <= 3600:
                raise ValueError("等待时限应为 0–3600 秒")
            result = wait_batch(client_from_env(opts.env_file), opts.project, opts.batch_id, opts.timeout)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        state = State(opts.state)
        if opts.command == "import":
            if opts.label and len(opts.files) != 1:
                raise ValueError("--label 只用于单条样片")
            result = state.import_sources(opts.files, load_standard(opts.standard), opts.source_role, opts.source_kind,
                                          opts.priority, opts.paused, opts.label)
        elif opts.command == "status":
            result = state.status(opts.id)
        elif opts.command in {"pause", "resume", "cancel"}:
            desired = {"pause": "paused", "resume": "run", "cancel": "cancel"}[opts.command]
            state.position(opts.id, desired)
            result = state.status(opts.id)
        elif opts.command == "concurrency":
            result = {"concurrency": state.concurrency(2, opts.value)}
        elif opts.command == "priority":
            state.priority(opts.id, opts.value)
            result = state.status(opts.id)
        elif opts.command == "approve":
            state.approve(opts.id, opts.digest, opts.max_cost, opts.currency, opts.quote_note)
            result = state.status(opts.id)
        elif opts.command == "rework":
            state.rework(opts.id, opts.unit_ids)
            result = state.status(opts.id)
        elif opts.command == "cost":
            state.job(opts.id)
            result = {"project": opts.id, "source": "ArcReel usage/records",
                      "generation_costs": client_from_env(opts.env_file).usage(opts.id)}
        else:
            if not 1 <= opts.concurrency <= 20 or getattr(opts, "interval", 1) <= 0:
                raise ValueError("并发数必须为 1–20，查询间隔须大于零")
            worker = Worker(state, client_from_env(opts.env_file))
            if opts.command == "tick":
                result = worker.tick(opts.concurrency)
            else:
                while True:
                    worker.tick(opts.concurrency)
                    time.sleep(opts.interval)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ArcReelError, OSError, InvalidOperation, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
