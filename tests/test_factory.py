import json
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from factory import ArcReelError, State, Worker, digest, wait_batch
from arcreel_client import ArcReel
from factory_quality import review_units


STANDARD = {
    "version": "test-1",
    "project": {"content_mode": "drama", "generation_mode": "reference_video"},
    "instructions": {
        "plan_episodes": "保持章节",
        "generate_script_plan": "保持台词",
        "generate_episode_script": "无背景音乐",
    },
}


class WaitBatchTests(unittest.TestCase):
    def test_native_batch_waits_via_read_only_calls_and_returns_failure_units(self):
        client = Mock()
        batch = {"project": "project-a", "batch_id": "batch-a", "operation": "generate_videos",
                 "done": False, "counts": {"running": 1}, "poll_after_seconds": 7}
        failed = dict(batch, done=True, counts={"failed": 1},
                      members=[{"unit_id": "E1U1", "status": "failed", "problem": {"code": "provider_error"}}])
        client.tool.side_effect = [{"generation_batch": batch}, {"generation_batch": failed}]
        with patch("factory.time.sleep") as sleep:
            result = wait_batch(client, "project-a", "batch-a", 60)
        self.assertEqual(["get_generation_batch", "get_generation_batch"],
                         [call.args[0] for call in client.tool.call_args_list])
        sleep.assert_called_once_with(7)
        self.assertEqual("provider_error", result["problems"][0]["code"])


class QualityTests(unittest.TestCase):
    def test_detected_failures_only_flag_the_affected_video_versions(self):
        native = {"units": [
            {"unit_id": "E1U1", "version": 2, "status": "ok",
             "signals": {"duration_seconds": 6, "black": [], "freeze": []}},
            {"unit_id": "E1U2", "version": 1, "status": "ok",
             "signals": {"duration_seconds": 6,
                         "black": [{"start": 0, "end": 3}, {"start": 2, "end": 6}], "freeze": []}},
            {"unit_id": "E1U3", "version": 3, "status": "ok",
             "signals": {"duration_seconds": 10, "black": [], "freeze": [{"start": 6, "end": 9}]}},
        ]}
        report = review_units(native, ["E1U1", "E1U2", "E1U3", "E1U4"])
        self.assertEqual(["E1U2"], report["rework_ids"])
        self.assertEqual(["E1U3", "E1U4"], report["unresolved"])
        self.assertEqual([], report["units"][0]["flags"])
        self.assertEqual(2, report["units"][0]["version"])


class FakeArcReel:
    def __init__(self):
        self.calls = []
        self.projects = {}
        self.sources = {}
        self.batches = {}
        self.fail_write = None

    def tool(self, name, args):
        self.calls.append((name, args))
        if name == "list_projects":
            return {"projects": list(self.projects.values())}
        if name == "create_project":
            self.projects[args["name"]] = args
            if self.fail_write == name:
                raise ArcReelError("URLError")
            return {"project": args}
        if name == "upload_source":
            key = (args["project"], "source/" + args["filename"])
            self.sources[key] = args["content"]
            return {"source": {"path": key[1]}}
        if name == "get_generation_batch":
            return {"generation_batch": self.batches[args["batch_id"]]}
        if name == "cancel_generation_batch":
            batch = self.batches[args["batch_id"]]
            batch.update(done=True, counts={"queued": 0, "cancelled": 1})
            return {"generation_batch_cancellation": {"cancelled": ["t1"]}}
        raise AssertionError((name, args))

    def seen(self, name):
        return [args for tool, args in self.calls if name == tool]

    def create_styled_project(self, args):
        self.calls.append(("create_styled_project", args))
        self.projects[args["name"]] = args
        return {"name": args["name"], "project": args}


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.db = State(self.path / "queue.db")
        self.arc = FakeArcReel()
        self.worker = Worker(self.db, self.arc)

    def import_sources(self, *stories):
        paths = []
        for index, story in enumerate(stories):
            path = self.path / f"小说{index}.txt"
            path.write_text(story, encoding="utf-8")
            paths.append(path)
        return self.db.import_sources(paths, STANDARD, "whole_source", "novel", 0, False)

    def due(self, job_id):
        self.db.write("UPDATE jobs SET retry_at=0 WHERE id=?", (job_id,))

    def test_two_files_dispatch_to_two_native_projects_and_dedup_by_content(self):
        created = self.import_sources("雨下了。", "门开了。")
        self.assertEqual(2, len(self.worker.tick(2)["processed"]))
        self.assertCountEqual([item["id"] for item in created], self.arc.projects)
        self.assertEqual([False, False], [row["inserted"] for row in self.import_sources("雨下了。", "门开了。")])
        self.assertEqual(2, len(self.worker.tick(2)["processed"]))
        self.assertEqual({"雨下了。", "门开了。"}, set(self.arc.sources.values()))
        self.assertEqual(2, len(self.arc.seen("create_project")))
        self.assertEqual(2, len(self.arc.seen("upload_source")))

    def test_new_native_project_inherits_the_frozen_style(self):
        path = self.path / "小说.txt"
        path.write_text("铜铃轻响。", encoding="utf-8")
        standard = deepcopy(STANDARD)
        standard["project"]["style"] = "统一场景主光和材质"
        job_id = self.db.import_sources([path], standard, "whole_source", "novel", 0, False)[0]["id"]
        standard["project"]["style"] = "另一种风格"
        self.worker.tick(1)
        self.assertEqual("统一场景主光和材质", self.arc.projects[job_id]["style"])
        self.assertEqual(1, len(self.arc.seen("create_styled_project")))
        self.assertEqual([], self.arc.seen("create_project"))

    def test_restarted_worker_recovers_committed_project_with_missing_receipt(self):
        job_id = self.import_sources("雨下了。")[0]["id"]
        self.arc.fail_write = "create_project"
        self.worker.tick(1)
        self.assertEqual("sending", self.db.operations(job_id)[0]["phase"])

        state_after_restart = State(self.path / "queue.db")
        worker_after_restart = Worker(state_after_restart, self.arc)
        self.due(job_id)
        worker_after_restart.tick(1)
        worker_after_restart.tick(1)
        self.assertEqual(1, len(self.arc.seen("create_project")))
        self.assertEqual(1, len(self.arc.seen("upload_source")))

    def test_unconfirmed_paid_call_is_never_resubmitted(self):
        job_id = self.import_sources("旧电话响起。")[0]["id"]
        sent = []
        original = self.arc.tool

        def lost_receipt(name, args):
            if name == "generate_videos":
                sent.append(args)
                raise ArcReelError("TimeoutError")
            if name == "get_workflow_plan":
                return {"workflow_plan": {"schema_version": 3, "next_action": {"type": "generate_videos"}, "steps": []}}
            return original(name, args)

        self.arc.tool = lost_receipt
        job = self.db.job(job_id)
        args = {"script": "episode_1.json", "target": {"scope": "selected", "ids": ["E1U1"]}}
        self.worker.submit(job, "generate_videos", args)
        self.db.write("UPDATE operations SET started=? WHERE job_id=?", (time.time() - 130, job_id))
        self.due(job_id)
        worker_after_restart = Worker(State(self.path / "queue.db"), self.arc)
        worker_after_restart.tick(1)
        self.assertEqual("action_required", self.db.job(job_id)["state"])
        self.db.position(job_id, "run")
        worker_after_restart.tick(1)
        self.assertEqual(1, len(sent))

    def test_ambiguous_receipt_recovers_unique_new_batch_and_cancels_only_queue(self):
        job_id = self.import_sources("门开了。")[0]["id"]
        self.arc.batches["b1"] = {
            "batch_id": "b1", "operation": "generate_videos", "project": job_id,
            "created_at": "2099-01-01T00:00:00Z", "members": [{"unit_id": "E1U1"}], "skipped": [],
            "counts": {"queued": 1}, "done": False,
        }
        original = self.arc.tool

        def lost_receipt(name, args):
            if name == "generate_videos":
                raise ArcReelError("TimeoutError")
            if name == "get_workflow_plan":
                action = {"type": "wait_for_task", "args": {"batch_ids": ["b1"]}}
                return {"workflow_plan": {"schema_version": 3, "next_action": action, "steps": []}}
            return original(name, args)

        self.arc.tool = lost_receipt
        args = {"script": "episode_1.json", "target": {"scope": "selected", "ids": ["E1U1"]}}
        self.worker.submit(self.db.job(job_id), "generate_videos", args)
        self.due(job_id)
        self.worker.tick(1)
        self.assertEqual("batch", self.db.operations(job_id)[0]["phase"])
        self.db.position(job_id, "cancel")
        # Native queue returns cancelled member status
        self.arc.batches["b1"]["members"][0]["status"] = "cancelled"
        self.worker.tick(1)
        self.assertEqual("cancelled", self.db.job(job_id)["state"])
        self.assertEqual([{"project": job_id, "batch_id": "b1"}], self.arc.seen("cancel_generation_batch"))

    def test_approval_binds_exact_scope_and_priced_currency(self):
        job_id = self.import_sources("门开了。")[0]["id"]
        job = self.db.job(job_id)
        args = {"script": "episode_1.json", "target": {"scope": "selected", "ids": ["E1U1"]}}
        priced = {"estimated_total": {"CNY": 3.25}}
        self.worker.gate(job, "generate_videos", args, "v1", "media_quote", priced)
        token = digest(["generate_videos", args, "v1"])
        with self.assertRaises(ValueError):
            self.db.approve(job_id, token, "3", "CNY")
        with self.assertRaises(ValueError):
            self.db.approve(job_id, token, "4", "USD")
        self.db.approve(job_id, token, "3.25", "CNY")
        self.worker.gate(job, "generate_videos", args, "v2", "media_quote", priced)
        self.assertFalse(self.db.operations(job_id))
        self.assertNotEqual(token, json.loads(self.db.job(job_id)["detail"])["approval"]["digest"])

    def test_pause_blocks_new_writes_and_resume_starts_queue(self):
        job_id = self.import_sources("门开了。")[0]["id"]
        self.db.position(job_id, "paused")
        self.assertEqual([], self.worker.tick(1)["processed"])
        self.assertEqual([], self.arc.calls)
        self.db.position(job_id, "run")
        self.assertEqual([job_id], self.worker.tick(1)["processed"])
        self.assertEqual(1, len(self.arc.seen("create_project")))

    def test_priority_and_concurrency_changes_take_effect_next_tick(self):
        first, second = [created["id"] for created in self.import_sources("电话响了。", "窗帘摇晃。")]
        self.db.priority(second, 5)
        self.db.concurrency(2, 1)
        self.assertEqual([second], self.worker.tick(2)["processed"])
        self.assertNotIn(first, self.arc.projects)
        self.db.concurrency(2, 2)
        self.assertCountEqual([first, second], self.worker.tick(1)["processed"])

    def test_script_review_blocks_invalid_native_result_and_reports_soft_issues(self):
        job_id = self.import_sources("雨落。")[0]["id"]
        content = {"blocking_issues": [{"code": "unregistered_speaker"}], "soft_violations": [{"line": 1}],
                   "revision": "r1", "content": {"units": [{"unit_id": "E1U1", "duration_seconds": 16}]}}
        self.arc.tool = lambda name, args: {"script_plan_content": content}
        plan = {"status": {"project": {"generation_mode": "reference_video"}, "project_revision": "p1"},
                "next_action": {"type": "confirm_script_plan", "args": {"episode_id": 1}, "requested_ids": []}}
        self.worker.advance(self.db.job(job_id), plan, STANDARD)
        detail = self.db.status(job_id)[0]["detail"]
        self.assertEqual(["E1U1"], detail["invalid_duration_units"])
        self.assertEqual([{"code": "unregistered_speaker"}], detail["blocking_issues"])
        self.assertNotIn("approval", detail)

        content["blocking_issues"].clear()
        content["content"]["units"][0]["duration_seconds"] = 15
        self.worker.advance(self.db.job(job_id), plan, STANDARD)
        approval = self.db.status(job_id)[0]["detail"]["approval"]
        self.assertEqual([{"line": 1}], approval["soft_violations"])
        self.assertEqual("script_review", approval["kind"])

    def test_rendered_prompt_requires_no_music_marker_before_media_gate(self):
        job_id = self.import_sources("门开了。")[0]["id"]
        estimate = {"unpriced_count": 0, "estimated_total": {"CNY": 2}, "submittable": True,
                    "units": [{"unit_id": "E1U1", "outcome": "generate", "request_duration_seconds": 6}],
                    "confirmed_request_durations": {}}
        prompt = {"text": "Shot starts beside the door", "unavailable": None}

        def preflight(name, args):
            if name == "generate_videos":
                self.assertTrue(args["preview"])
                return {"video_quote": estimate}
            return {"prompt_preview": {"video": prompt}}

        self.arc.tool = preflight
        action = {"requested_ids": ["E1U1"]}
        status = {"project_revision": "p1"}
        self.worker.video(self.db.job(job_id), action, "episode_1.json", 1, status)
        self.assertNotIn("approval", self.db.status(job_id)[0]["detail"])
        prompt["text"] += "\nnon_diegetic_music: N/A"
        self.worker.video(self.db.job(job_id), action, "episode_1.json", 1, status)
        self.assertIn("E1U1", self.db.status(job_id)[0]["detail"]["approval"]["prompt_digests"])

    def test_usage_keeps_unknown_prices_distinct_from_free_calls(self):
        client = ArcReel("http://127.0.0.1:1241/mcp", "example")
        image = {"id": 1, "provider": "p", "model": "im", "media_type": "image", "currency": "CNY",
                 "cost_amount": None}
        video = {**image, "id": 2, "model": "vi", "media_type": "video", "cost_amount": 0}
        client.get = lambda path, **query: {"items": [image, video], "next_cursor": None}
        image_summary, video_summary = client.usage("project")
        self.assertIsNone(image_summary["amount"])
        self.assertEqual(1, image_summary["unpriced_calls"])
        self.assertEqual(0, video_summary["amount"])
        self.assertEqual(1, video_summary["priced_calls"])

    def test_asset_preview_uses_scoped_native_rest_request(self):
        client = ArcReel("http://127.0.0.1:1241/mcp", "example")
        client.request = lambda url, document: (url, document)
        self.assertEqual(("http://127.0.0.1:1241/api/v1/projects/drama%2Ftest/asset-sheets/batch/preview",
                          {"episode_id": 4}), client.preview_asset_sheets("drama/test", 4))

    def test_asset_approval_binds_fresh_target_details_and_native_cost(self):
        job_id = self.import_sources("撑伞回来的客人。")[0]["id"]
        target = {"unit_id": "character/客人", "asset_type": "character", "name": "客人",
                  "derivative": None, "depends_on": None}
        preview = {"targets": [target], "skipped": [], "estimated_cost": {"CNY": 0.69}, "unpriced_count": 0}
        self.arc.preview_asset_sheets = lambda project, episode: preview
        job = self.db.job(job_id)
        self.worker.assets(job, 1, "revision")
        gate = self.db.status(job_id)[0]["detail"]["approval"]
        self.assertEqual([target], gate["targets"])
        self.assertEqual({"CNY": 0.69}, gate["estimated_total"])
        with self.assertRaises(ValueError):
            self.db.approve(job_id, gate["digest"], "0.68", "CNY")
        self.db.approve(job_id, gate["digest"], "0.69", "CNY")

        target["depends_on"] = "character/旧客人"
        self.worker.assets(job, 1, "revision")
        revised = self.db.status(job_id)[0]["detail"]["approval"]
        self.assertNotEqual(revised["digest"], gate["digest"])
        self.assertFalse(self.db.operations(job_id))

        self.db.approve(job_id, revised["digest"], "0.69", "CNY")
        self.arc.tool = lambda tool, args: {"generation_batch": {"batch_id": "assets-1", "project": args["project"],
                                                                "operation": tool}}
        self.worker.assets(job, 1, "revision")
        self.assertEqual("assets-1", self.db.status(job_id)[0]["operations"][0]["batch_id"])

    def test_partly_priced_assets_need_note_and_cap_covering_known_subtotal(self):
        job_id = self.import_sources("电话铃响。")[0]["id"]
        preview = {"targets": [{"unit_id": "scene/办公室"}, {"unit_id": "prop/电话"}], "skipped": [],
                   "estimated_cost": {"CNY": 0.20}, "unpriced_count": 1}
        self.arc.preview_asset_sheets = lambda project, episode: preview
        self.worker.assets(self.db.job(job_id), 1, "revision")
        gate = self.db.status(job_id)[0]["detail"]["approval"]
        with self.assertRaises(ValueError):
            self.db.approve(job_id, gate["digest"], "1", "CNY")
        with self.assertRaises(ValueError):
            self.db.approve(job_id, gate["digest"], "0.10", "CNY", "供应商报价单 A")
        self.db.approve(job_id, gate["digest"], "1", "CNY", "供应商报价单 A")
        evidence = self.db.status(job_id)[0]["approvals"][0]["evidence"]
        self.assertEqual(1, evidence["unpriced_count"])
        self.assertEqual({"CNY": 0.20}, evidence["estimated_total"])


if __name__ == "__main__":
    unittest.main()
