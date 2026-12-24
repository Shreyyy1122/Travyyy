"""Provider-neutral guide. Deterministic sourced travel answers; model only for general chat."""
import json, os, re
import httpx
from .data import DESTINATIONS, KNOWLEDGE
from .travel_dna import chat_provider
from .live_data import weather
from . import rag, conversation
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
            'rag':rag.status(),'backend_version':'0.6.2',
            'notice':'Index readiness is separate from successful retrieval. Factual travel answers are calculated by Python.'}

def mentioned(text):
    return [d for d in DESTINATIONS if re.search(r'\b'+re.escape(d['name'].lower())+r'\b',text.lower())]

TRAVEL=re.compile(r'\b(?:plan|itinerary|trip|travel|budget|cost|days?|visit|see|attractions?|sightseeing|recommend|suggest|places?|weather|forecast|rain|temperature|nearby|heritage|beach|source|fees?|hours|hotel|transport|there|group|route|things|more|instead|what about)\b',re.I)
PLAN=re.compile(r'\b(?:plan|itinerary|trip|budget|cost|days?)\b',re.I)
HISTORY=('previous trip','past trip','saved trip','my trips','last trip')
WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10}
def resolve_destination(messages):
    state,intent,_=conversation.advance(conversation.replay(messages[:-1]),messages[-1].content)
    return conversation.DEST.get(state.get('destination_id')) if intent else None

def draft_from(messages,dna):
    state,intent,_=conversation.advance(conversation.replay(messages[:-1]),messages[-1].content)
    return conversation.draft(state) if intent else None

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

def reply(messages,dna,previous_trips,allow_model=True,prior_state=None):
    current=messages[-1].content; last=current.lower()
    prior_state=conversation.replay(messages[:-1]) if prior_state is None else prior_state
    state,intent,errors=conversation.advance(prior_state,current)
    dest=conversation.DEST.get(state.get('destination_id')) if intent else None
    draft=conversation.draft(state) if intent else None
    provider,base,model,key=config()
    fallback=chat_provider.reply([messages[-1]],dna)
    def result(text,mode='catalogue_demo',rows=(),retrieval='not_used',diagnostics=None,**extra):
        return {'reply':text,'mode':mode,'destination_id':dest['id'] if dest else None,
                'sources':rag.sources(rows),'retrieval_mode':retrieval,'conversation_state':state,'rag_diagnostics':diagnostics or {'destination_filter':None,'retrieved_count':0},**extra}

    if any(p in last for p in HISTORY):
        lines=[f"• {t['destination']} — {t['days']} days, ₹{t['budget']:,}, {t['travellers']} traveller(s)" for t in previous_trips]
        return result('Your recent saved trips:\n'+'\n'.join(lines) if lines else 'You have no saved trips in this account yet.',destination_id=None)
    if len(mentioned(current))>1:
        return result('Please select one destination at a time so attraction and budget results stay correctly scoped.',destination_id=None)
    if dest and intent=='weather':
        w=weather(dest['id'])
        if w['status']=='live':
            lines=[f"• {d['date']}: {d['condition']}, {d['low']}–{d['high']}°C, rain probability {d['rain_probability']}%" for d in w['days'][:5]]
            return result(f"Open-Meteo forecast for {dest['name']}:\n"+'\n'.join(lines)+'\nForecasts can change.',mode='live_data')
        return result(f"Weather for {dest['name']} is unavailable right now. Try the live weather card later.")
    if dest and intent=='plan':
        # Clarify incomplete and invalid inputs before spending RAM on vector retrieval.
        if errors:
            return result(' '.join(errors),draft=draft,missing_fields=[])
        if 'travellers' not in draft and dna:
            # DNA is an editable default; explicit user messages always win.
            draft['travellers']={'solo':1,'couple':2,'friends':3,'family':4}[dna.companions]
        missing=[k for k in ('days','budget','travellers') if k not in draft]
        if missing:
            labels={'days':'How many days?','budget':'What is your total group budget in INR, excluding intercity travel?','travellers':'How many travellers?'}
            prompts={'days':['2 days','3 days','5 days'],'budget':['₹10,000','₹15,000','₹25,000'],'travellers':['Solo','2 people','4 people']}
            first=missing[0]
            return result(f"Let's plan {dest['name']}. "+labels[first],draft=draft,missing_fields=missing,suggestions=prompts[first])
    if dest:
        diag={}
        # Fetch the entire small destination pool; rank with vector and DNA.
        retrieval_profile=dna
        if dna and draft and 'interests' in draft:
            retrieval_profile=dna.model_copy(update={'interests':draft['interests']})
        query=dest['name']+' '+(' '.join(draft.get('interests',[])) if draft else '')+' trip' if intent=='plan' else current
        rows,ret=rag.retrieve(query,dest['id'],retrieval_profile,limit=rag.planning_limit(dest['id']) if intent=='plan' else 12,use_vector=allow_model and provider!='catalogue',diagnostics=diag)
        rows=canonical_rows(rows,dest['id'])
        diag.update({'destination_filter':dest['id'],'retrieved_count':len(rows),'retrieval_mode':ret})
        if not rows:
            return result('No matching source records were returned for this destination. Try again later.',retrieval=ret,diagnostics=diag,draft=draft)
        if intent=='plan' and draft:
            travellers=draft.get('travellers',{'solo':1,'couple':2,'friends':3,'family':4}.get(dna.companions,2) if dna else 2)
            draft.setdefault('travellers',travellers)
            # Explicit budget is authoritative; DNA remains a preference, not a guarantee.
            x=Plan(destination=dest['id'],**{k:v for k,v in draft.items() if k!='destination_id'})
            p=build_plan(x,dna,retrieved_ids=[r['id'] for r in rows])
            summary=p['budget_summary']; stops=[s for day in p['itinerary'] for s in day['stops']]
            lines=[f"{dest['name']} — {p['days']} days, {travellers} traveller(s)."]
            lines += [f"Day {day['day']}: "+(' → '.join(s['name'] for s in day['stops']) or day['title'])+
                      (f" ({day['route_km_estimate']} km between stops, straight-line estimate)" if len(day['stops'])>1 else '') for day in p['itinerary']]
            lines += ['','Estimated group costs:']+[f"{k}: ₹{v:,}" for k,v in summary['breakdown'].items()]
            lines += [f"Estimated total: ₹{summary['estimated_total']:,} (budget ₹{p['budget']:,}).",
                f"Over budget by ₹{-summary['remaining']:,}." if summary['over_budget'] else f"Estimated remaining budget: ₹{summary['remaining']:,}.",
                'Basic free visits use documented/reported admission; other activity reserves and accommodation/food/transport are illustrative, not live quotes. Intercity travel, taxes and paid extras excluded. Check actual prices and hours.',
                'Open the trip planner to adjust and save.']
            alternatives=[]
            if summary['over_budget']:
                # Calculate cheaper variants with the same verified attraction pool.
                candidates=[(x.model_copy(update={'stay':'hostel','budget_style':'budget'}),'Use hostel and budget style','Budget stay & meals')]
                if x.days>1:
                    candidates.append((x.model_copy(update={'days':x.days-1}),f'Make it {x.days-1} days','One day shorter'))
                for variant,prompt,label in candidates:
                    cost=build_plan(variant,dna,retrieved_ids=[r['id'] for r in rows])['budget_summary']
                    if cost['estimated_total']<summary['estimated_total']:
                        alternatives.append({'label':label,'estimated_total':cost['estimated_total'],'over_budget':cost['over_budget'],'prompt':prompt})
                if alternatives:
                    lines += ['','Lower-cost options (recalculated estimates):']+[f"{a['label']}: ₹{a['estimated_total']:,}"+(' (still over budget)' if a['over_budget'] else ' (within budget)') for a in alternatives]
            lines+=source_lines(stops)
            return result('\n'.join(lines),'validated_plan' if allow_model and provider!='catalogue' else 'catalogue_demo',stops,ret,diag,draft=draft,
                          budget_summary=summary,itinerary=p['itinerary'],warnings=p['warnings'],alternatives=alternatives,
                          plan_settings={k:p[k] for k in ('pace','interests','transport','stay','budget_style','start_date','origin')},
                          suggestions=['Make it relaxed','Focus on heritage','Show budget breakdown'])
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
                i+=1; lines.append(f"{i}. {p['name']} — {p['description']}"+(' (Separate booking/verification; not automatically scheduled.)' if not p.get('planner_eligible',True) else ''))
        lines+=source_lines(chosen)+['Check current entry fees, hours, and routes before visiting.']
        return result('\n'.join(lines),'grounded_recommendations',chosen,ret,diag,draft=draft,
                      groups=[{'place_ids':[p['id'] for p in g]} for g in groups])
    # Generic travel discovery stays deterministic; no cross-destination place list from Qwen.
    if TRAVEL.search(last):
        if (conversation.PLAN.search(last) or conversation.RECOMMEND.search(last) or conversation.WEATHER.search(last)) and not mentioned(current) and re.search(r'\b(?:to|in|visit|weather in|for)\s+[a-z]+',last):
            return result('I need a supported destination before I can give source-backed places or a budget. Choose Goa, Jaipur, Manali, Udaipur, Munnar, Rishikesh, Hampi or Leh.',destination_id=None)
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
