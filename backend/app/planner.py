"""Deterministic itinerary and transparent indicative cost calculation."""
from datetime import date, timedelta
from math import ceil, radians, sin, cos, asin, sqrt
from typing import Literal
from pydantic import BaseModel, Field
from .data import DESTINATIONS, PLACES

class Plan(BaseModel):
    destination: str
    days: int = Field(3,ge=1,le=14)
    budget: int = Field(15000,ge=1,le=100000000)
    travellers: int = Field(2,ge=1,le=20)
    pace: Literal['relaxed','balanced','packed'] | None = None
    interests: list[str] | None = Field(None,max_length=12)
    exclude_restaurants: bool = True
    start_date: date | None = None
    origin: str = Field('',max_length=100)
    transport: Literal['road','train','flight','flexible'] | None = None
    stay: Literal['hostel','boutique','resort','flexible'] | None = None
    budget_style: Literal['budget','comfort','premium'] | None = None

# Illustrative assumptions, not market quotes.
ROOM={'hostel':900,'boutique':2200,'resort':4500}
FOOD={'budget':450,'comfort':750,'premium':1300}
CONTEXT={'goa':1.1,'jaipur':1.0,'manali':1.12,'udaipur':1.03,'munnar':1.05,'rishikesh':.9,'hampi':.86,'leh':1.25}
TAG_MAP={'beach':{'beach','sunset','relax','quiet'},'heritage':{'heritage','fort','temple','architecture','history','museum','culture','palace','monastery'},
         'nature':{'nature','forest','wildlife','waterfall','mountain','viewpoint','scenic','lake','river','sunrise'},
         'adventure':{'trek','adventure','waterfall','mountain','rafting'},'food':{'food','café','shopping'},'wellness':{'wellness','relax','quiet','yoga','ashram'}}
def distance(a,b):
    """Approximate great-circle km; not a driving distance."""
    lat1,lat2=radians(a['lat']),radians(b['lat'])
    dlat=lat2-lat1; dlon=radians(b['lon']-a['lon'])
    return 6371*2*asin(min(1,sqrt(sin(dlat/2)**2+cos(lat1)*cos(lat2)*sin(dlon/2)**2)))

def build_plan(x:Plan,dna=None,retrieved_ids=None):
    dest=next((d for d in DESTINATIONS if d['id']==x.destination.lower() or d['name'].lower()==x.destination.lower()),None)
    if not dest: raise ValueError('Destination not in catalogue')
    pace=x.pace or (dna.pace if dna else 'balanced')
    interests=x.interests if x.interests is not None else (dna.interests if dna else [])
    style=x.budget_style or (dna.budget_style if dna else 'budget')
    transport=x.transport or (dna.transport if dna else 'flexible')
    stay=x.stay or (dna.stay if dna else 'flexible')
    stay_assumption=stay if stay!='flexible' else {'budget':'hostel','comfort':'boutique','premium':'resort'}[style]
    factor=CONTEXT[dest['id']]
    rooms=ceil(x.travellers/2)
    # hostel assumption per bed; other stays per two-person room.
    accommodation=round(ROOM[stay_assumption]*factor*max(0,x.days-1)*(x.travellers if stay_assumption=='hostel' else rooms))
    meals=round(FOOD[style]*factor*x.days*x.travellers)
    local_transport=round((320 if transport=='road' else 240)*factor*x.days*x.travellers)
    contingency=round((accommodation+meals+local_transport)*.1)
    base_cost=accommodation+meals+local_transport
    spots=[dict(p) for p in PLACES if p['destination_id']==dest['id'] and p['category']=='attraction' and p.get('planner_eligible',True) and (retrieved_ids is None or p['id'] in retrieved_ids)]
    desired=set().union(*(TAG_MAP.get(i,{i}) for i in interests))
    rank={id:i for i,id in enumerate(retrieved_ids or [])}
    spots.sort(key=lambda p:(-len(set(p['tags'])&desired),rank.get(p['id'],999),p['price_max'],p['id']))
    max_stops={'relaxed':1,'balanced':2,'packed':3}[pace]
    # Reserve one attraction for each feasible day BEFORE filling optional slots.
    # Costs are group activity reserves; all affordability checks include contingency.
    day_stops=[[] for _ in range(x.days)]
    visit_days=[i for i in range(x.days) if not (dest['id']=='leh' and i==0)]
    # First 48 hours in Leh: arrival rest, then only gentle local choices.
    leh_local={'leh-main-market','leh-soma','leh-chamba','leh-hall-fame'}
    def day_eligible(p,i):
        return dest['id']!='leh' or i!=1 or p['id'] in leh_local
    activities=0
    def cost(p): return p['price_max']*x.travellers
    def affordable(extra): 
        subtotal=base_cost+activities+extra
        return subtotal+round(subtotal*.1)<=x.budget
    def add(day,p):
        nonlocal activities
        stops=day_stops[day]
        charge=cost(p); activities+=charge
        stops.append({**p,'group_estimate':charge,'leg_km':round(distance(stops[-1],p),1) if stops else None})
        spots.remove(p)
    last_anchor=None
    for j,i in enumerate(visit_days):
        eligible=[p for p in spots if day_eligible(p,i) and affordable(cost(p))]
        if not eligible: continue
        # Maximise the number of remaining days we can cover, then prefer the
        # existing interest/RAG order. For Goa, avoid switching coasts unnecessarily.
        later=len(visit_days)-j-1
        def future_coverage(p):
            cheapest=sorted(cost(q) for q in spots if q['id']!=p['id'])[:later]
            extra=cost(p); count=0
            for c in cheapest:
                if not affordable(extra+c): break
                extra+=c; count+=1
            return count
        def anchor_key(p):
            zone_penalty=(distance(last_anchor,p)>18) if dest['id']=='goa' and last_anchor else False
            # Rank is decisive among geographically reasonable options.
            return (-future_coverage(p),zone_penalty,-len(set(p['tags'])&desired),rank.get(p['id'],999),cost(p),p['id'])
        candidate=min(eligible,key=anchor_key)
        add(i,candidate);last_anchor=candidate
    # Only after basic day coverage, fill nearby optional stops.
    pending_extras=sum(max(0,max_stops-len(day_stops[i])) for i in visit_days if day_stops[i])
    for i in visit_days:
        chosen=day_stops[i]
        if not chosen: continue
        while len(chosen)<max_stops:
            route=sum(distance(a,b) for a,b in zip(chosen,chosen[1:]))
            eligible=[p for p in spots if day_eligible(p,i) and affordable(cost(p)) and distance(chosen[-1],p)<=12 and route+distance(chosen[-1],p)<=18]
            if not eligible: break
            tight=not affordable(100*x.travellers*max(1,pending_extras))
            candidate=min(eligible,key=lambda p:((cost(p)>0 if tight else False),distance(chosen[-1],p),-len(set(p['tags'])&desired),rank.get(p['id'],999),cost(p),p['id']))
            add(i,candidate); pending_extras-=1
    itinerary=[]
    for i,chosen in enumerate(day_stops):
        if dest['id']=='leh' and i==0: title='Arrival and rest'
        elif dest['id']=='leh' and i==1: title='Acclimatisation / gentle local sightseeing'
        elif not chosen: title='Flexible day / rest'
        elif i==0: title='Arrival & first impressions'
        else: title='Explore at your pace'
        itinerary.append({'day':i+1,'date':str(x.start_date+timedelta(days=i)) if x.start_date else None,'title':title,'stops':chosen,'route_km_estimate':round(sum(distance(a,b) for a,b in zip(chosen,chosen[1:])),1)})
    contingency=round((base_cost+activities)*.1)
    costs={'Accommodation':accommodation,'Food':meals,'Local transport':local_transport,'Activities':activities,'Contingency':contingency}
    total=sum(costs.values()); warnings=[]
    if total>x.budget: warnings.append(f'Indicative local cost exceeds your budget by ₹{total-x.budget:,}. Consider fewer days, a lower-cost stay, or a higher budget.')
    empty=[d['day'] for i,d in enumerate(itinerary) if not d['stops'] and i in visit_days]
    if empty:
        reason='there are not enough affordable remaining attraction records' if spots else 'the unique attraction pool is exhausted'
        warnings.append(f"Days {', '.join(map(str,empty))} remain unscheduled because {reason}. Adjust duration, budget or preferences. No extra stops are fabricated.")
    warnings.append('Entry fees may be unknown, officially documented or reported by independent sources; reconfirm them and opening hours. Zero reserves apply only to documented/reported basic free visits; paid extras are excluded. Other activity reserves are estimates, not ticket prices. Route distances are approximate straight-line distances between stops, not road distances or times.')
    warnings.append('Intercity flights, trains, fuel/tolls to the destination, taxes and live hotel prices are excluded. Check these separately before booking.')
    if dest['id']=='goa': warnings.append('Dudhsagar Falls is listed for discovery but excluded from automatic itineraries until authorized access, seasonal conditions and full excursion costs are confirmed.')
    if dest['id']=='leh': warnings.append('District Leh advises at least 48 hours of acclimatisation before higher-altitude excursions. Day 1 is rest and day 2 offers optional gentle local visits only. Confirm your suitability and conditions locally: https://leh.nic.in/48-hours-acclimatization-for-tourists-arriving-in-leh/')
    if dest['id']!='goa': warnings.append('Outlying sights may need dedicated transfers beyond the local transport allowance. Confirm road access, opening hours, travel time and actual costs; discovery-only excursions are excluded from automatic planning.')
    return {'destination':dest,'days':x.days,'budget':x.budget,'travellers':x.travellers,'pace':pace,'interests':interests,
      'transport':transport,'stay':stay,'budget_style':style,'origin':x.origin,'start_date':str(x.start_date) if x.start_date else None,
      'itinerary':itinerary,'budget_summary':{'breakdown':costs,'estimated_total':total,'remaining':x.budget-total,'over_budget':total>x.budget,
      'scope':'Illustrative local cost for all travellers; intercity travel excluded.',
      'assumptions':f'{stay_assumption} stay · {x.days-1} nights · {x.travellers} travellers · {rooms} rooms if sharing or individual hostel beds'},
      'warnings':warnings,'demo_data':False,'notice':'Source-backed attractions, approximate geographic grouping and estimated costs. Check source links for current fees, hours, routes and availability.'}
