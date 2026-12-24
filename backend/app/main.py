import os, sqlite3, hashlib, secrets, hmac, base64, json, time
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from .data import DESTINATIONS, PLACES
from .travel_dna import TravelDNA, ChatRequest, ChatMessage
from .planner import Plan, build_plan
from . import ai, live_data, rag
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
DB=Path(os.getenv('TRAVYY_DB','travyy.db'))
SECRET=os.getenv('JWT_SECRET','dev-only-change-this-secret')
def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def init():
 c=db(); c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,password_hash TEXT,display_name TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,destination TEXT,days INTEGER,budget INTEGER,travellers INTEGER,pace TEXT,itinerary_json TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);''');
 # Backwards-compatible migration for databases created by earlier builds.
 cols={r['name'] for r in c.execute('PRAGMA table_info(trips)').fetchall()}
 if 'itinerary_json' not in cols: c.execute('ALTER TABLE trips ADD COLUMN itinerary_json TEXT')
 if 'details_json' not in cols: c.execute('ALTER TABLE trips ADD COLUMN details_json TEXT')
 c.execute('CREATE TABLE IF NOT EXISTS chat_memory(user_id INTEGER PRIMARY KEY, messages_json TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0)')
 c.execute('CREATE TABLE IF NOT EXISTS travel_dna(user_id INTEGER PRIMARY KEY, profile_json TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)')
 c.commit(); c.close()
def b64(x): return base64.urlsafe_b64encode(x).decode().rstrip('=')
def token(uid):
 head=b64(b'{"alg":"HS256","typ":"JWT"}'); body=b64(json.dumps({'sub':uid,'exp':int(time.time())+86400*7}).encode()); sig=b64(hmac.new(SECRET.encode(),f'{head}.{body}'.encode(),hashlib.sha256).digest()); return f'{head}.{body}.{sig}'
def user(authorization: Optional[str]=Header(None)):
 if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Please sign in')
 try:
  h,p,s=authorization[7:].split('.'); good=hmac.compare_digest(s,b64(hmac.new(SECRET.encode(),f'{h}.{p}'.encode(),hashlib.sha256).digest())); payload=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))
  if not good or payload['exp']<time.time(): raise ValueError()
  uid=int(payload['sub']); c=db(); exists=c.execute('SELECT 1 FROM users WHERE id=?',(uid,)).fetchone(); c.close()
  if not exists: raise ValueError()
  return uid
 except Exception: raise HTTPException(401,'Invalid or expired session')
app=FastAPI(title='Travyy API',version='0.6.2',description='Source-backed travel knowledge and deterministic itinerary planning.')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('TRAVYY_CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_credentials=False,allow_methods=['*'],allow_headers=['*'])
@app.on_event('startup')
def startup(): init()
class Register(BaseModel): email: str; password: str; display_name: str
class Login(BaseModel): email: str; password: str
@app.get('/api/health')
def health(): return {'status':'ok','app':'Travyy API','demo_data':True,'ai':ai.status()}
@app.post('/api/auth/register')
def register(x:Register):
 if len(x.password)<8: raise HTTPException(400,'Password must be at least 8 characters')
 salt=secrets.token_bytes(16); digest=hashlib.scrypt(x.password.encode(),salt=salt,n=2**14,r=8,p=1).hex(); c=db()
 try: cur=c.execute('INSERT INTO users(email,password_hash,display_name) VALUES(?,?,?)',(x.email.lower(),salt.hex()+':'+digest,x.display_name)); c.commit(); uid=cur.lastrowid
 except sqlite3.IntegrityError: raise HTTPException(409,'Email already registered')
 finally: c.close()
 return {'token':token(uid),'user':{'id':uid,'email':x.email.lower(),'display_name':x.display_name}}
@app.post('/api/auth/login')
def login(x:Login):
 c=db(); row=c.execute('SELECT * FROM users WHERE email=?',(x.email.lower(),)).fetchone(); c.close()
 if not row: raise HTTPException(401,'Incorrect email or password')
 salt,digest=row['password_hash'].split(':'); check=hashlib.scrypt(x.password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()
 if not hmac.compare_digest(check,digest): raise HTTPException(401,'Incorrect email or password')
 return {'token':token(row['id']),'user':{'id':row['id'],'email':row['email'],'display_name':row['display_name']}}
@app.get('/api/auth/me')
def me(uid:int=Depends(user)):
 c=db(); r=c.execute('SELECT id,email,display_name FROM users WHERE id=?',(uid,)).fetchone(); c.close()
 if not r: raise HTTPException(401,'Account no longer exists')
 return dict(r)
@app.get('/api/destinations')
def destinations(): return [{**d,'coordinates':live_data.CENTRES[d['id']]} for d in DESTINATIONS]
@app.get('/api/places')
def places(destination:str,category:str='attraction'):
 rows=[p for p in PLACES if p['destination_id']==destination.lower() and p['category']==category]
 return {'items':rows,'demo_data':category!='attraction','notice':'Source-backed attractions; hours, fees and coordinates need independent confirmation.' if category=='attraction' else 'Synthetic sample lodging, not real listings. Use live hotel lookup.'}
@app.get('/api/trips')
def trips(uid:int=Depends(user)):
 c=db(); rows=c.execute('SELECT * FROM trips WHERE user_id=? ORDER BY id DESC',(uid,)).fetchall(); c.close()
 result=[]
 for row in rows:
  item=dict(row)
  raw=item.pop('itinerary_json',None)
  item['itinerary']=json.loads(raw) if raw else []
  details=item.pop('details_json',None)
  if details: item.update(json.loads(details))
  result.append(item)
 return result
@app.get('/api/trips/{trip_id}')
def get_trip(trip_id:int,uid:int=Depends(user)):
 c=db(); row=c.execute('SELECT * FROM trips WHERE id=? AND user_id=?',(trip_id,uid)).fetchone(); c.close()
 if not row: raise HTTPException(404,'Trip not found')
 item=dict(row); raw=item.pop('itinerary_json',None); item['itinerary']=json.loads(raw) if raw else []
 details=item.pop('details_json',None)
 if details: item.update(json.loads(details))
 return item
@app.post('/api/plan')
def plan(x:Plan,uid:int=Depends(user)):
 profile=get_dna(uid)
 dest=next((d for d in DESTINATIONS if x.destination.lower() in (d['id'],d['name'].lower())),None)
 # Keep explicit interests higher priority than saved DNA during ranking.
 retrieval_profile=profile
 if profile and x.interests is not None:
  retrieval_profile=profile.model_copy(update={'interests':x.interests})
 diag={}
 rows,retrieval=rag.retrieve(f"{x.destination} {' '.join(x.interests or [])} trip",dest['id'] if dest else None,retrieval_profile,limit=rag.planning_limit(dest['id']) if dest else 12,use_vector=bool(dest) and ai.config()[0]!='catalogue',diagnostics=diag)
 rows=ai.canonical_rows(rows,dest['id']) if dest else []
 try: result=build_plan(x,profile,retrieved_ids=[p['id'] for p in rows])
 except ValueError as e: raise HTTPException(404,str(e))
 result['retrieval_mode']=retrieval
 result['rag_diagnostics']={**diag,'retrieval_mode':retrieval,'retrieved_count':len(rows)}
 result['sources']=rag.sources([p for day in result['itinerary'] for p in day['stops']])
 dest=result['destination']
 details={k:v for k,v in result.items() if k not in ('destination','days','budget','travellers','pace','itinerary')}
 c=db()
 try:
  cur=c.execute('INSERT INTO trips(user_id,title,destination,days,budget,travellers,pace,itinerary_json,details_json) VALUES(?,?,?,?,?,?,?,?,?)',(uid,f'{dest["name"]} escape',dest['name'],x.days,x.budget,x.travellers,result['pace'],json.dumps(result['itinerary']),json.dumps(details)))
  c.commit(); result['trip_id']=cur.lastrowid
 finally: c.close()
 return result

def get_dna(uid):
 c=db()
 try:
  row=c.execute('SELECT profile_json FROM travel_dna WHERE user_id=?',(uid,)).fetchone()
  return TravelDNA.model_validate_json(row['profile_json']) if row else None
 finally: c.close()

@app.get('/api/travel-dna')
def read_dna(uid:int=Depends(user)):
 return {'profile':get_dna(uid)}

@app.put('/api/travel-dna')
def save_dna(profile:TravelDNA,uid:int=Depends(user)):
 c=db()
 try:
  c.execute("INSERT INTO travel_dna(user_id,profile_json) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET profile_json=excluded.profile_json,updated_at=CURRENT_TIMESTAMP",(uid,profile.model_dump_json()))
  c.commit()
 finally: c.close()
 return {'profile':profile}


def memory(uid):
 c=db()
 try:
  row=c.execute('SELECT messages_json,revision FROM chat_memory WHERE user_id=?',(uid,)).fetchone()
  return (json.loads(row['messages_json']),row['revision']) if row else ([],0)
 finally: c.close()

@app.get('/api/ai/status')
def ai_status(): return ai.status()

@app.get('/api/rag/status')
def rag_status(): return rag.status()

@app.get('/api/chat/history')
def chat_history(uid:int=Depends(user)):
 messages,revision=memory(uid)
 return {'messages':messages,'revision':revision}

@app.delete('/api/chat/history')
def clear_history(uid:int=Depends(user)):
 c=db()
 try:
  c.execute("INSERT INTO chat_memory(user_id,messages_json,revision) VALUES(?, '[]',1) ON CONFLICT(user_id) DO UPDATE SET messages_json='[]',revision=revision+1",(uid,))
  c.commit()
 finally: c.close()
 return {'cleared':True}

@app.post('/api/chat')
def chat(request:ChatRequest,authorization:Optional[str]=Header(None)):
 if request.messages[-1].role!='user': raise HTTPException(400,'The last message must be from the user')
 uid=user(authorization) if authorization else None
 profile=get_dna(uid) if uid else None
 saved,revision=memory(uid) if uid else ([],0)
 prior=[]
 if uid:
  c=db()
  try: prior=[dict(r) for r in c.execute('SELECT destination,days,budget,travellers FROM trips WHERE user_id=? ORDER BY id DESC LIMIT 5',(uid,))]
  finally: c.close()
 # New clients submit only the latest user message; older ones can submit their own history.
 supplied=[m.model_dump() for m in request.messages]
 context=(saved+supplied)[-30:] if len(supplied)==1 else supplied[-30:]
 messages=[ChatMessage(role=m['role'],content=m['content'][:3000]) for m in context]
 # Use only server-side structured state for authenticated latest-message requests.
 # Older clients and guests can replay their user turns from supplied history.
 prior_state=None
 if uid and len(supplied)==1:
  previous=next((m for m in reversed(saved) if m.get('role')=='assistant'),None)
  if previous is not None and 'conversation_state' in previous: prior_state=previous['conversation_state']
 result=ai.reply(messages,profile,prior,allow_model=uid is not None,prior_state=prior_state)
 if uid:
  record={'role':'assistant','content':result['reply'],'destination_id':result.get('destination_id'),'mode':result.get('mode'),'draft':result.get('draft'),'provider_warning':result.get('provider_warning'),'sources':result.get('sources',[]),'retrieval_mode':result.get('retrieval_mode'),'rag_diagnostics':result.get('rag_diagnostics'),'budget_summary':result.get('budget_summary'),'itinerary':result.get('itinerary'),'groups':result.get('groups'),'conversation_state':result.get('conversation_state',{}),'suggestions':result.get('suggestions',[]),'missing_fields':result.get('missing_fields',[]),'alternatives':result.get('alternatives',[]),'plan_settings':result.get('plan_settings'),'warnings':result.get('warnings',[])}
  merged=(context+[record])[-30:]
  c=db()
  try:
   c.execute('BEGIN IMMEDIATE')
   row=c.execute('SELECT revision FROM chat_memory WHERE user_id=?',(uid,)).fetchone()
   if (row['revision'] if row else 0)!=revision: raise HTTPException(409,'Conversation changed. Please reload and try again.')
   c.execute('INSERT INTO chat_memory(user_id,messages_json,revision) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET messages_json=excluded.messages_json,revision=excluded.revision',(uid,json.dumps(merged),revision+1)); c.commit()
  finally: c.close()
 return result

def checked_destination(destination):
 if destination not in live_data.CENTRES: raise HTTPException(404,'Unknown destination')
 return destination

@app.get('/api/live/{destination}/weather')
def live_weather(destination:str): return live_data.weather(checked_destination(destination))

@app.get('/api/live/{destination}/map')
def live_map(destination:str): return live_data.map_info(checked_destination(destination))

@app.get('/api/live/{destination}/nearby')
def live_nearby(destination:str, category:str='hotels'):
 if category not in ('hotels','transport'): raise HTTPException(422,'Choose hotels or transport')
 return live_data.nearby(checked_destination(destination),category)
