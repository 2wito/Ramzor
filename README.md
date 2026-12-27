# Smart Traffic Lights

A small service for creating, naming, viewing and deleting traffic lights, and changing
their state. It has an HTTP API and a minimal web page, and stores its data in a SQLite
file.

- Every light has a unique ID (UUID) created by the server, and starts at `red`.
- Every light has a name of 1 to 50 characters, which can be changed. Names may repeat.
- States change only in this order: `red` → `green` → `yellow` → `red`.
- Unknown colors, malformed IDs and forbidden changes are refused, and nothing is saved.

![The web page, with seven lights in different states](docs/images/ui-light.png)

**Contents:** [Quick start](#quick-start) · [Screenshots](#screenshots) ·
[Tech stack](#tech-stack) · [Architecture](#architecture) · [API](#api) ·
[Protections](#protections) · [How it was built](#how-it-was-built) ·
[What was tested](#what-was-tested) · [What was improved](#what-was-improved) ·
[Known limits](#known-limits)

## Quick start

Requires Python 3.11 or newer.

**Windows (PowerShell)**

```powershell
git clone https://github.com/2wito/Ramzor.git
cd Ramzor
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m uvicorn --factory traffic_service.main:create_app
```

**macOS and Linux**

```bash
git clone https://github.com/2wito/Ramzor.git
cd Ramzor
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m uvicorn --factory traffic_service.main:create_app
```

Then open:

- Web page (Hebrew): <http://127.0.0.1:8000>
- Interactive API documentation: <http://127.0.0.1:8000/docs>

Press `Ctrl+C` to stop. The lights are kept for the next start.

### Settings

Set these environment variables before starting:

| Variable | Default | Meaning |
|---|---|---|
| `TRAFFIC_DB_PATH` | `traffic.db` in the current folder | Database file. Its folder must already exist |
| `TRAFFIC_RATE_LIMIT` | `50` | Requests per second for each client address. `0` turns the limit off |

### Run the tests

```powershell
.venv\Scripts\python -m pytest
```

## Screenshots

Each light has a button for the next allowed color only, and can be renamed or deleted.
Deleting asks for confirmation, because it cannot be undone. The page follows the
system's light or dark theme and fits narrow screens.

<img src="docs/images/ui-dark.png" alt="The web page in dark mode on a narrow screen" width="420">

The API documentation at `/docs` is generated from the code:

![The interactive API documentation](docs/images/api-docs.png)

## Tech stack

| Part | Technology |
|---|---|
| Language | Python 3.11+ |
| HTTP API | FastAPI, running on Uvicorn |
| Validation of input and output | Pydantic |
| Storage | SQLite in WAL mode, through Python's built-in `sqlite3` |
| Web page | Plain HTML, CSS and JavaScript, no libraries and no build step |
| Tests | pytest, with FastAPI's test client |

## Architecture

A **modular monolith** built with **ports and adapters**. One process runs everything,
but each business domain is a separate module, and its rules know nothing about HTTP or
the database.

```mermaid
flowchart LR
    page["Web page"] -->|HTTP| api
    client["API client"] -->|HTTP| api
    subgraph module["modules/traffic_lights"]
        api["adapters/api"] --> service["application<br/>use cases"]
        service --> domain["domain<br/>rules"]
        service --> port["port<br/>TrafficLightRepository"]
        sqlite["adapters/sqlite"] -.->|implements| port
    end
    sqlite --> db[("SQLite")]
```

```
src/traffic_service/
├── main.py                 wires everything together
├── config.py               environment settings
├── shared/                 SQLite connections, write queue, error format, protections
└── modules/traffic_lights/
    ├── domain/             entity, color order and business errors
    ├── application/        use cases and the repository port
    └── adapters/
        ├── api/            FastAPI and Pydantic
        ├── sqlite/         repository implementation
        └── web/            static page that uses the HTTP API
```

- **Dependencies point inward.** `tests/test_architecture.py` fails if the domain or the
  application starts using FastAPI, Pydantic or SQLite.
- **Replace the database:** implement `TrafficLightRepository`, add the class to
  `tests/integration/test_repository_contract.py`, and switch it in `main.py`.
- **Add a domain:** create a sibling folder under `modules/` with the same layers.

## API

| Action | Request | Success | Errors |
|---|---|---|---|
| Create | `POST /traffic-lights` | 201 | 400, 422 |
| List | `GET /traffic-lights?limit=50&offset=0` | 200 | 422 |
| Get one | `GET /traffic-lights/{id}` | 200 | 404, 422 |
| Change state | `PATCH /traffic-lights/{id}/state` | 200 | 400, 404, 409, 422 |
| Rename | `PATCH /traffic-lights/{id}/name` | 200 | 400, 404, 422 |
| Delete | `DELETE /traffic-lights/{id}` | 204 | 404, 422 |

Example, in PowerShell:

```powershell
$url = "http://127.0.0.1:8000/traffic-lights"
$light = Invoke-RestMethod -Method Post $url -ContentType "application/json" -Body '{"name": "Main St."}'
Invoke-RestMethod -Method Patch "$url/$($light.id)/state" -ContentType "application/json" -Body '{"state": "green"}'
Invoke-RestMethod -Method Patch "$url/$($light.id)/name" -ContentType "application/json" -Body '{"name": "Herzl St."}'
(Invoke-RestMethod $url).items
Invoke-RestMethod -Method Delete "$url/$($light.id)"
```

The list comes in pages, in creation order. `limit` is 1 to 100 (50 by default), `offset`
is how many lights to skip, and `total` tells how many exist. If lights are deleted while
you go through the pages, later ones move back, so one may be missed:

```json
{"items": [{"id": "7e8da2c0-…", "name": "Main St.", "state": "red"}], "total": 120}
```

Every error has the same shape:

```json
{"error": {"code": "invalid_state_transition", "message": "Cannot change state from red to yellow"}}
```

| Status | Code | When |
|---|---|---|
| 400 | `bad_request` | The body cannot be read |
| 403 | `foreign_origin` | A browser sent a change from another site |
| 404 | `traffic_light_not_found` | No light has this ID |
| 408 | `request_timeout` | The body took too long to arrive |
| 409 | `invalid_state_transition` | The color order does not allow the change |
| 409 | `concurrent_state_change` | Another request changed the light at the same moment |
| 413 | `body_too_large` | The body is over 16 KB |
| 422 | `invalid_name` | The name is empty, too long or has line breaks |
| 422 | `validation_error` | Unknown color, malformed ID, or a missing or extra field |
| 429 | `rate_limited` | Too many requests from this address |
| 500 | `internal_error` | Unexpected failure. Details go to the log only |
| 503 | `storage_busy` | The write could not start in time. Nothing was saved |

## Protections

**Correct data**

- Colors are checked three times: by Pydantic, by the domain, and by a `CHECK` in the table.
- A change is saved only if the light is still in the state that was read, so two
  simultaneous requests cannot break the color order.
- A client gets a success answer only after its data is committed.
- A database from before lights had names is upgraded at startup, in one transaction.
  Its lights are kept and named by their order.
- SQL always uses parameters, and corrupt rows are reported instead of returned.

**Abuse and overload**

- 50 requests per second for each client address, with bursts of up to 200.
- 16 KB for a request body, which must arrive within 10 seconds.
- A write that cannot start within 2 seconds is dropped, so a locked database does not
  block reads for long.
- Error messages have a limited length and never expose internal details.

**Browser**

- Changes sent from other web sites are refused.
- A content security policy allows only the page's own files, and the page cannot be framed.

## How it was built

The work was planned first, then done in small steps, each one approved before the next:

1. Project skeleton and tools
2. Domain: colors, order and errors
3. Use cases and the repository port, tested against an in-memory implementation
4. SQLite adapter
5. HTTP API and wiring
6. Consistent error handling
7. Architecture tests and documentation

After that came a QA round, the web page, the write queue with load and abuse tests,
pagination, and then names and deletion.

In every step the tests were written first and seen to fail, then the smallest code that
passes them was added, and the whole suite ran again. Performance changes were chosen by
measuring alternatives. The project was built together with Claude Code.

## What was tested

The suite has 211 automated tests:

| Area | Tests | Covers |
|---|---|---|
| `tests/unit` | 66 | All 9 color combinations, names, use cases, settings |
| `tests/integration` | 60 | SQLite, its upgrade, and the write queue. The in-memory and SQLite repositories pass the same contract |
| `tests/api` | 74 | Every operation and error over HTTP, pagination, protections, web page |
| `tests/*.py` | 11 | Import rules between layers, package structure |

Separate checks, run by hand against a real local server and not part of the suite:

- **Hostile input:** SQL injection attempts, broken JSON, huge bodies, unusual IDs, invalid encodings.
- **Concurrency:** 300 parallel creates, 300 parallel changes on one light, and lights
  renamed or deleted at the same moment.
- **Failures:** a locked database, corrupt rows, a missing table, and killing the server
  under load. No acknowledged light was lost.
- **Abuse:** a flood from 48 clients, 40 MB bodies, 300 half-open connections, 200,000 stored lights.
- **Test quality:** the code was broken on purpose in dozens of ways to confirm that the
  tests notice. Each gap found this way led to a better test, or to removing unneeded
  code.
- **Web page:** in a real browser, with an outdated page, a lost connection, and a flood.

## What was improved

Problems found by those checks, and the results on one Windows development machine:

| Problem | Before | After |
|---|---|---|
| 300 parallel creates | 8 failed with 500 | All succeeded |
| 380 creates from 32 clients | 4.5 to 8.7 s | 0.4 to 0.5 s |
| Typical create, single client | 21 to 28 ms | 3 to 4 ms |
| Listing 200,000 lights | 11 MB, 0.9 s | One page: up to 6 KB, about 0.02 s |
| Six 40 MB bodies at once | Memory rose to 255 MB | Refused, memory stayed at 54 MB |
| Error answer for 20,000 extra fields | 889 KB | 256 bytes, and such a body is now refused by size |
| Reading while the database is locked and 60 clients write | Over 6 s | 1 s |

The large gain in writes comes from the **write queue**
([`write_queue.py`](src/traffic_service/shared/write_queue.py)). SQLite allows one writer at
a time and every commit waits for the disk. A single writer thread therefore saves all
waiting writes in one commit, while a failed write is undone without affecting the others.

## Known limits

- **No authentication.** Anyone who can reach the service can change lights. Keep it on
  your own machine until this is added.
- **A distributed attack** from many addresses, or connections that never finish sending
  their headers, must be stopped in front of the service, for example by nginx or a cloud
  provider.
- **Behind a reverse proxy** all clients may share one address, so limit the rate there.
- **One process.** With several server processes the data stays correct, but they compete
  for the database lock and part of the speed is lost.
- **No live updates.** The page shows changes made elsewhere when its window regains focus.
