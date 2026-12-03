import asyncio
import json
import logging
import uuid
import os
import base64
import binascii
import secrets
import hashlib
import re
from http.cookies import SimpleCookie, CookieError
from typing import Literal
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from .config import ROOT, Settings
from .errors import ConversionError
from .jobs import Jobs, write_json
from .validation import validate


def public_access():
    return os.getenv('OCR_PUBLIC_ACCESS', '').lower() in ('1', 'true')


@asynccontextmanager
async def lifespan(app):
    if not public_access() and os.getenv('OCR_REQUIRE_AUTH', '').lower() in ('1', 'true') and not os.getenv('OCR_HTTP_PASSWORD'):
        raise RuntimeError('Set OCR_HTTP_PASSWORD before starting the hosted service')
    manager = Jobs()
    app.state.jobs = manager
    async def clean():
        while True:
            await asyncio.sleep(60)
            await run_in_threadpool(manager.cleanup)
    task = asyncio.create_task(clean())
    yield
    task.cancel()
    await run_in_threadpool(manager.close)


app = FastAPI(title="OCR · Chuyển đổi tài liệu", lifespan=lifespan)


@app.exception_handler(ConversionError)
async def error_handler(request, error):
    return JSONResponse({"code": error.code, "message": error.message}, status_code=404 if error.code == "NOT_FOUND" else 400)


class BodyTooLarge(Exception):
    pass


class LocalLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        origin = headers.get(b"origin", b"").decode()
        host = urlparse('http://' + headers.get(b'host', b'').decode()).hostname
        allowed_hosts = {'127.0.0.1', 'localhost', 'testserver'}
        allowed_hosts.update(h.strip().lower() for h in os.getenv('OCR_ALLOWED_HOSTS', '').split(',') if h.strip())
        allowed_hosts.update(filter(None, [os.getenv('RENDER_EXTERNAL_HOSTNAME'), os.getenv('RAILWAY_PUBLIC_DOMAIN')]))
        if host not in allowed_hosts or (origin and urlparse(origin).netloc != headers.get(b"host", b"").decode()):
            return await JSONResponse({"message": "Chỉ cho phép truy cập ứng dụng cục bộ cùng nguồn."}, 403)(scope, receive, send)
        password = os.getenv('OCR_HTTP_PASSWORD')
        if password and not public_access() and not (scope['path'] == '/health' and scope['method'] == 'GET'):
            authorized = False
            try:
                scheme, token = headers.get(b'authorization', b'').split(b' ', 1)
                supplied_user, supplied_password = base64.b64decode(token, validate=True).split(b':', 1)
                authorized = (scheme.lower() == b'basic'
                              and secrets.compare_digest(supplied_user, os.getenv('OCR_HTTP_USER', 'admin').encode())
                              and secrets.compare_digest(supplied_password, password.encode()))
            except (ValueError, binascii.Error):
                pass
            if not authorized:
                return await JSONResponse({'message': 'Đăng nhập để sử dụng ứng dụng.'}, 401,
                    headers={'WWW-Authenticate': 'Basic realm="OCR", charset="UTF-8"'})(scope, receive, send)
        session_cookie = None
        session_scoped = public_access() and (scope['path'] == '/' or scope['path'].startswith('/api/'))
        if session_scoped:
            cookies = SimpleCookie()
            try:
                cookies.load(headers.get(b'cookie', b'').decode('latin-1'))
                token = cookies['ocr_visitor'].value if 'ocr_visitor' in cookies else ''
            except CookieError:
                token = ''
            if not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
                token = secrets.token_urlsafe(32)
                session_cookie = f'ocr_visitor={token}; Path=/; Max-Age=86400; HttpOnly; SameSite=Lax'
                if scope.get('scheme') == 'https' or os.getenv('RENDER_EXTERNAL_HOSTNAME'):
                    session_cookie += '; Secure'
            scope.setdefault('state', {})['visitor_id'] = hashlib.sha256(token.encode()).hexdigest()
        async def session_send(message):
            if message['type'] == 'http.response.start' and session_scoped:
                response_headers = [(k,v) for k,v in message.get('headers', []) if k.lower() != b'cache-control']
                response_headers.append((b'cache-control', b'private, no-store'))
                if session_cookie:
                    response_headers.append((b'set-cookie', session_cookie.encode()))
                message = {**message, 'headers': response_headers}
            await send(message)
        limit = Settings.load().max_bytes + 1024 * 1024
        count = 0
        async def bounded_receive():
            nonlocal count
            message = await receive()
            count += len(message.get("body", b""))
            if count > limit:
                raise BodyTooLarge()
            return message
        try:
            length = int(headers.get(b"content-length", b"0"))
            if length > limit:
                raise BodyTooLarge()
            await self.app(scope, bounded_receive, session_send)
        except BodyTooLarge:
            await JSONResponse({"code": "LIMIT", "message": "File vượt giới hạn dung lượng."}, 413)(scope, receive, session_send)


app.add_middleware(LocalLimits)


@app.get('/health', include_in_schema=False)
def health():
    return {'status': 'ok'}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str
    layout: Literal['preserve', 'flow'] = 'preserve'
    language: str = "vie+eng"
    psm: int = 3
    sheet: str | None = None
    range: str | None = None
    orientation_paper: str = "landscape"
    paper: str = "A4"
    recalculate: bool = False
    orientation: bool = True
    deskew: bool = False
    perspective: bool = False
    clahe: bool = False
    denoise: bool = False
    binarize: bool = False


@app.get("/api/config")
def configuration(request: Request):
    settings = request.app.state.jobs.settings
    from dataclasses import asdict
    return {**asdict(settings), 'hosted': bool(public_access() or os.getenv('OCR_HTTP_PASSWORD') or os.getenv('RENDER_EXTERNAL_HOSTNAME')), 'publicAccess': public_access()}


def owns_job(directory, request):
    if not public_access():
        return True
    visitor = getattr(request.state, 'visitor_id', '')
    owner = json.loads((directory / 'job.json').read_text(encoding='utf-8')).get('owner', '')
    return bool(visitor and owner and secrets.compare_digest(visitor, owner))


def check_owner(task_id, request):
    directory = request.app.state.jobs.directory(task_id)
    if not owns_job(directory, request):
        raise ConversionError('NOT_FOUND', 'Không tìm thấy tác vụ.')
    return directory


@app.post("/api/jobs")
async def upload(request: Request, file: UploadFile = File(...)):
    manager = request.app.state.jobs
    directory, job = manager.create(file.filename or "")
    if public_access():
        job['owner'] = request.state.visitor_id
    try:
        source = directory / job["source"]
        size = 0
        with source.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > manager.settings.max_bytes:
                    raise ConversionError("LIMIT", "File vượt giới hạn dung lượng.")
                output.write(chunk)
        # Inspect in isolated worker as well: untrusted parsers do not run inside API process.
        from .process import run
        import sys
        await run_in_threadpool(run, [sys.executable, "-m", "ocr_app.inspect_file", str(directory)], manager.settings.process_timeout, ROOT)
        result = json.loads((directory / "inspection.json").read_text(encoding="utf-8"))
        if "code" in result:
            raise ConversionError(result["code"], result["message"])
        job["info"] = result
        write_json(directory / "job.json", job)
        return manager.status(directory.name)
    except Exception:
        manager.delete(directory.name)
        raise
    finally:
        await file.close()


@app.post("/api/jobs/{task_id}/start")
def start(task_id: str, options: Options, request: Request):
    check_owner(task_id, request)
    return request.app.state.jobs.start(task_id, options.model_dump())


@app.get("/api/jobs/{task_id}")
def status(task_id: str, request: Request):
    check_owner(task_id, request)
    return request.app.state.jobs.status(task_id)


@app.get("/api/jobs")
def listing(request: Request):
    manager = request.app.state.jobs
    with manager.lock:
        jobs = [manager.status(p.parent.name) for p in manager.base.glob("*/job.json") if owns_job(p.parent, request)]
    return sorted(jobs, key=lambda j: j["created_at"], reverse=True)[:100]


@app.get("/api/jobs/{task_id}/download")
def download(task_id: str, request: Request):
    check_owner(task_id, request)
    manager = request.app.state.jobs
    result = manager.status(task_id)
    if result["status"] not in ("succeeded", "partial"):
        raise ConversionError("STATE", "Chưa có kết quả tải xuống.")
    name = result.get("output", "")
    if name not in ("result.docx", "result.pdf"):
        raise ConversionError("STATE", "Kết quả không hợp lệ.")
    path = manager.directory(task_id) / name
    filename = Path(result["name"]).stem + ("_mot-phan" if result["status"] == "partial" else "_chuyen-doi") + path.suffix
    return FileResponse(path, filename=filename)


@app.delete("/api/jobs/{task_id}")
def delete(task_id: str, request: Request):
    check_owner(task_id, request)
    request.app.state.jobs.delete(task_id)
    return {"deleted": True}


app.mount("/static", StaticFiles(directory=ROOT / "ocr_app/static"), name="static")


@app.get("/")
def home():
    return FileResponse(ROOT / "ocr_app/static/index.html")
