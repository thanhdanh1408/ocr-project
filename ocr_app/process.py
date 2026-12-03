import os
import subprocess
import psutil
from .errors import ConversionError


def kill_tree(pid):
    try:
        parent = psutil.Process(pid)
        children = parent.children(recursive=True)
        for child in reversed(children):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        parent.kill()
        psutil.wait_procs(children + [parent], timeout=5)
    except psutil.NoSuchProcess:
        pass


def run(args, timeout=120, cwd=None, env=None):
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    process = subprocess.Popen([str(a) for a in args], cwd=cwd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, creationflags=flags, env=env)
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(process.pid)
        process.communicate()
        raise ConversionError("TIMEOUT", "Quá thời gian xử lý. Hãy thử tài liệu ít trang hơn.")
    if process.returncode:
        raise ConversionError("ENGINE_FAILED", "Công cụ chuyển đổi gặp lỗi. Kiểm tra tài liệu hoặc nhật ký tác vụ.") from RuntimeError(err.decode("utf-8", errors="replace"))
    return out.decode("utf-8", errors="replace"), err.decode("utf-8", errors="replace")
