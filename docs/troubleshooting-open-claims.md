# Troubleshooting: empty open-claims queue and MCP 401

## Important: `/mcp` is not a browser page
`http://localhost:8001/mcp` is an authenticated MCP protocol endpoint. Opening it directly in a browser sends no bearer token, so `401 Unauthorized` is expected. Do not remove authentication to make the browser URL display content.

Use the frontend (`http://localhost:5173`) or API (`http://localhost:8000/claims`) to view claims. The API connects to MCP using `MCP_READ_TOKEN`.

## Verify services
From the project root (the folder containing `docker-compose.yml`):

```bash
docker compose ps
docker compose logs --tail=100 claims-mcp
docker compose logs --tail=100 api
```

Check the public health endpoints:

```bash
curl http://localhost:8001/health
curl http://localhost:8000/health
curl http://localhost:8000/claims
```

`/claims` should return a JSON array of claim summaries. The supplied seed data contains 60 claims with status `open`.

## Check `.env`
Create `.env` from `.env.example` if it does not exist. Keep these values identical to the service environment:

```dotenv
MCP_READ_TOKEN=claims-read-dev
MCP_WRITE_TOKEN=claims-write-dev
DATA_DIR=./data
MCP_URL=http://claims-mcp:8001/mcp
```

Do not add a trailing quote or spaces to token values. After changing `.env`, recreate the services:

```bash
docker compose down
docker compose up --build -d
```

## Check data files
Confirm these files exist relative to the compose project root:

- `data/claims.json`
- `data/policies.json`
- `data/claim_history.json`
- `data/policy_wordings/`

If they are missing or empty, run:

```bash
python generate_claims_data.py --seed 42 --claims 60 --out data
docker compose up --build -d
```

## If API `/claims` returns 503 or 401
Inspect `docker compose logs api claims-mcp`. A 401 between API and MCP usually means `MCP_READ_TOKEN` differs between the API and MCP containers, or the MCP service was not recreated after `.env` changed. Do not expose tokens in screenshots or logs.

## Expected access pattern
- Browser: `http://localhost:5173`
- API: `http://localhost:8000/claims`
- MCP protocol: `http://localhost:8001/mcp` (authenticated MCP client only)
- MCP health: `http://localhost:8001/health` (no token required)

## TaskGroup transport error (patched build)

The MCP server uses pure ASGI authentication middleware. This is intentional: MCP Streamable HTTP uses streaming responses, and Starlette `BaseHTTPMiddleware` can interfere with request-body replay and streaming task groups.

After extracting this patched build, rebuild both services:

```bash
docker compose down
docker compose build --no-cache claims-mcp api
docker compose up -d
```

Then check:

```bash
curl http://localhost:8001/health
curl http://localhost:8000/claims
```

Do not test `/mcp` with a normal browser GET. The 401 response is expected without an MCP bearer token.
