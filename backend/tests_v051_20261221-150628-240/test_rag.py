import hashlib
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from app import rag, ai, main
from app.data import KNOWLEDGE, DESTINATIONS
from app.travel_dna import TravelDNA, ChatMessage
from app.planner import Plan, build_plan, distance

def profile(**kw):
    return TravelDNA(**{**dict(companions='solo',interests=['heritage'],pace='packed',budget_style='budget',transport='road',stay='hostel'),**kw})

def test_dataset_and_geographic_budget():
    assert len(KNOWLEDGE)==50 and len({p['id'] for p in KNOWLEDGE})==50
    assert {p['destination_id'] for p in KNOWLEDGE}=={d['id'] for d in DESTINATIONS}
    for p in KNOWLEDGE:
        assert p['source_url'].startswith('https://') and p['source_checked']
        assert 8 <= p['lat'] <= 36 and 68 <= p['lon'] <= 98
        assert p['price_max']>=0 and p['visit_minutes_estimate']>0
        assert p['rating'] is None and p['demo_data'] is False
    for d in DESTINATIONS:
        for budget in (1,10000,100000):
            x=Plan(destination=d['id'],days=7,travellers=2,budget=budget)
            r=build_plan(x,profile())
            s=r['budget_summary']; costs=s['breakdown']
            assert sum(costs.values())==s['estimated_total']
            assert s['remaining']==budget-s['estimated_total']
            assert s['over_budget']==(s['estimated_total']>budget)
            assert costs['Contingency']==round((s['estimated_total']-costs['Contingency'])*.1)
            stops=[p for day in r['itinerary'] for p in day['stops']]
            assert len(stops)==len({p['id'] for p in stops})
            assert costs['Activities']==sum(p['group_estimate'] for p in stops)
            if s['over_budget']: assert not stops
            for day in r['itinerary']:
                assert day['route_km_estimate']<=18.1
                for a,b in zip(day['stops'],day['stops'][1:]): assert distance(a,b)<=12
            if d['id']=='leh': assert not r['itinerary'][0]['stops']

def test_real_chroma_index_and_mock_ollama(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR',str(tmp_path/'vectors'))
    monkeypatch.setenv('TRAVYY_RAG_ENABLED','1')
    monkeypatch.setenv('OLLAMA_EMBED_MODEL','nomic-embed-text')
    monkeypatch.setenv('OLLAMA_BASE_URL','http://127.0.0.1:11434/v1')
    calls=[]
    def fake_post(url,**kwargs):
        calls.append((url,kwargs))
        assert url.endswith('/api/embed')
        assert kwargs['json']['keep_alive'] in (0,'5m')
        assert kwargs['timeout'].read==300
        docs=kwargs['json']['input']
        def vector(s):
            text=s.lower()
            return [1.+text.count('beach'),1.+text.count('heritage'),1.+text.count('mountain'),1.+text.count('museum'),1.+text.count('goa')]
        return httpx.Response(200,request=httpx.Request('POST',url),json={'embeddings':[vector(t) for t in docs]})
    monkeypatch.setattr(rag.httpx,'post',fake_post)
    assert not rag.status()['ready']
    assert rag.build()['ready']
    assert (tmp_path/'vectors'/'chroma.sqlite3').exists()
    # Idempotent upserts and persistent collection, with no default embedding downloads.
    assert rag.build()['records']==50 and rag.ready_collection().count()==50
    rows,mode=rag.retrieve('relax on beaches','goa',profile(interests=['beach']),limit=4)
    assert mode=='vector' and len(rows)==4 and all(p['destination_id']=='goa' for p in rows)
    assert any('beach' in p['tags'] for p in rows)
    assert 'search_query:' in calls[-1][1]['json']['input'][0]
    def fail(*args,**kwargs): raise httpx.ConnectError('offline')
    monkeypatch.setattr(rag.httpx,'post',fail)
    rows,mode=rag.retrieve('heritage forts','jaipur',profile(),limit=3)
    assert mode=='keyword' and len(rows)==3 and all(p['destination_id']=='jaipur' for p in rows)

def test_grounding_and_validated_chat(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR',str(tmp_path/'missing'))
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','ollama')
    monkeypatch.setattr(main,'DB',tmp_path/'account.db')
    requests=[]
    def mock_chat(url,**kwargs):
        requests.append(kwargs)
        return httpx.Response(200,request=httpx.Request('POST',url),json={'choices':[{'message':{'content':'Explore Amber Fort.'}}]})
    monkeypatch.setattr(ai.httpx,'post',mock_chat)
    with TestClient(main.app) as c:
        auth=c.post('/api/auth/register',json={'email':'rag@example.com','password':'testpassword','display_name':'RAG'}).json()
        headers={'Authorization':'Bearer '+auth['token']}
        c.put('/api/travel-dna',headers=headers,json=profile().model_dump())
        def chat(q): return c.post('/api/chat',headers=headers,json={'messages':[{'role':'user','content':q}]}).json()
        res=chat('What heritage attractions are in Jaipur?')
        assert res['mode']=='grounded_recommendations' and res['retrieval_mode']=='keyword' and res['sources']
        assert any(s['name']=='Amber Fort' for s in res['sources'])
        assert 'rag@example.com' not in res['reply']
        result=chat('Plan a 3-day solo trip to Goa under ₹10000')
        assert result['mode']=='validated_plan' and result['draft']['travellers']==1
        assert 'Estimated total:' in result['reply'] and 'budget ₹10,000' in result['reply']
        assert all(s['id'].startswith('goa-') for s in result['sources'])
        assert len(requests)==0 # factual travel answers not delegated to model
        assert c.get('/api/trips',headers=headers).json()==[] # preview does not auto-save
        history=c.get('/api/chat/history',headers=headers).json()['messages']
        assert history[-1]['sources']==result['sources']
        assert c.get('/api/rag/status').json()['records']==50
