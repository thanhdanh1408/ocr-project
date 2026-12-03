from io import BytesIO
import time
from fastapi.testclient import TestClient
from docx import Document
from ocr_app.app import app


def test_upload_convert_download_delete(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_RUNTIME', str(tmp_path))
    data = BytesIO(); doc = Document(); doc.add_paragraph('Nội dung kiểm thử tiếng Việt'); doc.save(data)
    with TestClient(app) as client:
        assert client.get('/').status_code == 200
        upload = client.post('/api/jobs', files={'file': ('Tên tiếng Việt.docx', data.getvalue())})
        assert upload.status_code == 200, upload.text
        task_id = upload.json()['task_id']
        # Deliberately wrong mode must fail as a job, not kill API.
        assert client.post(f'/api/jobs/{task_id}/start', json={'mode':'xlsx_docx'}).status_code == 200
        for _ in range(100):
            status = client.get(f'/api/jobs/{task_id}').json()
            if status['status'] == 'failed': break
            time.sleep(.1)
        assert status['status'] == 'failed' and status['code'] == 'OPTIONS'
        assert client.get(f'/api/jobs/{task_id}/download').status_code == 400
        assert client.delete(f'/api/jobs/{task_id}').status_code == 200
        assert client.get('/api/jobs').json() == []
        assert client.get(f'/api/jobs/{task_id}').status_code == 404


def test_upload_error_and_cross_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_RUNTIME', str(tmp_path))
    with TestClient(app) as client:
        assert client.post('/api/jobs', files={'file': ('bad.pdf', b'garbage')}).status_code == 400
        assert client.get('/api/jobs').json() == []
        assert client.get('/api/jobs', headers={'Origin':'https://example.com'}).status_code == 403
        assert client.post('/api/jobs', headers={'Content-Length':str(100*1024*1024)}).status_code == 413
