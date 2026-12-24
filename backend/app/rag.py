"""Small local source index. Explicit build; no background downloads or user data in Chroma."""
import hashlib
import json
import os
import re
from pathlib import Path
from threading import RLock
import httpx
from .data import KNOWLEDGE

ROOT=Path(__file__).resolve().parents[1]
LOCK=RLock()
CLIENTS={}
BY_ID={p['id']:p for p in KNOWLEDGE}
INTERESTS={'beach':{'beach','sunset','relax'},'heritage':{'heritage','temple','fort','architecture','palace','history','museum','monastery','culture'},'nature':{'nature','mountain','lake','forest','river','viewpoint','wildlife','waterfall'},'food':{'food','shopping','tea','walk'},'adventure':{'adventure','trek','mountain'},'wellness':{'wellness','quiet','relax','ashram'}}
def settings():
    base=os.getenv('OLLAMA_EMBED_BASE_URL',os.getenv('OLLAMA_BASE_URL','http://127.0.0.1:11434/v1')).rstrip('/')
    if base.endswith('/v1'): base=base[:-3]
    model=os.getenv('OLLAMA_EMBED_MODEL','nomic-embed-text')
    path=Path(os.getenv('TRAVYY_CHROMA_DIR',str(ROOT/'data'/'chroma'))).resolve()
    collection='travyy_'+hashlib.sha256((model+'|'+json.dumps(KNOWLEDGE,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()[:24]
    return base,model,path,collection

def planning_limit(destination):
    # The catalogue is deliberately small. A plan needs the entire scoped
    # candidate set so affordable alternatives aren't lost in a top-k cutoff.
    return max(1,sum(p['destination_id']==destination for p in KNOWLEDGE))

def enabled(): return os.getenv('TRAVYY_RAG_ENABLED','1').lower() in ('1','true','yes')
def document(p):
    return f"{p['name']} | {p['destination_id']} | {p['area']} | {' '.join(p['tags'])}. {p['description']}"
def embed(texts,query=False):
    base,model,_,_=settings()
    prefix=('search_query: ' if query else 'search_document: ') if 'nomic-embed-text' in model else ''
    # Keep model warm during indexing; release it after query to leave RAM for chat.
    r=httpx.post(base+'/api/embed',json={'model':model,'input':[prefix+t for t in texts],'keep_alive':0 if query else '5m'},timeout=httpx.Timeout(300,connect=10))
    r.raise_for_status()
    values=r.json()['embeddings']
    if len(values)!=len(texts) or any(not v or len(v)!=len(values[0]) for v in values): raise ValueError('Invalid embeddings')
    return values
def client():
    import chromadb
    from chromadb.config import Settings
    _,_,path,_=settings()
    with LOCK:
        if path not in CLIENTS:
            CLIENTS[path]=chromadb.PersistentClient(path=str(path),settings=Settings(anonymized_telemetry=False))
        return CLIENTS[path]
def ready_collection():
    _,_,path,name=settings()
    if not (path/'chroma.sqlite3').exists(): return None
    try:
        collection=client().get_collection(name,embedding_function=None)
        return collection if collection.count()==len(KNOWLEDGE) else None
    except Exception: return None
def status():
    _,model,_,_=settings()
    ready=enabled() and ready_collection() is not None
    return {'enabled':enabled(),'ready':ready,'embedding_model':model,'records':len(KNOWLEDGE),'destination_records':{d:sum(p['destination_id']==d for p in KNOWLEDGE) for d in sorted({p['destination_id'] for p in KNOWLEDGE})},'mode':'vector' if ready else 'keyword','notice':'Index built; Ollama must be running for queries.' if ready else 'Source-backed keyword retrieval available. Build the local index with python -m app.rag build.'}

def build(progress=False):
    """Run offline from the backend directory after pulling the embedding model."""
    _,_,_,name=settings()
    with LOCK:
        c=client().get_or_create_collection(name,embedding_function=None,metadata={'hnsw:space':'cosine'})
        existing=set(c.get(include=[])['ids'])
        for start in range(0,len(KNOWLEDGE),8):
            batch=[p for p in KNOWLEDGE[start:start+8] if p['id'] not in existing]
            if not batch: continue
            if progress:
                import sys
                print(f"Indexing records {start+1}–{min(start+8,len(KNOWLEDGE))} of {len(KNOWLEDGE)}...",file=sys.stderr,flush=True)
            docs=[document(p) for p in batch]
            c.upsert(ids=[p['id'] for p in batch],documents=docs,embeddings=embed(docs),
                metadatas=[{'destination':p['destination_id'],'source_url':p['source_url']} for p in batch])
        if c.count()!=len(KNOWLEDGE): raise RuntimeError('Index count mismatch')
    return status()

def words(s): return set(re.findall(r'[a-z0-9]+',s.lower()))
def interest_tags(dna): return set().union(*(INTERESTS.get(i,{i}) for i in (dna.interests if dna else [])))
def retrieve(query,destination=None,dna=None,limit=6,use_vector=True,diagnostics=None):
    diag=diagnostics if diagnostics is not None else {}
    diag.update({'destination_filter':destination,'requested_limit':limit,'index_ready':False,'fallback_reason':None})
    pool=[p for p in KNOWLEDGE if not destination or p['destination_id']==destination]
    if not pool:
        diag['fallback_reason']='no_matching_destination'; return [],'keyword'
    prefs=interest_tags(dna)
    q=words(query)
    def score(p): return 3*len(q & words(document(p)))+len(prefs & set(p['tags']))
    fallback=sorted(pool,key=lambda p:(-score(p),p['id']))[:limit]
    if not use_vector or not enabled():
        diag['fallback_reason']='vector_disabled_or_guest'; return fallback,'keyword'
    try:
        c=ready_collection()
        if c is None:
            diag['fallback_reason']='index_not_ready'; return fallback,'keyword'
        diag['index_ready']=True
        enhanced=query[:1200]+(' | travel interests: '+', '.join(dna.interests) if dna else '')
        query_vec=embed([enhanced],query=True)
        kwargs={'query_embeddings':query_vec,'n_results':min(len(pool),max(limit*2,limit)),'include':['distances']}
        if destination: kwargs['where']={'destination':destination}
        res=c.query(**kwargs)
        ranked=[BY_ID[i] for i in dict.fromkeys(res['ids'][0]) if i in BY_ID and (not destination or BY_ID[i]['destination_id']==destination)]
        # slight reranking for explicit query terms and DNA; semantic order stays primary.
        order={p['id']:i for i,p in enumerate(ranked)}
        ranked.sort(key=lambda p:order[p['id']]-.35*score(p))
        if len(ranked)>=min(limit,len(pool)): return ranked[:limit],'vector'
        diag['fallback_reason']='insufficient_filtered_vector_results'
    except Exception as exc:
        diag['fallback_reason']=type(exc).__name__
    return fallback,'keyword'
def sources(rows):
    return [{'id':p['id'],'name':p['name'],'url':p['source_url'],'checked':p['source_checked'],**({'fee_url':p['fee_source_url'],'fee_status':p.get('entry_fee_status')} if p.get('fee_source_url') else {})} for p in (BY_ID[i] for i in dict.fromkeys(r['id'] for r in rows) if i in BY_ID)]
def facts(rows):
    return [{'id':p['id'],'name':p['name'],'destination':p['destination_id'],'area':p['area'],'description':p['description'],
        'tags':p['tags'],'source_url':p['source_url'],'entry_fee_inr':p['entry_fee_inr'],'opening_hours':p['opening_hours'],'entry_fee_note':p.get('entry_fee_note')} for p in rows]
if __name__=='__main__':
    import sys
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
    action=sys.argv[1] if len(sys.argv)>1 else 'status'
    if action not in ('build','status'): raise SystemExit('Use python -m app.rag build|status')
    print(json.dumps(build(progress=True) if action=='build' else status(),indent=2))
