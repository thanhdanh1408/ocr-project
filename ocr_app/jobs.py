import json
import logging
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
import psutil
from .config import ROOT, Settings, runtime
from .errors import ConversionError
from .process import kill_tree

TERMINAL = {"succeeded", "failed", "partial", "uploaded"}


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


class Jobs:
    def __init__(self, base=None, settings=None):
        self.base = (base or runtime()).resolve()
        self.base.mkdir(parents=True, exist_ok=True)
        self.settings = settings or Settings.load()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.lock = threading.RLock()
        self.process = None
        self.stopping = False
        self.recover()
        self.cleanup()

    def directory(self, task_id):
        try:
            if str(uuid.UUID(task_id)) != task_id:
                raise ValueError()
        except ValueError:
            raise ConversionError("NOT_FOUND", "Không tìm thấy tác vụ.")
        path = (self.base / task_id).resolve()
        if not path.is_relative_to(self.base) or not path.is_dir():
            raise ConversionError("NOT_FOUND", "Không tìm thấy tác vụ.")
        return path

    def create(self, name):
        with self.lock:
            active = sum(1 for p in self.base.glob("*/job.json") if json.loads(p.read_text(encoding="utf-8")).get("status") in ("queued", "running"))
            if active >= 20:
                raise ConversionError("QUEUE_FULL", "Hàng đợi đầy; hãy chờ tác vụ trước hoàn tất.")
            directory = self.base / str(uuid.uuid4())
            directory.mkdir()
            extension = Path(name.replace("\\", "/")).suffix.lower()
            if extension not in (".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx"):
                directory.rmdir()
                raise ConversionError("INVALID_FILE", "Định dạng chưa hỗ trợ; chỉ nhận PNG, JPEG, PDF, DOCX, XLSX.")
            metadata = {"task_id": directory.name, "name": name.replace("\\", "/").split("/")[-1][:180], "source": "source" + extension, "status": "uploaded", "created_at": time.time(), "settings": asdict(self.settings)}
            write_json(directory / "job.json", metadata)
            return directory, metadata

    def status(self, task_id):
        directory = self.directory(task_id)
        data = json.loads((directory / "job.json").read_text(encoding="utf-8"))
        # Result is published by child before it releases log/Office handles. Parent
        # publishes terminal status only AFTER the process exits and logs are closed.
        if data["status"] not in ("queued", "running") and (directory / "result.json").is_file():
            data.update(json.loads((directory / "result.json").read_text(encoding="utf-8")))
        return {k: v for k, v in data.items() if k not in ("source", "settings", "options", "versions", "source_sha256", "owner")}

    def start(self, task_id, options):
        with self.lock:
            directory = self.directory(task_id)
            data = json.loads((directory / "job.json").read_text(encoding="utf-8"))
            if data["status"] != "uploaded":
                raise ConversionError("STATE", "Tác vụ đã được gửi xử lý.")
            if "info" not in data:
                raise ConversionError("STATE", "File chưa kiểm tra xong.")
            data.update(status="queued", options=options)
            write_json(directory / "job.json", data)
            self.pool.submit(self.execute, directory)
        return self.status(task_id)

    def execute(self, directory):
        if self.stopping:
            return
        try:
            with self.lock:
                data = json.loads((directory / "job.json").read_text(encoding="utf-8"))
                data["status"] = "running"
                write_json(directory / "job.json", data)
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            peak = 0
            with (directory / "worker.log").open("wb") as log:
                process = subprocess.Popen([sys.executable, "-m", "ocr_app.worker", str(directory)], cwd=ROOT, stdout=log, stderr=log, creationflags=flags)
                self.process = process
                started = time.monotonic()
                while process.poll() is None:
                    try:
                        root = psutil.Process(process.pid)
                        rss = root.memory_info().rss + sum(c.memory_info().rss for c in root.children(recursive=True) if c.is_running())
                        peak = max(peak, rss)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                    if time.monotonic() - started > self.settings.job_timeout or self.stopping:
                        kill_tree(process.pid)
                        process.wait(timeout=10)
                        write_json(directory / "result.json", {"status": "failed", "code": "TIMEOUT", "message": "Tác vụ hết thời gian hoặc ứng dụng đã dừng.", "finished_at": time.time()})
                        break
                    time.sleep(.2)
                if not (directory / "result.json").is_file():
                    write_json(directory / "result.json", {"status": "failed", "code": "WORKER_EXIT", "message": "Tiến trình xử lý đã dừng bất thường.", "finished_at": time.time()})
            result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
            result["peak_rss_bytes_sampled"] = peak
            result["sampling_interval_seconds"] = .2
            write_json(directory / "result.json", result)
            data["status"] = result["status"]
            write_json(directory / "job.json", data)
        except Exception:
            logging.exception("Job orchestration failed: %s", directory.name)
        finally:
            self.process = None

    def recover(self):
        for path in self.base.glob("*/job.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["status"] in ("running", "queued"):
                if not (path.parent / "result.json").is_file():
                    write_json(path.parent / "result.json", {"status": "failed", "code": "INTERRUPTED", "message": "Ứng dụng đã dừng trước khi tác vụ hoàn tất.", "finished_at": time.time()})
                data["status"] = "failed"
                write_json(path, data)

    def delete(self, task_id):
        with self.lock:
            directory = self.directory(task_id)
            data = self.status(task_id)
            if data["status"] in ("queued", "running"):
                raise ConversionError("STATE", "Hãy chờ xử lý xong trước khi xóa.")
            shutil.rmtree(directory)

    def cleanup(self):
        with self.lock:
            for path in self.base.glob("*/job.json"):
                try:
                    data = self.status(path.parent.name)
                    age = time.time() - data.get("finished_at", data["created_at"])
                    if data["status"] in TERMINAL and age >= self.settings.retention_hours * 3600:
                        self.delete(path.parent.name)
                except (OSError, ValueError, ConversionError):
                    logging.exception("Cleanup failed")

    def close(self):
        self.stopping = True
        if self.process and self.process.poll() is None:
            kill_tree(self.process.pid)
        self.pool.shutdown(wait=True, cancel_futures=True)
