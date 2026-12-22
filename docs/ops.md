# Operations
1. Copy `.env.example` to `.env`; set `OPENAI_API_KEY`.
2. Generate data: `python generate_claims_data.py --seed 42 --claims 60 --out data`.
3. Start: `docker compose up --build`.
4. API docs: `http://localhost:8000/docs`; UI: `http://localhost:5173`.
5. Tests: `pytest -q`.
6. Outbox records are under `data/outbox`. Checkpoint DB is a Docker volume.
7. Stop: `docker compose down`; reset demo state with `docker compose down -v` and remove `data/outbox/*.jsonl`.

No production payment, email, OCR, or cloud deployment is included. Rotate demo tokens before any shared environment.
