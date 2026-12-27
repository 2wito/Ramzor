# Smart Traffic Lights

A small service for creating traffic lights, viewing them and changing their state.
Data is stored in a SQLite file.

States change only in this order: `red` → `green` → `yellow` → `red`.
Every new light starts at `red` with a unique UUID created by the server.

## Setup

Requires Python 3.11 or newer. The commands are for PowerShell on Windows.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## Run

```powershell
.venv\Scripts\python -m uvicorn --factory traffic_service.main:create_app
```

- Web page (Hebrew): <http://127.0.0.1:8000>
- Interactive API documentation: <http://127.0.0.1:8000/docs>

The database is created at `traffic.db` in the current folder. To use another file, set
`TRAFFIC_DB_PATH` before starting. Its folder must already exist.

```powershell
$env:TRAFFIC_DB_PATH = "C:\data\lights.db"
```

## API

| Action | Request | Success | Errors |
|---|---|---|---|
| Create | `POST /traffic-lights` | 201 | |
| List all | `GET /traffic-lights` | 200 | |
| Get one | `GET /traffic-lights/{id}` | 200 | 404, 422 |
| Change state | `PATCH /traffic-lights/{id}/state` | 200 | 400, 404, 409, 422 |

Any request can also return 429 (too many requests), 500 (storage failure) or, for
writes, 503 (storage busy, nothing was saved).

Limits:

- 50 requests per second for each client address, with bursts of up to 200. Change it
  with `TRAFFIC_RATE_LIMIT`; `0` turns it off. Behind a reverse proxy all clients may
  share one address, so limit there instead.
- 16 KB for a request body, which must arrive within 10 seconds.
- Browsers may send changes only from the service's own page.

```powershell
$url = "http://127.0.0.1:8000/traffic-lights"
$light = Invoke-RestMethod -Method Post $url
Invoke-RestMethod -Method Patch "$url/$($light.id)/state" -ContentType "application/json" -Body '{"state": "green"}'
Invoke-RestMethod $url
```

Every error has the same shape:

```json
{"error": {"code": "invalid_state_transition", "message": "Cannot change state from red to yellow"}}
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

## Structure

A modular monolith using ports and adapters. Dependencies point inward, and
`tests/test_architecture.py` enforces it.

```
src/traffic_service/
├── main.py                 wires everything together
├── config.py               environment settings
├── shared/                 SQLite connections, write queue, error format, abuse protection
└── modules/traffic_lights/
    ├── domain/             entity, color order and business errors
    ├── application/        use cases and the repository port
    └── adapters/
        ├── api/            FastAPI and Pydantic
        ├── sqlite/         repository implementation
        └── web/            static page that uses the HTTP API
```

- **Replace the database:** implement `TrafficLightRepository`, add the class to
  `tests/integration/test_repository_contract.py`, and switch it in `main.py`.
- **Add a domain:** create a sibling folder under `modules/` with the same layers.
