import json
from datetime import date
import httpx
from fastapi.testclient import TestClient
from app import main, ai, live_data
from app.planner import Plan,build_plan

def account(client,email):
    r=client.post('/api/auth/register',json={'email':email,'password':'test-password-123','display_name':'Test'})
    assert r.status_code==200
    return {'Authorization':'Bearer '+r.json()['token']}

def test_budget_engine_and_memory(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR', str(tmp_path/'empty-index'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    monkeypatch.setattr(main,'DB',tmp_path/'intelligence.db')
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    with TestClient(main.app) as client:
        a=account(client,'test1@example.com'); b=account(client,'test2@example.com')
        dna={'companions':'couple','interests':['beach'],'pace':'relaxed','budget_style':'budget','transport':'train','stay':'hostel'}
        assert client.put('/api/travel-dna',headers=a,json=dna).status_code==200
        req={'destination':'goa','days':10,'travellers':2,'budget':20000,'start_date':'2027-01-05'}
        plan=client.post('/api/plan',headers=a,json=req)
        assert plan.status_code==200,plan.text
        p=plan.json()
        assert p['pace']=='relaxed' and p['transport']=='train' and p['stay']=='hostel'
        assert p['budget_summary']['estimated_total']==sum(p['budget_summary']['breakdown'].values())
        assert p['budget_summary']['remaining']==req['budget']-p['budget_summary']['estimated_total']
        assert p['itinerary'][0]['date']=='2027-01-05'
        ids=[stop['id'] for day in p['itinerary'] for stop in day['stops']]
        assert len(ids)==len(set(ids)) and len(p['itinerary'])==10
        saved=client.get('/api/trips',headers=a).json()[0]
        assert saved['budget_summary']==p['budget_summary'] and saved['start_date']==p['start_date']
        assert client.get(f"/api/trips/{p['trip_id']}",headers=b).status_code==404
        over=build_plan(Plan(destination='goa',days=3,travellers=4,budget=100,stay='resort'))
        assert over['budget_summary']['over_budget']
        one=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'Plan Goa for 3 days, budget ₹15000 for 2 people'}]}).json()
        assert one['draft']=={'destination_id':'goa','days':3,'travellers':2,'budget':15000}
        two=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'What does it cost?'}]}).json()
        assert two['destination_id']=='goa'
        assert len(client.get('/api/chat/history',headers=a).json()['messages'])==4
        assert client.get('/api/chat/history',headers=b).json()['messages']==[]
        previous=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'What are my saved trips?'}]}).json()
        assert 'Goa' in previous['reply']
        assert client.delete('/api/chat/history',headers=a).status_code==200
        assert client.get('/api/chat/history',headers=a).json()['messages']==[]
        assert client.get('/api/chat/history').status_code==401

def test_configured_ai_and_fallback(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR', str(tmp_path/'empty-index'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    monkeypatch.setattr(main,'DB',tmp_path/'ai.db')
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','ollama'); monkeypatch.setenv('OLLAMA_MODEL','mock-model')
    calls=[]
    def fake_post(url,**kwargs):
        calls.append((url,kwargs))
        return httpx.Response(200,json={'choices':[{'message':{'content':'Tailored response'}}]},request=httpx.Request('POST',url))
    monkeypatch.setattr(ai.httpx,'post',fake_post)
    with TestClient(main.app) as client:
        a=account(client,'ai@example.com')
        profile={'companions':'solo','interests':['nature'],'pace':'relaxed','budget_style':'comfort','transport':'road','stay':'boutique'}
        client.put('/api/travel-dna',headers=a,json=profile)
        client.post('/api/plan',headers=a,json={'destination':'manali'})
        result=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'Hello'}]}).json()
        assert result['mode']=='ollama' and result['reply']=='Tailored response'
        url,kwargs=calls[0]
        assert url.endswith('/v1/chat/completions') and kwargs['json']['model']=='mock-model'
        prompt=kwargs['json']['messages'][0]['content']
        assert 'solo' in prompt and 'Manali' in prompt and 'ai@example.com' not in prompt
        monkeypatch.setenv('TRAVYY_AI_PROVIDER','openai');monkeypatch.setenv('LLM_API_KEY','mock-key')
        res=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'Hello'}]}).json()
        assert res['mode']=='openai' and calls[-1][1]['headers']['Authorization']=='Bearer mock-key'
        def fail(*args,**kwargs): raise httpx.ConnectError('simulated outage')
        monkeypatch.setattr(ai.httpx,'post',fail)
        res=client.post('/api/chat',headers=a,json={'messages':[{'role':'user','content':'Hello'}]}).json()
        assert res['mode']=='catalogue_demo' and 'provider_warning' in res
        guest=client.post('/api/chat',json={'messages':[{'role':'user','content':'Hello'}]}).json()
        assert guest['mode']=='catalogue_demo'

def test_live_data(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR', str(tmp_path/'empty-index'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    monkeypatch.setattr(main,'DB',tmp_path/'live.db');live_data._cache.clear()
    def forecast(url,**kwargs):
        assert kwargs['params']['timezone']=='Asia/Kolkata'
        return httpx.Response(200,json={'daily':{'time':['2027-01-05'],'weather_code':[0],'temperature_2m_max':[30],'temperature_2m_min':[22],'precipitation_probability_max':[10]}},request=httpx.Request('GET',url))
    def nearby(url,**kwargs):
        assert 'around:' in kwargs['data']['data']
        return httpx.Response(200,json={'elements':[{'type':'node','id':1,'lat':15.50,'lon':73.83,'tags':{'name':'Mapped place','tourism':'hotel'}}]},request=httpx.Request('POST',url))
    monkeypatch.setattr(live_data.httpx,'get',forecast);monkeypatch.setattr(live_data.httpx,'post',nearby)
    with TestClient(main.app) as client:
        assert client.get('/api/live/goa/weather').json()['days'][0]['high']==30
        assert client.get('/api/live/goa/map').json()['embed_url'].startswith('https://www.openstreetmap.org/')
        assert client.get('/api/live/goa/nearby?category=hotels').json()['items'][0]['name']=='Mapped place'
        assert client.get('/api/live/goa/nearby?category=transport').status_code==200
        assert client.get('/api/live/invalid/weather').status_code==404
        live_data._cache.clear()
        def fail(*args,**kwargs): raise httpx.ConnectError('simulated outage')
        monkeypatch.setattr(live_data.httpx,'get',fail);monkeypatch.setattr(live_data.httpx,'post',fail)
        assert client.get('/api/live/goa/weather').json()['status']=='unavailable'
        assert client.get('/api/live/goa/nearby?category=hotels').json()['items']==[]
    live_data._cache.clear()
