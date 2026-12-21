from fastapi.testclient import TestClient
from app import main

def test_profile_and_demo_chat(tmp_path, monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR', str(tmp_path/'empty-index'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    monkeypatch.setattr(main, 'DB', tmp_path / 'travel_dna.db')
    with TestClient(main.app) as client:
        def account(email):
            r = client.post('/api/auth/register', json={
                'email': email, 'password': 'test-password-123', 'display_name':'Test Traveller'
            })
            assert r.status_code==200
            return {'Authorization':'Bearer '+r.json()['token']}
        first=account('one@example.com')
        second=account('two@example.com')
        assert client.get('/api/travel-dna', headers=first).json()['profile'] is None
        profile={'companions':'solo','interests':['nature','adventure'],'pace':'relaxed',
                 'budget_style':'comfort','transport':'train','stay':'boutique'}
        assert client.put('/api/travel-dna', headers=first, json=profile).status_code==200
        assert client.get('/api/travel-dna', headers=first).json()['profile']==profile
        assert client.get('/api/travel-dna', headers=second).json()['profile'] is None
        assert client.get('/api/travel-dna').status_code==401
        assert client.put('/api/travel-dna',headers=first,json={**profile,'interests':[]}).status_code==422
        chat=client.post('/api/chat',headers=first,json={'messages':[{'role':'user','content':'Suggest a destination'}]})
        assert chat.status_code==200
        assert chat.json()['destination_id'] in {'manali','rishikesh','leh','munnar'}
        assert chat.json()['mode']=='catalogue_demo'
        followup=client.post('/api/chat',headers=first,json={'messages':[
            {'role':'user','content':'Plan Goa'}, {'role':'assistant','content':'Goa'},
            {'role':'user','content':'What does it cost?'}
        ]})
        assert followup.json()['destination_id']=='goa'
        assert client.post('/api/chat',json={'messages':[{'role':'user','content':'Plan Jaipur'}]}).status_code==200
        assert client.post('/api/chat',json={'messages':[]}).status_code==422
