from app.data import DESTINATIONS, PLACES
import json
from pathlib import Path
Path('data').mkdir(exist_ok=True)
Path('data/destinations.json').write_text(json.dumps(DESTINATIONS,indent=2),encoding='utf-8')
Path('data/places.json').write_text(json.dumps(PLACES,indent=2),encoding='utf-8')
print(f'Exported {len(DESTINATIONS)} destinations and {len(PLACES)} synthetic place records.')
