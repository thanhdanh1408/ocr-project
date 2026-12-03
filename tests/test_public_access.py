from io import BytesIO
import json
from docx import Document
from fastapi.testclient import TestClient
from ocr_app.app import app
from ocr_app.jobs import write_json


def test_public_access_without_login_keeps_jobs_private(tmp_path, monkeypatch):
    monkeypatch.setenv('OCR_RUNTIME', str(tmp_path))
    monkeypatch.setenv('OCR_PUBLIC_ACCESS', 'true')
    # Existing private-deploy environment values must not cause a login dialog.
    monkeypatch.setenv('OCR_REQUIRE_AUTH', 'true')
    monkeypatch.setenv('OCR_HTTP_PASSWORD', 'old-private-password')
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'ocr-demo.onrender.com')
    source=BytesIO();doc=Document();doc.add_paragraph('Only this browser');doc.save(source)
    with TestClient(app,base_url='https://ocr-demo.onrender.com') as first:
        second=TestClient(app,base_url='https://ocr-demo.onrender.com')
        try:
            home=first.get('/')
            assert home.status_code==200 and 'www-authenticate' not in home.headers
            assert 'HttpOnly' in home.headers['set-cookie'] and 'Secure' in home.headers['set-cookie']
            assert 'SameSite=Lax' in home.headers['set-cookie']
            assert first.get('/api/config').json()['publicAccess'] is True
            assert first.get('/api/jobs').json()==[]
            response=first.post('/api/jobs',files={'file':('private.docx',source.getvalue())})
            assert response.status_code==200,response.text
            task=response.json()['task_id']
            assert 'owner' not in response.json()
            assert first.get(f'/api/jobs/{task}').status_code==200
            assert len(first.get('/api/jobs').json())==1
            assert second.get('/api/jobs').json()==[]
            assert first.cookies.get('ocr_visitor')!=second.cookies.get('ocr_visitor')
            for method,path,kwargs in [
                ('get',f'/api/jobs/{task}',{}),
                ('get',f'/api/jobs/{task}/download',{}),
                ('post',f'/api/jobs/{task}/start',{'json':{'mode':'docx_pdf'}}),
                ('delete',f'/api/jobs/{task}',{}),
            ]:
                assert getattr(second,method)(path,**kwargs).status_code==404
            # Complete a synthetic task to verify the actual download endpoint.
            directory=tmp_path/task
            metadata=json.loads((directory/'job.json').read_text(encoding='utf-8'))
            assert metadata['owner']!=first.cookies.get('ocr_visitor')
            metadata.update(status='succeeded',output='result.docx')
            write_json(directory/'job.json',metadata)
            (directory/'result.docx').write_bytes(source.getvalue())
            assert first.get(f'/api/jobs/{task}/download').status_code==200
            assert second.get(f'/api/jobs/{task}/download').status_code==404
            # Jobs created before anonymous ownership existed stay private.
            legacy,_=app.state.jobs.create('legacy.docx')
            assert first.get(f'/api/jobs/{legacy.name}').status_code==404
            assert len(first.get('/api/jobs').json())==1
            assert second.get('/api/jobs').json()==[]
            assert first.delete(f'/api/jobs/{task}').status_code==200
            assert first.get('/api/jobs').json()==[]
        finally:
            second.close()


def test_public_access_rejects_cross_origin_and_rotates_bad_cookie(tmp_path,monkeypatch):
    monkeypatch.setenv('OCR_RUNTIME',str(tmp_path))
    monkeypatch.setenv('OCR_PUBLIC_ACCESS','true')
    monkeypatch.delenv('OCR_HTTP_PASSWORD',raising=False)
    with TestClient(app) as client:
        response=client.get('/api/jobs',headers={'Cookie':'ocr_visitor=invalid'})
        assert response.status_code==200 and len(client.cookies.get('ocr_visitor'))==43
        assert response.headers['cache-control']=='private, no-store'
        token=client.cookies.get('ocr_visitor')
        client.get('/api/jobs')
        assert client.cookies.get('ocr_visitor')==token
        assert client.post('/api/jobs',headers={'Origin':'https://attacker.example'}).status_code==403
        assert client.get('/health').status_code==200


def test_public_mode_starts_without_password(tmp_path,monkeypatch):
    monkeypatch.setenv('OCR_RUNTIME',str(tmp_path))
    monkeypatch.setenv('OCR_PUBLIC_ACCESS','true')
    monkeypatch.setenv('OCR_REQUIRE_AUTH','true')
    monkeypatch.delenv('OCR_HTTP_PASSWORD',raising=False)
    with TestClient(app) as client:
        assert client.get('/').status_code==200
