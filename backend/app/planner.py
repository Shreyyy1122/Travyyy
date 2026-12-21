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
    spots=[dict(p) for p in PLACES if p['destination_id']==dest['id'] and p['category']=='attraction' and (retrieved_ids is None or p['id'] in retrieved_ids)]
    desired=set().union(*(TAG_MAP.get(i,{i}) for i in interests))
    rank={id:i for i,id in enumerate(retrieved_ids or [])}
    spots.sort(key=lambda p:(-len(set(p['tags'])&desired),rank.get(p['id'],999),p['price_max'],p['id']))
    max_stops={'relaxed':1,'balanced':2,'packed':3}[pace]
    # Preserve unique stops and choose affordable activities first when funds are tight.
    itinerary=[]; activities=0
    for i in range(x.days):
        chosen=[]
        if dest['id']=='leh' and i==0:
            title='Arrival and rest'
        else:
            title='Explore at your pace'
            for _ in range(max_stops):
                eligible=[p for p in spots if base_cost+activities+p['price_max']*x.travellers+round((base_cost+activities+p['price_max']*x.travellers)*.1)<=x.budget]
                if chosen:
                    eligible=[p for p in eligible if distance(chosen[-1],p)<=12 and sum(distance(a,b) for a,b in zip(chosen,chosen[1:]))+distance(chosen[-1],p)<=18]
                if not eligible: break
                # Prefer same-area stops if possible to avoid unnecessary transfers.
                candidate=min(eligible,key=lambda p:(distance(chosen[-1],p),-len(set(p['tags'])&desired),p['id'])) if chosen else eligible[0]
                spots.remove(candidate)
                cost=candidate['price_max']*x.travellers
                activities+=cost
                chosen.append({**candidate,'group_estimate':cost,'leg_km':round(distance(chosen[-1],candidate),1) if chosen else None})
            if not chosen: title='Flexible day / rest'
            elif i==0: title='Arrival & first impressions'
        itinerary.append({'day':i+1,'date':str(x.start_date+timedelta(days=i)) if x.start_date else None,'title':title,'stops':chosen,'route_km_estimate':round(sum(distance(a,b) for a,b in zip(chosen,chosen[1:])),1)})
    contingency=round((base_cost+activities)*.1)
    costs={'Accommodation':accommodation,'Food':meals,'Local transport':local_transport,'Activities':activities,'Contingency':contingency}
    total=sum(costs.values()); warnings=[]
    if total>x.budget: warnings.append(f'Indicative local cost exceeds your budget by ₹{total-x.budget:,}. Consider fewer days, a lower-cost stay, or a higher budget.')
    if any(not day['stops'] for day in itinerary): warnings.append('Some days are open for rest or additional activities because the catalogue and available activity budget are limited.')
    warnings.append('Most entry fees and opening hours are unknown; reconfirm any published figures. Activity reserves are estimates, not ticket prices. Route distances are approximate straight-line distances between stops, not road distances or times.')
    warnings.append('Intercity flights, trains, fuel/tolls to the destination, taxes and live hotel prices are excluded. Check these separately before booking.')
    if dest['id']=='leh': warnings.append('Leh is high altitude; allow acclimatisation time and confirm conditions with local travel professionals.')
    return {'destination':dest,'days':x.days,'budget':x.budget,'travellers':x.travellers,'pace':pace,'interests':interests,
      'transport':transport,'stay':stay,'budget_style':style,'origin':x.origin,'start_date':str(x.start_date) if x.start_date else None,
      'itinerary':itinerary,'budget_summary':{'breakdown':costs,'estimated_total':total,'remaining':x.budget-total,'over_budget':total>x.budget,
      'scope':'Illustrative local cost for all travellers; intercity travel excluded.',
      'assumptions':f'{stay_assumption} stay · {x.days-1} nights · {x.travellers} travellers · {rooms} rooms if sharing or individual hostel beds'},
      'warnings':warnings,'demo_data':False,'notice':'Source-backed attractions, approximate geographic grouping and estimated costs. Check source links for current fees, hours, routes and availability.'}
