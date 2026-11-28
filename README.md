# Northstar Warehouse API

Django REST Framework API for the Northstar Warehouse app. It stores accounts, warehouse locations, active and unloaded pallets, movement events, daily occupancy snapshots and shuttle status in a relational database.

- API repository: [northstar-warehouse-api](https://github.com/ThePranav7/northstar-warehouse-api)
- UI repository: [northstar-warehouse-ui](https://github.com/ThePranav7/northstar-warehouse-ui)

## Requirements

- Python 3.11–3.13
- pip
- SQLite for local evaluation; PostgreSQL is supported with `DATABASE_URL`

Run the following commands from the API repository root (`api/` in this workspace). A virtual environment is recommended.

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

The public readiness endpoint is `GET /health/`. The API base URL is `http://127.0.0.1:8000` and routes are under `/api/`.

## Environment

Copy `.env.example` to a local, uncommitted environment file or export its values in the shell. Django does not automatically load `.env`; supply the values through your shell/process manager.

- `SQLITE_PATH`: SQLite file path for local use. Defaults to `api/db.sqlite3`.
- `DATABASE_URL`: optional PostgreSQL URL. When set, it takes precedence over `SQLITE_PATH`. Use a persistent database for hosting; do not rely on an ephemeral service disk.
- `DJANGO_SECRET_KEY`: set a long random value for a hosted service. The checked-in fallback is for local development only.
- `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`: Django runtime and browser-origin settings.
- `EVAL_ADMIN_USERNAME` / `EVAL_ADMIN_PASSWORD`, `EVAL_AUDITOR_USERNAME` / `EVAL_AUDITOR_PASSWORD`, `EVAL_TECHNICIAN_USERNAME` / `EVAL_TECHNICIAN_PASSWORD`: demo login values read by `seed_demo`. Usernames default to the three `demo_*` names when omitted. Passwords have no defaults and must be 12–128 characters without whitespace.

For example, in PowerShell set each value with `$env:EVAL_ADMIN_PASSWORD = 'your-local-disposable-value'`, and likewise for the other five variables. Do not use these example values for a hosted account and do not commit credentials.

## Seed behavior

`python manage.py seed_demo` creates or updates the three configured evaluation users, ensures their passwords are distinct, ensures the 25 locations and `SH-01` shuttle exist, adds the six synthetic pallets if their pallet IDs are not already present, creates missing sample snapshots for the previous six dates, and updates today's occupancy snapshot. It is safe to repeat and does not delete non-demo data. It does not reset the database or reuse pallet identifiers that have a movement history.

The evaluation runner can use the included root `evaluation.json`; it runs this command after migrations and checks `/health/` without authentication.

## Authentication and roles

Call `POST /api/auth/login/` with `username` and `password`. A successful response contains a DRF token and the user's public profile. Send later requests with `Authorization: Token <token>`. `POST /api/auth/logout/` deletes the token. `GET /api/auth/me/` returns the current profile.

- `ADMIN`: read every feature, load/unload stock, and manage Auditor/Technician users.
- `AUDITOR`: inspect map, pallet details, shuttle and dashboard; stock and user changes return 403.
- `TECHNICIAN`: inspect map/details/shuttle and load/unload; user administration returns 403.

## API routes

| Method | Route | Access |
| --- | --- | --- |
| `GET` | `/health/` | Public readiness check |
| `POST` | `/api/auth/login/` | Public login |
| `GET` | `/api/auth/me/` | Any signed-in user |
| `POST` | `/api/auth/logout/` | Any signed-in user |
| `GET` | `/api/warehouse/` | Any signed-in user |
| `GET` | `/api/pallets/{cell}/` | Any signed-in user |
| `POST` | `/api/pallets/load/` | Admin or Technician |
| `POST` | `/api/pallets/{cell}/unload/` | Admin or Technician |
| `GET` | `/api/shuttle/` | Any signed-in user |
| `GET` | `/api/dashboard/` | Admin or Auditor |
| `GET`, `POST` | `/api/admin/users/` | Admin |
| `PATCH`, `DELETE` | `/api/admin/users/{id}/` | Admin |

## Local and hosted database notes

SQLite is the evaluation default and honors the exact `SQLITE_PATH` file supplied by the runner. PostgreSQL can be selected with `DATABASE_URL`; `psycopg` is included. Run migrations before starting the hosted service. Use a persistent managed PostgreSQL database and keep its URL, `DJANGO_SECRET_KEY`, allowed host and CORS origin in the provider's secret/environment settings. Free provider sleep/cold starts and storage limits may affect a hosted demonstration; confirm the chosen provider retains the database for the required 14-day period.

The API has no hardware connection. The shuttle ID, status and battery are persisted synthetic values. The API uses polling rather than WebSockets. SQLite's write concurrency is limited compared with PostgreSQL.

## Prepared free deployment

`render.yaml` describes a free Render web service. Connect this API repository, then set its unsynced environment values before deployment: `DATABASE_URL` from a persistent Neon PostgreSQL project, `CORS_ALLOWED_ORIGINS` to the final Vercel UI origin, and the three distinct `EVAL_*_PASSWORD` values. `DJANGO_SECRET_KEY` is generated by Render; the API's health check is `/health/`. The Vercel UI build uses `npm run build`, output directory `dist`, and `VITE_API_BASE_URL` pointing to the Render service. The public repositories are live; the service URLs and deployment environment are not claimed until actual deployments are checked.
