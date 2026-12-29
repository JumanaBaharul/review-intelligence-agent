# ReviewLens AI

Find recurring praise and complaints, inspect the exact review clauses and export a two-sheet management report. Assignment 3 runs independently with PostgreSQL, a Python API and a React interface. The demo includes 19 synthetic reviews across five industries. Seven have archived Groq results and 12 use hand-written examples with no confidence scores.

[Demo guide](docs/DEMO.md) · [Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [API snapshot](docs/openapi.json) · [Contract](docs/INTEGRATION_CONTRACT.md)

![ReviewLens evidence view](docs/screens/evidence.png)

## Assignment 3 coverage

A store manager can trace a recurring complaint back to individual clauses. ReviewLens applies an industry and brand taxonomy, identifies explicit and implicit mentions, and separates overall sentiment from each attribute's sentiment. It records confidence when available and keeps unmentioned attributes separate. The Excel report joins review summaries to attribute rows by review ID.

**Try it offline.** Load the recorded demo below. In Cedar - Restaurant, open Insights, filter Cleanliness to Negative and inspect the highlighted clause in R101. Compare the evidence with the [sample report](samples/ReviewLens-Sandbox.xlsx).

## Architecture and repository map

| Location | Responsibility |
| --- | --- |
| [backend](backend/) | FastAPI routes, SQLAlchemy persistence and analysis jobs |
| [frontend](frontend/) | React and TypeScript interface built with Vite |
| [migrations](migrations/) | Alembic revisions for PostgreSQL |
| [scripts](scripts/) | Provisioning, evaluation and diagnostics |
| [tests](tests/) | pytest regression suite and Playwright browser checks |
| [samples](samples/) | Synthetic Excel inputs, report and recorded JSON results |
| [docs](docs/) | Architecture, v1 contract, OpenAPI, demonstration and verification evidence |

## Fresh standalone installation

Run commands from the repository root. No parent workspace files or sibling services are required. The included demo replays stored results from synthetic reviews. The offline tests use provider doubles. Neither the demo nor the test pass constitutes a new live inference run.

### Docker Compose

Use Docker with Compose v2 on a clean checkout. Copy `.env.example` to `.env` only when missing. Set separate random values for PGPASSWORD and MIGRATION_PASSWORD. Add a server-side GROQ_API_KEY for new analyses. Historical browsing, workbook downloads and the default tests work without a key. Keep the service token and actor allowlist empty for standalone use. Use free ports 8001 and 55432, or change PGPORT for the standalone database. Do not mix existing local login files and an empty database.

```powershell
docker compose up -d --build --wait
docker compose exec -T app python -m scripts.provision
docker compose exec -T app python -m scripts.demo
docker compose exec -T app python -m pytest -q
```

Open http://127.0.0.1:8001. Provision only once. The app mounts the ignored private directory for the generated login. The migration service exits after upgrading. The database volume retains state across `docker compose down` and subsequent `docker compose up -d --wait`. Changing environment passwords alone does not rotate a provisioned account.

### Native API and frontend

From a fresh source directory, copy `.env.example` to `.env` if missing. Set PGHOST, PGPORT and PGPASSWORD for the runtime role below. Use a separate migration password. Keep INTEGRATED=0 for standalone operation. Leave GROQ_API_KEY blank for the historical demo. A new uncached review without a key will produce a failed job with MODEL_UNCONFIGURED. The native server reads the local environment file, so keep it private.

Use Python 3.12, Node 24, npm and PostgreSQL 16 or 17. The fixed database is reviewlens, runtime role reviewlens_app and separate migration owner reviewlens_migrate. The Compose database can be started by itself with `docker compose up -d --wait db`. For an existing database grant the app CONNECT, schema USAGE and table CRUD via the migration owner's default privileges. See bootstrap.sh. Supply the migration password only for Alembic via MIGRATION_PASSWORD. No automatic fallback between database instances.

```powershell
python -m venv .venv
$env:Path = (Resolve-Path .venv/Scripts).Path + ";" + $env:Path
python -m pip install -r requirements.txt
npm.cmd ci
alembic upgrade head
alembic current
python -m scripts.provision
python -m scripts.demo
npm.cmd run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

For Unix use python3.12, activate .venv/bin/activate and use npm. Provision creates a single synthetic tenant, six brands and two stores each, with explicit operator grants. It refuses to overwrite an existing login. Protect private files with OS access controls. Demo loading checks unedited profiles, preserves recorded evidence and timestamps, and skips existing review identities.

## Using the API and Excel

The executable [authenticated example](scripts/live_smoke.py) submits one synthetic review, polls the durable job, reads its analysis and reopens the export. It can consume quota. For a read-only check use the app or /v1/health. For client development, the six synthetic contract examples are embedded in docs/INTEGRATION_CONTRACT.md.

1. POST /v1/session with schema_version 1.0, username and password. Keep the HttpOnly cookie and use the returned csrf_token in X-CSRF-Token. Send the same local Origin on writes. Supply a unique Idempotency-Key per logical mutation, reusing it only for an identical replay.
2. GET /v1/brands and /v1/stores?brand_id=b1. Submit current Business fields only. POST /v1/analyses accepts schema_version and review. Poll GET /v1/jobs/{job_id} and GET /v1/analyses/{result_id}. Changed content uses POST /v1/reviews/{review_ref}/revisions with expected_revision. Brand and store updates use a quoted prior config version in If-Match. This prototype pre-provisions memberships and profiles. New scope provisioning and brand renames are administrative operations outside the editor.
3. GET /v1/insights?brand_id=b1&store_id=s1 optionally accepts start, end, language, attribute, sentiment and minimum. Dates are inclusive. Language matches the primary language subtag (for example, en includes en-IN). Attribute and sentiment narrow matched and review_links while the totals retain the date and language cohort. GET /v1/analyses uses the same review filters plus cursor and limit. Brand-wide changes require admin access to all stores in the brand.
4. POST /v1/preview or /v1/imports as multipart with file, brand_id, store_id, schema_version=1.0 and operation=analyse. Use [Cedar.xlsx](samples/Cedar.xlsx) with Cedar East. The first sheet requires Review ID and Review Text. Optional common fields must agree with the selected profile. Use text cells for leading zeros. A deliberately invalid last row exercises partial failure. Preview checks file contents. Existing database revision conflicts are checked on submission.
5. GET /v1/exports/{job_id} or POST /v1/exports with schema_version and ordered job_ids. Select one scope and unique review IDs. See [example output](samples/ReviewLens-Sandbox.xlsx). Unmentioned IDs stay in JSON. Blank scores mean unavailable.

## Sign in and restart

Open the [built UI](http://127.0.0.1:8001) with the locally generated operator credentials in `private/login.json`. Keep this file private. See [health](http://127.0.0.1:8001/v1/health) and [interactive API docs](http://127.0.0.1:8001/docs). For frontend development run `npm.cmd run dev` in a second terminal on port 5173. On subsequent starts, reuse the database and login and repeat only the startup command for your deployment.

## Verification

With the virtual environment first on PATH and the database migrated, run the following from the repository root.

```powershell
python -m pip check
ruff check .
ruff format --check .
python -m pytest -q
python -m backend.main
python -m scripts.measure
npm.cmd run lint
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
python -m tests.browser

# Optional checks with Vite running, then Docker available
python -c "from tests.browser import check; check('http://127.0.0.1:5173')"
python -m scripts.check_compose --browser
```

Pytest uses rolled-back database transactions and offline provider doubles. backend/main.py regenerates the OpenAPI snapshot. scripts/measure.py scores stored runs and regenerates the example export. Browser tests require Microsoft Edge, the running app and seeded demo data. They use only synthetic records, update docs/screens/ and do not submit a new review. The last command uses Docker, a disposable project on port 18001, temporary credentials, a PostgreSQL 17 image with no vector extension enabled, and no live model key. It removes only the test project and its local images.

For an opt-in check across five industries run `python -m scripts.check_industries --live` with the database running and a configured key. This sends up to five synthetic reviews, records quota usage and checks each overall sentiment and target attribute. It leaves stored analyses untouched. Keep this out of CI. Allow at least a minute between provider starts. A configured key does not guarantee provider availability. No fabricated result replaces an unavailable model.

## Operating limits

Use only synthetic data and loopback deployment. The built app and server use one origin. Production identity, comprehensive PII detection, retention workflows and large-scale performance are outside this prototype. A first-party deployment would need TLS, restricted storage, real retention rules and a reviewed provider agreement. The local Compose migration user initializes its own isolated database. The application never uses that owner for runtime queries.

Reviews are limited to 1,500 characters. Very large business contexts can exceed the separate prompt budget. Trim descriptions, aliases or services if PROMPT_TOO_LARGE occurs. At most 40 provider starts per rolling day are reserved across workers of one database. Imports can exceed the available budget. Correct permanent row errors in the workbook and resubmit. Review-level recommendations and model confidence require judgment. See the [known evaluation limits](docs/EVALUATION.md).
