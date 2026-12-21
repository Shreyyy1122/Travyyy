from fastapi.testclient import TestClient
import uuid
from app.main import app
from app import main

def test_demo_api_flow(tmp_path, monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR', str(tmp_path/'empty-index'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    monkeypatch.setattr(main, "DB", tmp_path / "existing_flow.db")
    with TestClient(app) as client:
        assert client.get('/api/health').status_code == 200
        response = client.post('/api/auth/register', json={
            'email':f'pytest-{uuid.uuid4().hex}@example.com','password':'strong-test-pass','display_name':'Test Traveller'
        })
        assert response.status_code == 200
        headers = {'Authorization': 'Bearer ' + response.json()['token']}
        assert client.get('/api/auth/me', headers=headers).status_code == 200
        plan = client.post('/api/plan', headers=headers, json={
            'destination':'goa','days':2,'budget':10000,'travellers':2,'pace':'relaxed','interests':['beach']
        })
        assert plan.status_code == 200
        assert len(plan.json()['itinerary']) == 2
        saved = client.get('/api/trips', headers=headers)
        assert saved.status_code == 200
        assert len(saved.json()) >= 1
        latest = saved.json()[0]
        assert len(latest['itinerary']) == 2
        reopened = client.get(f"/api/trips/{latest['id']}", headers=headers)
        assert reopened.status_code == 200
        assert reopened.json()['itinerary'] == plan.json()['itinerary']
