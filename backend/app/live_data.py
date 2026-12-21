"""Bounded, cached external data connectors; never fabricate results on failure."""
import math, os, time
from datetime import datetime, timezone
from threading import Lock
from urllib.parse import urlencode
import httpx

# Representative city/region centres, not exact user locations.
CENTRES = {'goa':(15.4989,73.8278), 'jaipur':(26.9124,75.7873),
           'manali':(32.2432,77.1892), 'udaipur':(24.5854,73.7125),
           'munnar':(10.0889,77.0595), 'rishikesh':(30.0869,78.2676),
           'hampi':(15.3350,76.4600), 'leh':(34.1526,77.5771)}
_cache = {}
_lock = Lock()
def cached(key, ttl, fetch):
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < (30 if hit[1].get("status")=="unavailable" else ttl):
            return hit[1]
    result = fetch()
    with _lock:
        # bounded cache: successful data or short failure retry backoff
        if len(_cache) >= 128: _cache.pop(next(iter(_cache)))
        _cache[key] = (time.monotonic(), result)
    return result

def now(): return datetime.now(timezone.utc).isoformat()
def weather_label(code):
    if code is None: return 'Unknown'
    if code == 0: return 'Clear'
    if code in (1,2,3): return 'Cloudy'
    if code in (45,48): return 'Fog'
    if 51 <= code <= 67 or 80 <= code <= 82: return 'Rain'
    if 71 <= code <= 77 or 85 <= code <= 86: return 'Snow'
    if code >= 95: return 'Thunderstorms'
    return 'Variable'

def weather(dest):
    lat, lon = CENTRES[dest]
    def fetch():
        try:
            response = httpx.get('https://api.open-meteo.com/v1/forecast',
              params={'latitude':lat,'longitude':lon,'timezone':'Asia/Kolkata','forecast_days':16,
                      'daily':'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max'},
              timeout=8.0)
            response.raise_for_status()
            d = response.json()['daily']
            entries = [{'date':dt,'high':d['temperature_2m_max'][i],'low':d['temperature_2m_min'][i],
                        'rain_probability':d['precipitation_probability_max'][i],
                        'condition':weather_label(d['weather_code'][i])} for i,dt in enumerate(d['time'])]
            if not entries: raise ValueError('Empty forecast')
            return {'status':'live','source':'Open-Meteo','fetched_at':now(),'days':entries}
        except (httpx.HTTPError, ImportError, ValueError, KeyError, IndexError, TypeError):
            return {'status':'unavailable','source':'Open-Meteo','days':[],
                    'notice':'Forecast unavailable. Try again later; no estimates have been substituted.'}
    return cached(('weather',dest),300,fetch)

def map_info(dest):
    lat,lon = CENTRES[dest]
    bbox = f'{lon-.12},{lat-.075},{lon+.12},{lat+.075}'
    return {'lat':lat,'lon':lon,'source':'OpenStreetMap',
       'url':f'https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=12/{lat}/{lon}',
       'embed_url':'https://www.openstreetmap.org/export/embed.html?'+urlencode({'bbox':bbox,'layer':'mapnik','marker':f'{lat},{lon}'})}

def nearby(dest, category):
    lat,lon = CENTRES[dest]
    filters = {'hotels':['["tourism"~"^(hotel|hostel|guest_house|resort|motel)$"]'],
               'transport':['["railway"="station"]','["amenity"="bus_station"]','["aeroway"="aerodrome"]']}
    radius = 12000 if category=='hotels' else 55000
    def fetch():
        try:
            query='[out:json][timeout:12];('+''.join(f'nwr(around:{radius},{lat},{lon}){f}["name"];' for f in filters[category])+');out center 100;'
            response=httpx.post(os.getenv('OVERPASS_URL','https://overpass-api.de/api/interpreter'),
                                data={'data':query},timeout=18.0,headers={'User-Agent':'Travyy college travel planner/0.4'})
            response.raise_for_status()
            result=[]; seen=set()
            for item in response.json()['elements']:
                tags=item.get('tags',{}); name=tags.get('name:en') or tags.get('name')
                centre=item.get('center',item); y=centre.get('lat'); x=centre.get('lon')
                if not name or y is None or x is None or name.casefold() in seen: continue
                seen.add(name.casefold())
                kind=tags.get('tourism') or tags.get('railway') or tags.get('amenity') or tags.get('aeroway') or 'place'
                km=round(111*math.hypot(y-lat,(x-lon)*math.cos(math.radians(lat))),1)
                result.append({'name':name,'type':kind,'lat':y,'lon':x,'distance_km':km,
                    'map_url':f'https://www.openstreetmap.org/{item["type"]}/{item["id"]}'})
            result.sort(key=lambda item:item['distance_km'])
            return {'status':'live','source':'OpenStreetMap contributors (Overpass)','fetched_at':now(),'items':result[:12],
                    'notice':'Mapped places near the destination centre. Distances are approximate straight-line distances, not travel times. Availability, schedules and fares are not supplied.'}
        except (httpx.HTTPError, ImportError, ValueError, KeyError, TypeError, AttributeError):
            return {'status':'unavailable','source':'OpenStreetMap contributors (Overpass)','items':[],
                    'notice':'Live lookup unavailable. Use the map or booking links to check independently.'}
    return cached(('nearby',dest,category),600,fetch)
