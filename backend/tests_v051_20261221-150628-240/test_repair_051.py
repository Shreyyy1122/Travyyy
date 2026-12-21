"""Regression checks for the exact two prompts that failed on the user's machine."""
import re
import httpx
from fastapi.testclient import TestClient
from app import ai, main, rag
from app.planner import distance
from app.data import KNOWLEDGE
JAIPUR='Recommend five authentic heritage attractions in Jaipur. Group nearby attractions together and provide tourism source references.'
GOA='Plan a 3-day solo Goa trip under ₹10,000, including accommodation, food, local transportation and sightseeing. Provide a detailed budget breakdown and source references.'
BY_ID={p['id']:p for p in KNOWLEDGE}
def test_exact_prompts_real_chroma(tmp_path,monkeypatch):
    monkeypatch.setenv('TRAVYY_CHROMA_DIR',str(tmp_path/'chroma'))
    monkeypatch.setenv('TRAVYY_RAG_ENABLED','1')
    monkeypatch.setenv('OLLAMA_EMBED_MODEL','nomic-embed-text')
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','ollama')
    monkeypatch.setattr(main,'DB',tmp_path/'existing.db')
    calls=[]
    def fake_post(url,**kwargs):
        calls.append(url)
        assert url.endswith('/api/embed'), 'No free-form model output on sourced requests'
        assert kwargs['timeout'].read==300
        def vec(text):
            s=text.lower()
            return [1+s.count('heritage'),1+s.count('goa'),1+s.count('jaipur'),1+s.count('beach'),1+s.count('fort')]
        return httpx.Response(200,request=httpx.Request('POST',url),json={'embeddings':[vec(s) for s in kwargs['json']['input']]})
    monkeypatch.setattr(rag.httpx,'post',fake_post)
    assert rag.build()['ready']
    collection_name=rag.settings()[3]
    with TestClient(main.app) as c:
        reg=c.post('/api/auth/register',json={'email':'repair@example.com','password':'sample-password','display_name':'Repair'}).json()
        auth={'Authorization':'Bearer '+reg['token']}
        dna={'companions':'solo','interests':['heritage'],'pace':'balanced','budget_style':'budget','transport':'road','stay':'hostel'}
        assert c.put('/api/travel-dna',headers=auth,json=dna).status_code==200
        assert c.get('/api/rag/status').json()['ready']
        assert c.get('/api/ai/status').json()['backend_version']=='0.5.1'
        def ask(text):
            r=c.post('/api/chat',headers=auth,json={'messages':[{'role':'user','content':text}]})
            assert r.status_code==200,r.text
            return r.json()
        a=ask(JAIPUR)
        assert a['mode']=='grounded_recommendations' and a['retrieval_mode']=='vector'
        assert a['rag_diagnostics']['destination_filter']=='jaipur'
        ids=[x['id'] for x in a['sources']]
        assert len(ids)==len(set(ids))==5
        assert all(BY_ID[i]['destination_id']=='jaipur' for i in ids)
        assert set(re.findall(r'https://\S+',a['reply']))=={BY_ID[i]['source_url'] for i in ids}
        assert [i for g in a['groups'] for i in g['place_ids']] and set(i for g in a['groups'] for i in g['place_ids'])==set(ids)
        for g in a['groups']:
            assert all(distance(BY_ID[i],BY_ID[j])<=5 for i in g['place_ids'] for j in g['place_ids'])
        b=ask(GOA)
        assert b['mode']=='validated_plan' and b['retrieval_mode']=='vector'
        assert b['draft']=={'destination_id':'goa','days':3,'budget':10000,'travellers':1}
        stops=[s for day in b['itinerary'] for s in day['stops']]
        assert len(b['itinerary'])==3
        assert len(stops)==len({s['id'] for s in stops})
        assert all(s['destination_id']=='goa' for s in stops)
        assert all(day['route_km_estimate']<=18 for day in b['itinerary'])
        costs=b['budget_summary']
        assert costs['estimated_total']==sum(costs['breakdown'].values())<=10000
        assert costs['remaining']==10000-costs['estimated_total']
        assert costs['breakdown']['Food']>0
        assert set(re.findall(r'https://\S+',b['reply']))=={s['source_url'] for s in stops}
        assert not any(name in b['reply'] for name in ['Manali','Munnar','GoaHostels.com','GoaLocalFood.com'])
        # Persistent source records and no implicit itinerary writes.
        history=c.get('/api/chat/history',headers=auth).json()['messages']
        assert history[-3]['sources']==a['sources'] and history[-1]['sources']==b['sources']
        assert history[-1]['budget_summary']==costs
        assert c.get('/api/trips',headers=auth).json()==[]
        saved=c.post('/api/plan',headers=auth,json={'destination':'goa','days':3,'budget':10000,'travellers':1}).json()
        assert saved['sources'] and saved['rag_diagnostics']['destination_filter']=='goa'
        assert c.get('/api/trips',headers=auth).json()[0]['sources']==saved['sources']
        assert c.get('/api/travel-dna',headers=auth).json()['profile']==dna
        assert c.get('/api/auth/me',headers=auth).json()['email']=='repair@example.com'
    assert rag.settings()[3]==collection_name and rag.ready_collection().count()==50

def test_contaminated_retriever_cannot_inject_sources(monkeypatch):
    from app.travel_dna import ChatMessage
    good=next(p for p in KNOWLEDGE if p['destination_id']=='jaipur')
    bad=next(p for p in KNOWLEDGE if p['destination_id']=='goa')
    def broken(*a,**kw):
        return [bad,dict(good,source_url='https://fake.example'),good,{'id':'made-up'}],'vector'
    monkeypatch.setattr(rag,'retrieve',broken)
    r=ai.reply([ChatMessage(role='user',content=JAIPUR)],None,[])
    assert r['sources']==rag.sources([good])
    assert 'https://fake.example' not in r['reply'] and bad['name'] not in r['reply']
    assert 'Only 1 matching' in r['reply']

def test_legacy_sqlite_records_survive_restart(tmp_path,monkeypatch):
    import sqlite3, json, hashlib
    db=tmp_path/'legacy.db'
    monkeypatch.setattr(main,'DB',db)
    monkeypatch.setenv('TRAVYY_AI_PROVIDER','catalogue')
    with sqlite3.connect(db) as c:
        c.executescript('''
        CREATE TABLE users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,password_hash TEXT,display_name TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE trips(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,destination TEXT,days INTEGER,budget INTEGER,travellers INTEGER,pace TEXT,itinerary_json TEXT);
        CREATE TABLE travel_dna(user_id INTEGER PRIMARY KEY,profile_json TEXT NOT NULL,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE chat_memory(user_id INTEGER PRIMARY KEY,messages_json TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0);
        ''')
        salt=b'0123456789abcdef'
        digest=hashlib.scrypt(b'old-password',salt=salt,n=2**14,r=8,p=1).hex()
        c.execute('INSERT INTO users(id,email,password_hash,display_name) VALUES(1,?,?,?)',('old@example.com',salt.hex()+':'+digest,'Old'))
        c.execute("INSERT INTO trips(id,user_id,title,destination,days,budget,travellers,pace,itinerary_json) VALUES(1,1,'Old trip','Goa',2,10000,1,'balanced','[]')")
        dna={'companions':'solo','interests':['heritage'],'pace':'balanced','budget_style':'budget','transport':'road','stay':'hostel'}
        c.execute('INSERT INTO travel_dna(user_id,profile_json) VALUES(1,?)',(json.dumps(dna),))
        c.execute('INSERT INTO chat_memory VALUES(1,?,7)',(json.dumps([{'role':'assistant','content':'Old conversation'}]),))
    with TestClient(main.app) as c:
        r=c.post('/api/auth/login',json={'email':'old@example.com','password':'old-password'})
        assert r.status_code==200
        auth={'Authorization':'Bearer '+r.json()['token']}
        assert c.get('/api/trips',headers=auth).json()[0]['title']=='Old trip'
        assert c.get('/api/travel-dna',headers=auth).json()['profile']==dna
        assert c.get('/api/chat/history',headers=auth).json()['messages'][0]['content']=='Old conversation'
        assert c.get('/api/chat/history',headers=auth).json()['revision']==7
