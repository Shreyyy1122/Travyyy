# Travyy v0.4 verification

- Backend pytest: 5 passed (includes existing app coverage plus new tests for provider requests/fallback, account-isolated memory, saved trips, deterministic itinerary budget, chat handoff and live-data connectors).
- Frontend: TypeScript and Vite production build passed.
- Chromium desktop browser smoke test: registration, Travel DNA onboarding, chat, trip planner prefill, date and budget output, saved chat reload and reset. Live-data card rendering tested using fixtures.
- Chromium 390px mobile planner: responsive layout checked for horizontal overflow.
- External Open-Meteo forecast: live 16-day response obtained.
- Overpass live hotel/transport lookup: external endpoint unavailable in the development environment. Mocked data and unavailable response handling were verified; direct map and booking links remain available.
- Ollama and hosted API: provider requests and failure paths verified using mock responses. No actual model or API key was available to test a generated answer. Configure your own provider in backend/.env, then smoke-test the model on your machine.
- No live booking inventory, exact transport prices or ticket schedules. Planner costs are indicative estimates.
- Existing FastAPI startup-event and testing-library deprecation warnings do not prevent the tests passing.
