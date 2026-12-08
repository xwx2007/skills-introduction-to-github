import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dashboard.server import DashboardServer, SAMPLE_TASKS, TaskStore


class DashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        store = TaskStore(Path(self.temp_dir.name) / "tasks.json")
        self.server = DashboardServer(("127.0.0.1", 0), store)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp_dir.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base_url + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            response = urlopen(request)
        except HTTPError as error:
            return error.code, json.loads(error.read())
        with response:
            body = response.read()
            if response.headers.get_content_type() == "application/json":
                body = json.loads(body)
            return response.status, body

    def test_lists_seed_tasks_and_serves_dashboard(self):
        status, tasks = self.request("/api/tasks")
        self.assertEqual(status, 200)
        self.assertEqual([task["id"] for task in tasks], [task["id"] for task in SAMPLE_TASKS])
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Orbit", page)
        status, icon = self.request("/favicon.svg")
        self.assertEqual(status, 200)
        self.assertIn(b"<svg", icon)

    def test_task_can_be_created_completed_and_deleted(self):
        status, task = self.request("/api/tasks", "POST", {
            "title": "完成今天的阅读",
            "category": "study",
            "priority": "high",
            "due_date": "2026-12-08",
        })
        self.assertEqual(status, 201)
        self.assertEqual(task["title"], "完成今天的阅读")

        status, updated = self.request(f"/api/tasks/{task['id']}", "PATCH", {"completed": True})
        self.assertEqual(status, 200)
        self.assertTrue(updated["completed"])

        status, result = self.request(f"/api/tasks/{task['id']}", "DELETE")
        self.assertEqual((status, result), (200, {"ok": True}))
        status, tasks = self.request("/api/tasks")
        self.assertEqual(status, 200)
        self.assertNotIn(task["id"], [item["id"] for item in tasks])

    def test_rejects_invalid_task_input_and_missing_ids(self):
        status, result = self.request("/api/tasks", "POST", {
            "title": "  ",
            "category": "study",
            "priority": "high",
        })
        self.assertEqual(status, 400)
        self.assertIn("计划内容", result["error"])
        status, result = self.request("/api/tasks/missing", "PATCH", {"completed": True})
        self.assertEqual(status, 404)
        self.assertIn("找不到", result["error"])

    def test_rejects_cross_origin_and_non_json_mutations(self):
        payload = {"title": "跨域计划", "category": "study", "priority": "high"}
        status, result = self.request(
            "/api/tasks",
            "POST",
            payload,
            {"Origin": "https://attacker.example"},
        )
        self.assertEqual(status, 403)
        self.assertIn("跨域", result["error"])

        status, result = self.request(
            "/api/tasks",
            "POST",
            payload,
            {"Content-Type": "text/plain"},
        )
        self.assertEqual(status, 415)
        self.assertIn("JSON", result["error"])


if __name__ == "__main__":
    unittest.main()
