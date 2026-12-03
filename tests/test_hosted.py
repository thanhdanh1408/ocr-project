import pytest
from fastapi.testclient import TestClient
from ocr_app.app import app


def test_hosted_access_is_authenticated_and_same_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_PUBLIC_ACCESS', 'false')
    monkeypatch.setenv('OCR_RUNTIME', str(tmp_path))
    monkeypatch.setenv('OCR_HTTP_PASSWORD', 'test-password-only')
    monkeypatch.setenv('OCR_HTTP_USER', 'admin')
    monkeypatch.setenv('OCR_REQUIRE_AUTH', 'true')
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'ocr-demo.onrender.com')
    with TestClient(app,base_url='https://ocr-demo.onrender.com') as client:
        assert client.get('/health').status_code==200
        assert client.get('/').status_code==401
        assert client.get('/api/jobs').status_code==401
        assert client.get('/api/jobs',auth=('admin','wrong')).status_code==401
        assert client.get('/api/jobs',headers={'Authorization':'Basic broken'}).status_code==401
        assert client.get('/api/jobs',auth=('admin','test-password-only')).json()==[]
        assert client.get('/api/jobs',auth=('admin','test-password-only'),headers={'Origin':'https://attacker.example'}).status_code==403
        assert client.get('/api/jobs',auth=('admin','test-password-only'),headers={'Origin':'https://ocr-demo.onrender.com'}).status_code==200
        assert client.get('/health',headers={'Host':'unknown.example'}).status_code==403


def test_hosted_service_refuses_missing_password(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_PUBLIC_ACCESS', 'false')
    monkeypatch.setenv('OCR_RUNTIME', str(tmp_path))
    monkeypatch.setenv('OCR_REQUIRE_AUTH', 'true')
    monkeypatch.delenv('OCR_HTTP_PASSWORD', raising=False)
    with pytest.raises(RuntimeError,match='OCR_HTTP_PASSWORD'):
        with TestClient(app):
            pass
