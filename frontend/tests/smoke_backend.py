"""Optional API contract smoke test. Uses a disposable SQLite DB; no live Ollama or Chroma."""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

frontend = Path(__file__).resolve().parents[1]
backend = frontend.parent / 'backend'
if not (backend / 'app' / 'main.py').exists():
    raise SystemExit('Run this after installation in the existing Travyy project.')
sys.path.insert(0, str(backend))

with TemporaryDirectory(prefix='travyy-ui-smoke-') as tmp:
    os.environ.update(TRAVYY_DB=str(Path(tmp) / 'test.db'), TRAVYY_AI_PROVIDER='catalogue',
                      TRAVYY_RAG_ENABLED='0', TRAVYY_CHROMA_DIR=str(Path(tmp) / 'chroma'),
                      JWT_SECRET='ui-smoke-only-not-for-production')
    from fastapi.testclient import TestClient
    from app.main import app
    from app.data import KNOWLEDGE
    journal = json.loads((frontend / 'src' / 'journal-data.json').read_text(encoding='utf-8'))
    hampi = {p['name']: p for p in KNOWLEDGE if p['destination_id'] == 'hampi'}
    for day in journal['hampiDays']:
        for stop in day['stops']:
            assert stop['name'] in hampi and stop['source'] == hampi[stop['name']]['source_url'], stop
    print('PASS: Hampi sample data and source URLs')
    with TestClient(app) as c:
        def ok(r):
            assert r.status_code in (200, 201), r.text
            return r.json()
        destinations = ok(c.get('/api/destinations'))
        assert set(journal['lengths']) == {d['id'] for d in destinations}
        assert ok(c.get('/api/ai/status'))['provider'] == 'catalogue'
        print('PASS: eight destinations and AI status')
        account = ok(c.post('/api/auth/register', json={'email': 'fieldjournal@example.com',
                     'password': 'test-password-123', 'display_name': 'Traveller'}))
        h = {'Authorization': 'Bearer ' + account['token']}
        assert ok(c.get('/api/auth/me', headers=h))['email'] == 'fieldjournal@example.com'
        dna = {'companions':'solo','interests':['heritage','nature'],'pace':'balanced',
               'budget_style':'budget','transport':'train','stay':'hostel'}
        assert ok(c.put('/api/travel-dna', json=dna, headers=h))['profile'] == dna
        assert ok(c.get('/api/travel-dna', headers=h))['profile'] == dna
        print('PASS: registration and Travel DNA persistence')
        plan = ok(c.post('/api/plan', headers=h, json={'destination':'hampi','days':5,'budget':40000,
                 'travellers':1,'pace':'balanced','interests':dna['interests'],'exclude_restaurants':True,
                 'start_date':None,'origin':'','transport':'train','stay':'hostel','budget_style':'budget'}))
        assert len(plan['itinerary']) == 5 and plan['destination']['id'] == 'hampi'
        assert plan['budget_summary']['estimated_total'] == sum(plan['budget_summary']['breakdown'].values())
        assert len(ok(c.get('/api/trips', headers=h))) == 1
        print('PASS: itinerary planner and saved trips')
        chat = ok(c.post('/api/chat', headers=h, json={'messages':[{'role':'user','content':'Plan a 3-day solo trip to Goa under INR 10000'}]}))
        assert chat['destination_id'] == 'goa' and chat['reply']
        memory = ok(c.get('/api/chat/history', headers=h))['messages']
        assert memory and memory[-1]['role'] == 'assistant'
        assert c.delete('/api/chat/history', headers=h).status_code == 200
        assert ok(c.get('/api/chat/history', headers=h))['messages'] == []
        print('PASS: backend chat, memory and reset')
        assert ok(c.post('/api/auth/login', json={'email':'fieldjournal@example.com','password':'test-password-123'}))['token']
        map_data = ok(c.get('/api/live/hampi/map'))
        assert map_data['source'] == 'OpenStreetMap' and map_data['embed_url'].startswith('https://www.openstreetmap.org/')
        print('PASS: login and map URL')
print('All API contract smoke checks passed using a disposable database.')
