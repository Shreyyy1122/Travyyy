"""Provider-neutral guide. Deterministic sourced travel answers; model only for general chat."""
import json, os, re
import httpx
from .data import DESTINATIONS, KNOWLEDGE
from .travel_dna import chat_provider
from .live_data import weather
from . import rag
from .planner import Plan, build_plan, distance

def config():
    provider=os.getenv('TRAVYY_AI_PROVIDER','catalogue').strip().lower()
    if provider=='ollama':
        return provider,os.getenv('OLLAMA_BASE_URL','http://127.0.0.1:11434/v1').rstrip('/'),os.getenv('OLLAMA_MODEL','qwen2.5:3b'),''
    if provider=='openai':
        return provider,os.getenv('LLM_BASE_URL','https://api.openai.com/v1').rstrip('/'),os.getenv('LLM_MODEL','gpt-4o-mini'),os.getenv('LLM_API_KEY','')
    return 'catalogue','','',''

def status():
    provider,_,model,key=config()
    return {'provider':provider,'model':model or None,'configured':provider=='ollama' or (provider=='openai' and bool(key)),
            'rag':rag.status(),'backend_version':'0.5.1',
            'notice':'Index readiness is separate from successful retrieval. Factual travel answers are calculated by Python.'}

def mentioned(text):
    return [d for d in DESTINATIONS if re.search(r'\b'+re.escape(d['name'].lower())+r'\b',text.lower())]

TRAVEL=re.compile(r'\b(?:plan|itinerary|trip|travel|budget|cost|days?|visit|see|attractions?|sightseeing|recommend|suggest|places?|weather|forecast|rain|temperature|nearby|heritage|beach|source|fees?|hours|hotel|transport|there|group|route|things|more|instead|what about)\b',re.I)
PLAN=re.compile(r'\b(?:plan|itinerary|trip|budget|cost|days?)\b',re.I)
HISTORY=('previous trip','past trip','saved trip','my trips','last trip')
WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
def resolve_destination(messages):
    current=messages[-1].content
    explicit=mentioned(current)
    if len(explicit)==1: return explicit[0]
    if explicit or not TRAVEL.search(current): return None
    # Only carry a city into clear follow-ups, not a new unsupported-city request.
    if not (re.search(r'\b(?:there|it|that|same|more|instead)\b',current,re.I) or re.match(r'^\s*(?:budget|for|under|make it|change|\d+\s*[- ]?days?)\b',current,re.I)): return None
    for m in reversed(messages[:-1]):
        if m.role!='user': continue
        found=mentioned(m.content)
        if found: return found[0] if len(found)==1 else None
    return None

def draft_from(messages,dna):
    dest=resolve_destination(messages)
    if not dest: return None
    draft={'destination_id':dest['id']}
    for m in reversed(messages[-12:]):
        if m.role!='user': continue
        s=m.content.lower().replace(',','')
        found=mentioned(s)
        if any(d['id']!=dest['id'] for d in found): break
        d=re.search(r'\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\s*[- ]?\s*days?\b',s)
        if d:
            n=WORDS.get(d[1],int(d[1]) if d[1].isdigit() else 0)
            if 1<=n<=14: draft.setdefault('days',n)
        t=re.search(r'\b(\d{1,2})\s*(?:travell?ers|people|persons|adults|friends)\b',s)
        if t and 1<=int(t[1])<=20: draft.setdefault('travellers',int(t[1]))
        elif re.search(r'\bsolo\b',s): draft.setdefault('travellers',1)
        elif re.search(r'\b(?:couple|two people)\b',s): draft.setdefault('travellers',2)
        b=re.search(r'(?:₹\s*|inr\s*|rs\.?\s*|budget\s*(?:of|is|:)?\s*)(\d+(?:\.\d+)?)\s*(k|lakh)?',s)
        if not b: b=re.search(r'\b(\d+(?:\.\d+)?)\s*(k|lakh)?\s*(?:inr|rupees|rs\.?)\b',s)
        if b:
            val=int(float(b[1])*{'k':1000,'lakh':100000}.get(b[2],1))
            if 0<val<=100000000: draft.setdefault('budget',val)
    return draft

def canonical_rows(rows,destination):
    # Never trust model output or vector metadata for content/URLs.
    seen=set(); result=[]
    for row in rows:
        p=rag.BY_ID.get(row.get('id'))
        if p and p['destination_id']==destination and p['id'] not in seen:
            result.append(p); seen.add(p['id'])
    return result

def cluster_places(rows,max_km=5):
    """Greedy complete-link groups: all members within max_km of one another."""
    groups=[]
    for p in rows:
        eligible=[g for g in groups if all(distance(q,p)<=max_km for q in g)]
        if eligible: min(eligible,key=lambda g:min(distance(q,p) for q in g)).append(p)
        else: groups.append([p])
    return groups

def count_request(text):
    found=re.search(r'\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)\b(?:\s+[a-z-]+){0,4}\s+(?:attractions?|places?|sights?|spots?)\b',text)
    if not found: return 5
    return max(1,min(12,WORDS.get(found[1],int(found[1]) if found[1].isdigit() else 5)))

def source_lines(rows,dna=None):
    return ['','Tourism source references (dataset):']+[f"{p['name']}: {p['source_url']}" for p in rows] if rows else []

def reply(messages,dna,previous_trips,allow_model=True):
    current=messages[-1].content; last=current.lower()
    dest=resolve_destination(messages); draft=draft_from(messages,dna)
    provider,base,model,key=config()
    fallback=chat_provider.reply([messages[-1]],dna)
    def result(text,mode='catalogue_demo',rows=(),retrieval='not_used',diagnostics=None,**extra):
        return {'reply':text,'mode':mode,'destination_id':dest['id'] if dest else None,
                'sources':rag.sources(rows),'retrieval_mode':retrieval,'rag_diagnostics':diagnostics or {'destination_filter':None,'retrieved_count':0},**extra}

    if any(p in last for p in HISTORY):
        lines=[f"• {t['destination']} — {t['days']} days, ₹{t['budget']:,}, {t['travellers']} traveller(s)" for t in previous_trips]
        return result('Your recent saved trips:\n'+'\n'.join(lines) if lines else 'You have no saved trips in this account yet.',destination_id=None)
    if len(mentioned(current))>1:
        return result('Please select one destination at a time so attraction and budget results stay correctly scoped.',destination_id=None)
    if dest and re.search(r'\b(?:weather|forecast|rain|temperature)\b',last):
        w=weather(dest['id'])
        if w['status']=='live':
            lines=[f"• {d['date']}: {d['condition']}, {d['low']}–{d['high']}°C, rain probability {d['rain_probability']}%" for d in w['days'][:5]]
            return result(f"Open-Meteo forecast for {dest['name']}:\n"+'\n'.join(lines)+'\nForecasts can change.',mode='live_data')
        return result(f"Weather for {dest['name']} is unavailable right now. Try the live weather card later.")
    if dest:
        diag={}
        # Fetch the entire small destination pool; rank with vector and DNA.
        rows,ret=rag.retrieve(current,dest['id'],dna,limit=12,use_vector=allow_model and provider!='catalogue',diagnostics=diag)
        rows=canonical_rows(rows,dest['id'])
        diag.update({'destination_filter':dest['id'],'retrieved_count':len(rows),'retrieval_mode':ret})
        if not rows:
            return result('No matching source records were returned for this destination. Try again later.',retrieval=ret,diagnostics=diag,draft=draft)
        if PLAN.search(last) and draft and 'days' in draft and 'budget' in draft:
            travellers=draft.get('travellers',{'solo':1,'couple':2,'friends':3,'family':4}.get(dna.companions,2) if dna else 2)
            draft.setdefault('travellers',travellers)
            # Explicit budget is authoritative; DNA remains a preference, not a guarantee.
            x=Plan(destination=dest['id'],days=draft['days'],budget=draft['budget'],travellers=travellers)
            p=build_plan(x,dna,retrieved_ids=[r['id'] for r in rows])
            summary=p['budget_summary']; stops=[s for day in p['itinerary'] for s in day['stops']]
            lines=[f"{dest['name']} — {p['days']} days, {travellers} traveller(s)."]
            lines += [f"Day {day['day']}: "+(' → '.join(s['name'] for s in day['stops']) or day['title'])+
                      (f" ({day['route_km_estimate']} km between stops, straight-line estimate)" if len(day['stops'])>1 else '') for day in p['itinerary']]
            lines += ['','Estimated group costs:']+[f"{k}: ₹{v:,}" for k,v in summary['breakdown'].items()]
            lines += [f"Estimated total: ₹{summary['estimated_total']:,} (budget ₹{p['budget']:,}).",
                f"Over budget by ₹{-summary['remaining']:,}." if summary['over_budget'] else f"Estimated remaining budget: ₹{summary['remaining']:,}.",
                'Activity reserves and accommodation/food/transport are illustrative; not live quotes or verified tickets. Intercity travel, taxes and paid extras excluded. Check actual prices and hours.',
                'Open the trip planner to adjust and save.']
            lines+=source_lines(stops)
            return result('\n'.join(lines),'validated_plan' if allow_model and provider!='catalogue' else 'catalogue_demo',stops,ret,diag,draft=draft,
                          budget_summary=summary,itinerary=p['itinerary'])
        if PLAN.search(last) and not re.search(r'\b(?:attractions?|places?|sights?|spots?)\b',last):
            missing=[label for key,label in [('days','duration in days'),('budget','total INR budget')] if key not in (draft or {})]
            if missing: return result(f"I can plan {dest['name']} using its sourced attractions. Please specify "+" and ".join(missing)+". Add traveller count if you prefer.",'catalogue_demo',(),ret,diag,draft=draft)
        n=count_request(last)
        # Match explicit interests rather than blindly following saved preferences.
        explicit=set().union(*(tags for interest,tags in rag.INTERESTS.items() if re.search(r'\b'+interest+r'\b',last)))
        if explicit:
            matching=[r for r in rows if set(r['tags'])&explicit]
        else: matching=rows
        chosen=matching[:n]
        groups=cluster_places(chosen)
        lines=[f"{dest['name']} — {len(chosen)} source-backed attractions grouped by proximity (approximate straight-line distance)."]
        if len(chosen)<n: lines.append(f"Only {len(chosen)} matching records are available, so I won't invent more.")
        i=0
        for j,g in enumerate(groups,1):
            lines.append(f"\nGroup {j} — "+' / '.join(dict.fromkeys(p['area'] for p in g)))
            for p in g:
                i+=1; lines.append(f"{i}. {p['name']} — {p['description']}")
        lines+=source_lines(chosen)+['Check current entry fees, hours, and routes before visiting.']
        return result('\n'.join(lines),'grounded_recommendations',chosen,ret,diag,draft=draft,
                      groups=[{'place_ids':[p['id'] for p in g]} for g in groups])
    # Generic travel discovery stays deterministic; no cross-destination place list from Qwen.
    if TRAVEL.search(last):
        return result(fallback['reply'],destination_id=fallback.get('destination_id'))
    if provider=='catalogue' or not allow_model or (provider=='openai' and not key):
        return result(fallback['reply'],destination_id=fallback.get('destination_id'))
    # Keep Ollama/hosted chat for a bounded, non-factual acknowledgement only.
    # Freeform model answers cannot provide the app's authoritative facts.
    if not re.fullmatch(r'(?:hi|hey|hello|thanks|thank you|good morning|good evening)[! .]*',last.strip()):
        return result('I can help with sourced attractions, estimated itineraries, live weather and saved trips. Tell me a supported destination or your travel preferences.')
    headers={'Content-Type':'application/json'}
    if key: headers['Authorization']='Bearer '+key
    try:
        system='Greet or acknowledge the user in one short sentence. Do not name places, give prices, or include links. Ask where they want to travel.'
        context={'travel_dna':dna.model_dump() if dna else None,'recent_saved_trips':previous_trips}
        r=httpx.post(base+'/chat/completions',headers=headers,timeout=httpx.Timeout(90,connect=8),
            json={'model':model,'messages':[{'role':'system','content':system+'\nTravel context (JSON): '+json.dumps(context,ensure_ascii=False)},{'role':'user','content':current}],
                  'stream':False,'temperature':.3,'max_tokens':80})
        r.raise_for_status(); text=r.json()['choices'][0]['message']['content']
        if not isinstance(text,str) or not text.strip() or re.search(r'https?://|www\.|\b[a-z0-9-]+\.(?:com|org|net|in|gov|edu)\b|[₹$]|\d|\b(?:rs|inr)\b',text,re.I) or mentioned(text) or any(p['name'].lower() in text.lower() for p in KNOWLEDGE):
            return result('Hello! Which destination would you like to explore?')
        return result(text.strip()[:400],provider,model=model)
    except (httpx.HTTPError,ImportError,ValueError,KeyError,TypeError,IndexError):
        return result('Hello! Which destination would you like to explore?',provider_warning='Configured model did not respond. Using catalogue fallback.')
