"""Account preferences and catalogue-backed chat. No LLM or external provider required."""
from typing import Literal
from pydantic import BaseModel, Field
from .data import DESTINATIONS, PLACES

Interest = Literal['beach','heritage','nature','food','adventure','wellness']
class TravelDNA(BaseModel):
    companions: Literal['solo','couple','friends','family']
    interests: list[Interest] = Field(min_length=1, max_length=6)
    pace: Literal['relaxed','balanced','packed']
    budget_style: Literal['budget','comfort','premium']
    transport: Literal['road','train','flight','flexible']
    stay: Literal['hostel','boutique','resort','flexible']

class ChatMessage(BaseModel):
    role: Literal['user','assistant']
    content: str = Field(min_length=1, max_length=3000)

class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)

MATCHES = {
    'beach':['goa'], 'heritage':['jaipur','udaipur','hampi'],
    'nature':['munnar','manali','leh','rishikesh'], 'food':['jaipur','goa'],
    'adventure':['manali','rishikesh','leh'], 'wellness':['rishikesh','munnar']
}

class CatalogueChatProvider:
    """Replace this provider with a server-side Ollama/API implementation later."""
    def reply(self, messages: list[ChatMessage], dna: TravelDNA | None):
        current = messages[-1].content.lower()
        text = ' '.join(m.content.lower() for m in messages[-8:] if m.role == 'user')
        dest = next((d for d in DESTINATIONS if d['name'].lower() in current), None)
        if not dest and any(w in current for w in ('itinerary','plan','cost','budget','days','see','visit','there','trip')):
            dest = next((d for d in DESTINATIONS if d['name'].lower() in text), None)
        if dest:
            places = [p for p in PLACES if p['destination_id']==dest['id'] and p['category']=='attraction']
            if dna:
                places.sort(key=lambda p: len(set(p['tags']) & set(dna.interests)), reverse=True)
            spots = ', '.join(p['name'] for p in places[:3])
            style = f" Your Travel DNA suggests a {dna.pace} pace." if dna else ''
            return {'reply': f"{dest['name']} is a great starting point. {dest['description']} Consider {spots}. The illustrative budget guide suggests {dest['days']} days and {dest['budget']} per person per day.{style}\n\nOpen the trip builder to customize dates, group size and total budget. Attraction names are source-backed; expenses are estimates and current fees and opening hours need checking.", 'destination_id': dest['id'], 'mode':'catalogue_demo'}
        tags = [key for key in MATCHES if key in current]
        if any(w in current for w in ('mountain','himalaya','trek','green','hill')): tags.append('nature')
        if 'coast' in current or 'sea' in current: tags.append('beach')
        if any(w in current for w in ('culture','history','palace')): tags.append('heritage')
        if tags or dna or any(w in current for w in ('recommend','suggest','where','budget','weekend','destination','trip','india')):
            if not tags and dna: tags = dna.interests
            scores = {d['id']: sum(d['id'] in MATCHES[t] for t in tags) for d in DESTINATIONS}
            shortlist = sorted(DESTINATIONS, key=lambda d: scores[d['id']], reverse=True)[:3]
            intro = 'Based on your interests, start with these destinations:' if tags else 'Here are three places to explore in the Travyy demo catalogue:'
            lines = '\n'.join(f"• {d['name']} — {d['tagline']} ({d['days']} days)" for d in shortlist)
            return {'reply': f"{intro}\n\n{lines}\n\nWhich one catches your eye? Choose a destination, then set your total budget and trip length in the planner.", 'destination_id': shortlist[0]['id'], 'mode':'catalogue_demo'}
        return {'reply': "I can help you explore the eight sample destinations in Travyy, suggest places based on your Travel DNA, and open the trip planner. Try asking “Plan Goa for 3 days” or “Suggest a mountain escape.” Sign in to use configured AI and the trip planner. No bookings are made.", 'destination_id': None, 'mode':'catalogue_demo'}

chat_provider = CatalogueChatProvider()
