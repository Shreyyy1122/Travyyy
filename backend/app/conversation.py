"""Small deterministic dialogue state. Never infer a city or a price from model text."""
import re
from datetime import date
from .data import DESTINATIONS

WORDS = dict(zip(('one','two','three','four','five','six','seven','eight','nine','ten'),range(1,11)))
DEST = {d['id']:d for d in DESTINATIONS}
PLAN = re.compile(r'\b(?:plan|itinerary|trip|budget|cost|days?)\b',re.I)
RECOMMEND = re.compile(r'\b(?:attractions?|places?|sights?|spots?|things to do|sightseeing)\b',re.I)
WEATHER = re.compile(r'\b(?:weather|forecast|rain|temperature)\b',re.I)
INTEREST_ALIASES = {
    'beach':r'beach(?:es)?|coast(?:al)?',
    'heritage':r'heritage|history|historical|culture|forts?|temples?',
    'nature':r'nature|mountains?|forests?|waterfalls?',
    'food':r'food|local cuisine|caf[eé]s?',
    'adventure':r'adventure|treks?|hiking',
    'wellness':r'wellness|yoga|meditation',
}
CHOICES = {'pace':{'relaxed','balanced','packed'},'stay':{'hostel','boutique','resort','flexible'},
           'budget_style':{'budget','comfort','premium'},'transport':{'road','train','flight','flexible'}}
NUM = r'\d{1,12}(?:\.\d{1,3})?'
MONEY = r'(?:₹\s*|inr\s*|rs\.?\s*|budget\s*(?:of|is|:|to)?\s*|under\s+|within\s+)('+NUM+r')\s*(k|lakh(?:s)?)?\b'
AFTER_MONEY = r'\b('+NUM+r')\s*(k|lakh(?:s)?)?\s*(?:inr|rupees|rs\.?)(?:\b|$)'
def cities(text):
    return [d for d in DESTINATIONS if re.search(r'\b'+re.escape(d['name'])+r'\b',text,re.I)]

def clean_state(state):
    if not isinstance(state,dict) or state.get('destination_id') not in DEST or state.get('intent') not in ('plan','recommend','weather'):
        return {}
    result={'destination_id':state['destination_id'],'intent':state['intent'],'slots':{}}
    slots=state.get('slots')
    if not isinstance(slots,dict): return result
    for k,limit in [('days',14),('travellers',20),('budget',100000000)]:
        v=slots.get(k)
        if type(v)==int and 1<=v<=limit: result['slots'][k]=v
    for k,values in CHOICES.items():
        v=slots.get(k)
        if isinstance(v,str) and v in values: result['slots'][k]=v
    if isinstance(slots.get('interests'),list):
        result['slots']['interests']=list(dict.fromkeys(i for i in slots['interests'] if isinstance(i,str) and i in INTEREST_ALIASES))
    if isinstance(slots.get('start_date'),str):
        try: result['slots']['start_date']=date.fromisoformat(slots['start_date']).isoformat()
        except ValueError: pass
    return result

def parse_slots(text,slots):
    s=text.lower().strip().replace(',','')
    updates={}; errors=[]
    d=re.search(r'\b(\d+|'+ '|'.join(WORDS)+r')\s*[- ]?\s*days?\b',s)
    t=re.search(r'\b(\d+|'+ '|'.join(WORDS)+r')\s*(?:travell?ers|people|persons|adults|friends)\b',s)
    b=re.search(MONEY,s) or re.search(AFTER_MONEY,s)
    def n(v): return WORDS[v] if v in WORDS else int(v)
    if d:
        v=n(d[1])
        if 1<=v<=14: updates['days']=v
        else: errors.append('Duration must be 1–14 days.')
    if t:
        v=n(t[1])
        if 1<=v<=20: updates['travellers']=v
        else: errors.append('Traveller count must be 1–20.')
    elif re.search(r'\bsolo\b|\bjust me\b',s): updates['travellers']=1
    elif re.search(r'\bcouple\b|\bthe two of us\b',s): updates['travellers']=2
    # Standalone monetary answers and numbers in a pending plan.
    bare=re.fullmatch(r'('+NUM+r')\s*(k|lakh(?:s)?)?',s)
    expected=next((k for k in ('days','budget','travellers') if k not in slots),None)
    if expected=='travellers' and re.fullmatch(r'(?:for )?(?:'+ '|'.join(WORDS)+r')',s):
        updates['travellers']=WORDS[s.split()[-1]]
    if bare and not b:
        if bare[2] or expected=='budget': b=bare
        elif expected in ('days','travellers') and bare[1].isdigit():
            v=int(bare[1]); limit=14 if expected=='days' else 20
            if 1<=v<=limit: updates[expected]=v
            else: errors.append(f'{expected.capitalize()} must be 1–{limit}.')
    if b:
        if re.search(r'(?:₹|rs\.?|inr)\s*\d[^-–]*[-–]\s*(?:₹\s*)?\d|\d\s*(?:k|lakh)?\s+to\s+(?:₹\s*)?\d',s):
            errors.append('Please specify one total budget rather than a range.')
        elif re.search(r'\b(?:per person|per head|each|per day|daily)\b',s):
            errors.append('Please give the total group budget for the whole trip, not a per-person or daily amount.')
        else:
            unit=(b[2] or '').rstrip('s')
            val=int(float(b[1])*{'k':1000,'lakh':100000}.get(unit,1))
            if 1<=val<=100000000: updates['budget']=val
            else: errors.append('Total budget must be between ₹1 and ₹10 crore.')
    for key,pattern in {
        'pace':r'\b(relaxed|balanced|packed)\b',
        'stay':r'\b(hostel|boutique|resort)\b',
        'budget_style':r'\b(budget|comfort|premium)\s+style\b',
        'transport':r'\b(road|train|flight)\b',
    }.items():
        m=re.search(pattern,s)
        if m: updates[key]=m[1]
    if re.search(r'\b(?:slow(?:er)?|less hectic)\b',s): updates['pace']='relaxed'
    if re.search(r'\b(?:more packed|faster pace)\b',s): updates['pace']='packed'
    # Do not turn incidental food/transport in a full trip request into explicit interests.
    if re.search(r'\b(?:interested in|focus on|only|prefer|interests?|more)\b',s):
        interests=[k for k,p in INTEREST_ALIASES.items() if re.search(r'\b(?:'+p+r')\b',s)]
        if interests: updates['interests']=interests
    start=re.search(r'\b(\d{4}-\d{2}-\d{2})\b',s)
    if start:
        try: updates['start_date']=date.fromisoformat(start[1]).isoformat()
        except ValueError: errors.append('Use a valid start date in YYYY-MM-DD format.')
    return updates,errors

def advance(state,text):
    """Return (updated state, active intent, validation errors). No side effects."""
    state=clean_state(state)
    explicit=cities(text); s=text.lower().strip().replace(',','')
    if len(explicit)>1: return {},None,[]
    if explicit:
        dest=explicit[0]['id']
        if state.get('destination_id')!=dest: state={'destination_id':dest,'intent':'recommend','slots':{}}
        if WEATHER.search(s): intent='weather'
        elif PLAN.search(s) and (not RECOMMEND.search(s) or re.search(r'\b(?:plan|itinerary|trip|budget|cost)\b',s)): intent='plan'
        elif RECOMMEND.search(s): intent='recommend'
        else: intent=state['intent'] if state['intent']=='plan' else 'recommend'
        state['intent']=intent
        updates,errors=parse_slots(s,state['slots'])
        if intent=='recommend' and any(k in updates for k in ('days','budget','travellers')) and not RECOMMEND.search(s):
            intent=state['intent']='plan'
        if intent=='plan': state['slots'].update(updates)
        return state,intent,errors if intent=='plan' else []
    if not state: return {},None,[]
    # Only narrowly scoped revisions can inherit the previous city. Unknown new requests
    # (e.g. "plan Mumbai") reset the previous draft rather than reusing it.
    updates,errors=parse_slots(s,state['slots'])
    known_followup=bool(re.fullmatch(r'(?:\d+(?:\.\d+)?\s*(?:k|lakhs?)?|solo|couple|just me|relaxed|balanced|packed|hostel|boutique|resort|train|road|flight)[.!]?',s))
    slot_only=bool(re.fullmatch(r'(?:for\s+)?(?:\d+|'+ '|'.join(WORDS)+r')\s*(?:days?|people|travell?ers|friends|adults|persons)[.!]?',s))
    budget_only=bool(re.fullmatch(MONEY+r'(?:\s+(?:per person|per head|each|per day|daily))?\s*[.!]?',s) or re.fullmatch(AFTER_MONEY+r'\s*[.!]?',s) or (errors and re.match(r'^(?:₹|rs\.?|inr|budget)\s*',s)))
    weather_followup=bool(re.fullmatch(r'(?:what(?:\x27s| is) (?:the )?)?(?:weather|forecast|temperature)(?: there)?[?!.]?',s))
    cost_followup=bool(re.fullmatch(r'(?:what (?:does it cost|is the cost)|how much(?: does it cost)?|(?:show|give me) (?:the )?budget(?: breakdown)?|cost)[?!.]?',s))
    # Revision prefixes are accepted only if a valid slot was parsed and no extra destination
    # preposition occurs. This protects "make it a trip to Mumbai".
    revision=bool(re.match(r'^(?:make it|change (?:it|the|my)|update|use|switch to|set|focus on|prefer|start on|start date|only|more)\b',s)
                  and (updates or errors) and not re.search(r'\b(?:in|to|for)\s+(?!(?:hostel|boutique|resort|train|road|flight|relaxed|balanced|packed|heritage|beach|nature|food|adventure|wellness|one|two|three|four|five|six|seven|eight|nine|ten)\b)[a-z]+\b',s)
                  and not re.search(r'\b(?:trip to|visit|instead of)\b',s))
    # Handle "set budget to 12000": numeric target doesn't trigger the city guard.
    if weather_followup:
        return {**state,'intent':'weather'},'weather',[]
    if cost_followup:
        return {**state,'intent':'plan'},'plan',[]
    if known_followup or slot_only or budget_only or revision or (updates and re.fullmatch(r'(?:for )?(?:'+ '|'.join(WORDS)+r')',s)):
        if updates or errors:
            state['intent']='plan'; state['slots'].update(updates)
            return state,'plan',errors
    if re.fullmatch(r'(?:show|suggest|recommend)(?: me)? (?:more|other) (?:places|attractions)(?: there)?[?!.]?',s):
        return {**state,'intent':'recommend'},'recommend',[]
    # Small talk does not erase a trip. A new ambiguous travel request does.
    if PLAN.search(s) or RECOMMEND.search(s) or WEATHER.search(s) or re.search(r'\b(?:visit|travel|instead|where|destination)\b',s):
        return {},None,[]
    if re.fullmatch(r'(?:hi|hey|hello|thanks|thank you|okay|ok|great|nice|good morning|good evening)[! .]*',s): return state,None,[]
    return {},None,[]

def replay(messages):
    state={}
    for m in messages:
        if m.role=='user': state,_,_=advance(state,m.content)
    return state

def draft(state):
    state=clean_state(state)
    return {'destination_id':state['destination_id'],**state['slots']} if state else None
