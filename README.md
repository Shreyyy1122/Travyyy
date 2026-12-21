# Travyy — Your journey, your way

**Version 0.4 — AI Travel Intelligence** | React + TypeScript + Vite, FastAPI, SQLite.

## What's included

- Responsive, photographic destination discovery, favourites and a redesigned travel planning workspace.
- Six-step **Travel DNA** questionnaire on first login: companions, interests, pace, budget style, transport and accommodation. Returning users can edit it.
- Chat with configurable local Ollama or hosted OpenAI-compatible models. The no-key catalogue fallback works immediately. AI answers identify the provider actually used.
- Travel DNA and recent saved trips in the AI context; authenticated conversation history persists across reloads. New chat clears your account's conversation history.
- Dynamic itinerary for the eight supported Indian destinations: group size, date, budget, interests, selected transport and accommodation. Estimated accommodation, food, local transport, activities and contingency; warnings for insufficient budgets and separate intercity travel costs. Chat can hand off the detected destination, days, budget and party size to the planner.
- Real Open-Meteo forecasts, embedded OpenStreetMap, hotel and transit hub lookups via Overpass, map directions and booking links. Weather covers up to 16 days; dates outside the forecast are not predicted. Live hotel prices, vacancies, rail/flight/bus schedules and ticket booking are not included.
- Saved trip history and reopening of previous itineraries.

Destination and attraction catalogue data and planner costs are illustrative, not current quotes. Destination card images are AI-generated location-inspired visuals; the hero retains the prior source's photo URL. No reservations are made.

## Run locally — Windows PowerShell

Extract the ZIP completely. Open its **travyy** folder in VS Code. Both `backend` and `frontend` must be visible. Use two separate terminal tabs. Python 3.11 or 3.12 and Node.js 20+ recommended.

### Terminal 1 — backend

From the extracted `travyy` folder:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Only copy the .env example on initial setup. If activation is blocked, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first. If Python 3.14 causes venv problems, use an installed Python 3.12 with `py -3.12 -m venv .venv`. If OneDrive interferes with venv creation, move the extracted project to a normal local directory outside OneDrive.

### Terminal 2 — frontend

From the extracted `travyy` folder:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Backend API docs: http://127.0.0.1:8000/docs.

To change the API URL, set `VITE_API_URL=http://127.0.0.1:8000` in `frontend/.env`. If using a port other than 5173, update `TRAVYY_CORS_ORIGINS` in backend/.env to explicitly allow your frontend's origin.

## Configure the AI provider

No key required for the default catalogue mode.

### Option A — Ollama (local)

Install Ollama on your machine, then download the model:

```powershell
ollama pull qwen2.5:7b
```

If the Ollama service isn't running, start it with `ollama serve` in a separate terminal. Edit **backend/.env**:

```dotenv
TRAVYY_AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434/v1
OLLAMA_MODEL=qwen2.5:7b
```

Restart the backend. Sign in and open AI Guide. Model performance depends on available memory and hardware.

### Option B — hosted OpenAI-compatible API

Edit **backend/.env**:

```dotenv
TRAVYY_AI_PROVIDER=openai
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your-own-api-key
```

Replace the key and model with one supported by your provider; restart the backend. Hosted models may incur charges. Never put a key into frontend code or commit .env. Hosted AI receives travel preferences, recent trip summaries and chat messages; local mode is available if you prefer not to send that data to a hosted model.

## Existing accounts and data

Back up the previous `backend/travyy.db` before running the new version, and copy that backup into the new backend folder. The app creates any new tables and adds itinerary detail storage without deleting old users or trips. No existing runtime database, dependencies, venv, or secret .env files are included in the ZIP. Fresh runs initialize a clean database.

## Verification

```powershell
cd backend
python -m pip install pytest
python -m pytest -q
```

```powershell
cd frontend
npm run build
```

See TESTING.md for test coverage and live-service limitations.

## APIs

- `GET /api/health`, `GET /api/destinations`, `GET /api/places`
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/travel-dna`, `PUT /api/travel-dna`
- `GET /api/ai/status`, `POST /api/chat`, `GET /api/chat/history`, `DELETE /api/chat/history`
- `POST /api/plan`, `GET /api/trips`, `GET /api/trips/{trip_id}`
- `GET /api/live/{destination}/weather`, `GET /api/live/{destination}/map`, `GET /api/live/{destination}/nearby?category=hotels|transport`

Account-specific endpoints require a Bearer token. Guest chat uses catalogue mode only. Model responses currently use normal request/response rather than token streaming.

## Data and provider references

- https://open-meteo.com/en/docs
- https://www.openstreetmap.org/copyright
- https://wiki.openstreetmap.org/wiki/Overpass_API
- https://docs.ollama.com/api/openai-compatibility
- https://platform.openai.com/docs/api-reference/chat

Public services may throttle or be unavailable. The UI states when data is unavailable and offers external links. An alternative Overpass endpoint can be supplied with OVERPASS_URL.

## Production notes

Local college-project MVP, not a production booking service. Use a strong random JWT_SECRET, HTTPS, restrictive CORS, rate limiting and authentication/security review before deployment. Review data retention and hosted provider consent. Replace demo cost assumptions and sample attractions with verified data for commercial use.
