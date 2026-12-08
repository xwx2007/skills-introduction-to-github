#!/usr/bin/env python3
"""Serve the Orbit dashboard and its small, file-backed task API."""

import json
import threading
import uuid
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
MAX_BODY_SIZE = 16_384
VALID_CATEGORIES = {"study", "life"}
VALID_PRIORITIES = {"high", "medium", "low"}

SAMPLE_TASKS = [
    {"id": "sample-1", "title": "读 20 分钟正在学习的内容", "category": "study", "priority": "high", "due_date": "", "completed": False},
    {"id": "sample-2", "title": "整理本周的学习笔记", "category": "study", "priority": "medium", "due_date": "", "completed": False},
    {"id": "sample-3", "title": "散步或拉伸，让身体放松一下", "category": "life", "priority": "low", "due_date": "", "completed": False},
    {"id": "sample-4", "title": "给重要的人发一条问候", "category": "life", "priority": "medium", "due_date": "", "completed": True},
]


class TaskStore:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()

    def _read(self):
        if not self.path.exists():
            return [dict(task) for task in SAMPLE_TASKS]
        with self.path.open(encoding="utf-8") as data_file:
            tasks = json.load(data_file)
        if not isinstance(tasks, list):
            raise ValueError("Stored task data must be a list")
        return tasks

    def _write(self, tasks):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary_path.open("w", encoding="utf-8") as data_file:
                json.dump(tasks, data_file, ensure_ascii=False, indent=2)
                data_file.write("\n")
            temporary_path.replace(self.path)
        finally:
            temporary_path.unlink(missing_ok=True)

    def list(self):
        with self.lock:
            tasks = self._read()
            if not self.path.exists():
                self._write(tasks)
            return tasks

    def create(self, task):
        with self.lock:
            tasks = self._read()
            created = {
                "id": uuid.uuid4().hex,
                "title": task["title"].strip(),
                "category": task["category"],
                "priority": task["priority"],
                "due_date": task.get("due_date", ""),
                "completed": False,
            }
            tasks.insert(0, created)
            self._write(tasks)
            return created

    def update(self, task_id, changes):
        with self.lock:
            tasks = self._read()
            for index, task in enumerate(tasks):
                if task["id"] == task_id:
                    updated = {**task, "completed": changes["completed"]}
                    tasks[index] = updated
                    self._write(tasks)
                    return updated
        return None

    def delete(self, task_id):
        with self.lock:
            tasks = self._read()
            remaining = [task for task in tasks if task["id"] != task_id]
            if len(remaining) == len(tasks):
                return False
            self._write(remaining)
            return True


def validate_task(payload):
    if not isinstance(payload, dict):
        raise ValueError("计划信息格式不正确")
    title = payload.get("title")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 120:
        raise ValueError("计划内容需要为 1 到 120 个字符")
    category = payload.get("category")
    if category not in VALID_CATEGORIES:
        raise ValueError("请选择有效的计划类型")
    priority = payload.get("priority")
    if priority not in VALID_PRIORITIES:
        raise ValueError("请选择有效的优先级")
    due_date = payload.get("due_date", "")
    if not isinstance(due_date, str) or due_date:
        try:
            date.fromisoformat(due_date)
        except (TypeError, ValueError):
            raise ValueError("日期格式无效") from None
    return {"title": title, "category": category, "priority": priority, "due_date": due_date}


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "OrbitDashboard/1.0"

    def log_message(self, _format, *args):
        return

    def _send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("请求内容无效") from None
        if size <= 0 or size > MAX_BODY_SIZE:
            raise ValueError("请求内容无效或过大")
        try:
            return json.loads(self.rfile.read(size))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("请求内容不是有效的 JSON") from None

    def _origin_is_allowed(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        parsed_origin = urlsplit(origin)
        return (
            parsed_origin.scheme == "http"
            and parsed_origin.netloc == self.headers.get("Host")
            and not parsed_origin.path
            and not parsed_origin.query
            and not parsed_origin.fragment
        )

    def _require_json(self):
        if not self._origin_is_allowed():
            self._send_json(403, {"error": "不允许跨域修改计划"})
            return False
        if self.headers.get_content_type() != "application/json":
            self._send_json(415, {"error": "请求必须使用 JSON 格式"})
            return False
        return True

    def _task_id(self):
        path = urlsplit(self.path).path
        prefix = "/api/tasks/"
        if path.startswith(prefix) and "/" not in path[len(prefix):]:
            return unquote(path[len(prefix):])
        return None

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/tasks":
            try:
                self._send_json(200, self.server.store.list())
            except (OSError, ValueError, json.JSONDecodeError):
                self._send_json(500, {"error": "无法读取计划数据"})
            return
        asset = {
            "/": "index.html",
            "/index.html": "index.html",
            "/styles.css": "styles.css",
            "/app.js": "app.js",
            "/favicon.svg": "favicon.svg",
        }.get(path)
        if asset is None:
            self._send_json(404, {"error": "未找到页面"})
            return
        file_path = ROOT / asset
        content_type = {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".svg": "image/svg+xml",
        }[file_path.suffix]
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/tasks":
            self._send_json(404, {"error": "未找到接口"})
            return
        if not self._require_json():
            return
        try:
            task = validate_task(self._read_json())
            created = self.server.store.create(task)
            self._send_json(201, created)
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except OSError:
            self._send_json(500, {"error": "无法保存计划"})

    def do_PATCH(self):
        task_id = self._task_id()
        if not task_id:
            self._send_json(404, {"error": "未找到接口"})
            return
        if not self._require_json():
            return
        try:
            payload = self._read_json()
            if not isinstance(payload, dict) or set(payload) != {"completed"} or not isinstance(payload["completed"], bool):
                raise ValueError("更新内容无效")
            updated = self.server.store.update(task_id, payload)
            if updated is None:
                self._send_json(404, {"error": "找不到这个计划"})
            else:
                self._send_json(200, updated)
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
        except OSError:
            self._send_json(500, {"error": "无法保存计划"})

    def do_DELETE(self):
        task_id = self._task_id()
        if not task_id:
            self._send_json(404, {"error": "未找到接口"})
            return
        if not self._origin_is_allowed():
            self._send_json(403, {"error": "不允许跨域修改计划"})
            return
        try:
            if not self.server.store.delete(task_id):
                self._send_json(404, {"error": "找不到这个计划"})
            else:
                self._send_json(200, {"ok": True})
        except OSError:
            self._send_json(500, {"error": "无法删除计划"})


class DashboardServer(ThreadingHTTPServer):
    def __init__(self, address, store):
        super().__init__(address, DashboardHandler)
        self.store = store


def main():
    host = "127.0.0.1"
    port = 8000
    server = DashboardServer((host, port), TaskStore(DATA_FILE))
    print(f"Orbit is ready at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Orbit…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
