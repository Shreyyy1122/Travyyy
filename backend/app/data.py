"""Clearly labelled synthetic demo catalogue for the Travyy college-project MVP."""
DESTINATIONS = [
 {"id":"goa","name":"Goa","state":"Goa","tagline":"Beaches, cafés & coastal sunsets","description":"A relaxed coastal escape with lively beach belts, Portuguese-era lanes and waterside viewpoints.","budget":"₹2,500–4,500","days":4,"image":"https://images.unsplash.com/photo-1512343879784-a960bf40e7f2?w=1200","accent":"#e5a45e"},
 {"id":"jaipur","name":"Jaipur","state":"Rajasthan","tagline":"Pink-city heritage & colourful bazaars","description":"Palaces, hilltop forts, craft markets and Rajasthani food in the Pink City.","budget":"₹2,000–3,800","days":3,"image":"https://images.unsplash.com/photo-1599661046827-dacff0c0f09a?w=1200","accent":"#d98b76"},
 {"id":"manali","name":"Manali","state":"Himachal Pradesh","tagline":"Mountain air & pine-scented trails","description":"A Himalayan base for valley walks, cafés, snowy viewpoints and slow mountain days.","budget":"₹3,000–5,500","days":5,"image":"https://images.unsplash.com/photo-1626621341517-bbf3d9990a23?w=1200","accent":"#80a99b"},
 {"id":"udaipur","name":"Udaipur","state":"Rajasthan","tagline":"Lakeside evenings & royal architecture","description":"Romantic lake promenades, old-city havelis, gardens and sunset terraces.","budget":"₹2,400–4,200","days":3,"image":"https://images.unsplash.com/photo-1577083552431-6e5fd01aa342?w=1200","accent":"#d9b56d"},
 {"id":"munnar","name":"Munnar","state":"Kerala","tagline":"Tea gardens & misty green hills","description":"Rolling tea estates, forest viewpoints and cool highland air in Kerala.","budget":"₹2,800–4,800","days":3,"image":"https://images.unsplash.com/photo-1593693397690-362cb9666fc2?w=1200","accent":"#8cae83"},
 {"id":"rishikesh","name":"Rishikesh","state":"Uttarakhand","tagline":"River calm, yoga & adventure","description":"Ganga-side cafés, suspension bridges, forest trails and outdoor activities.","budget":"₹1,800–3,500","days":3,"image":"https://images.unsplash.com/photo-1589307357647-7d5b9f1b4a4b?w=1200","accent":"#79a9a2"},
 {"id":"hampi","name":"Hampi","state":"Karnataka","tagline":"Ancient ruins in a surreal boulder landscape","description":"A UNESCO-listed landscape of temples, stone monuments and dramatic rocky horizons.","budget":"₹1,700–3,200","days":2,"image":"https://images.unsplash.com/photo-1600100397608-f0108ef1e9e8?w=1200","accent":"#c89b72"},
 {"id":"leh","name":"Leh","state":"Ladakh","tagline":"High-altitude roads & stark Himalayan beauty","description":"Monasteries, high passes, stark valleys and a slower acclimatisation-first journey.","budget":"₹4,000–7,000","days":6,"image":"https://images.unsplash.com/photo-1518002054494-3a6f94352e9d?w=1200","accent":"#8da8bd"},
]
# Synthetic sample entries and estimated INR ranges. Not live quotes or verified listings.
PLACES = []
def add(dest, category, rows):
 for i, row in enumerate(rows):
  name, area, price, rating, tags, desc = row
  if isinstance(price, (int, float)): price = (price, price)
  PLACES.append({"id":f"{dest}-{category}-{i+1}","destination_id":dest,"category":category,"name":name,"area":area,"price_min":price[0],"price_max":price[1],"rating":rating,"tags":tags,"description":desc,"demo_data":True})
add("goa","hotel",[("Palm Courtyard Stay","Candolim",(2200,3600),4.3,["pool","couple"],"Demo boutique stay with pool access."),("Fontainhas House","Panaji",(1800,2900),4.1,["heritage","city"],"Demo heritage-style guesthouse."),("Coastline Nest","Morjim",(2800,4500),4.5,["beach","family"],"Demo coastal stay near the beach.")])
add("jaipur","hotel",[("Rose Courtyard Inn","Bani Park",(1700,2800),4.2,["budget","pool"],"Demo courtyard hotel."),("Amber View Residency","Amer Road",(2300,3900),4.4,["view","family"],"Demo stay with fort-side views."),("Old City Haveli","Pink City",(2600,4200),4.5,["heritage","couple"],"Demo haveli-inspired accommodation.")])
add("manali","hotel",[("Cedar Ridge Lodge","Old Manali",(2600,4300),4.4,["mountain","couple"],"Demo lodge with valley-facing rooms."),("Riverbend Rooms","Aleo",(1800,3000),4.1,["budget","river"],"Demo guesthouse near the river."),("Pine View Retreat","Naggar Road",(3200,5200),4.6,["quiet","family"],"Demo retreat among pine slopes.")])
for d in ["udaipur","munnar","rishikesh","hampi","leh"]:
 add(d,"hotel",[(f"{d.title()} Sample Stay {i}","Central area",(1600+i*500,2800+i*600),4.0+i*.2,["demo","stay"],"Synthetic sample accommodation; confirm real availability separately.") for i in range(1,4)])


# v0.5: source-backed records override the old attraction list.
# Historical saved trips retain their original snapshots.
import json as _json
from pathlib import Path as _Path
KNOWLEDGE = _json.loads((_Path(__file__).resolve().parents[1] / 'data' / 'travel_knowledge.json').read_text(encoding='utf-8'))
PLACES = KNOWLEDGE + [p for p in PLACES if p['category'] != 'attraction']
