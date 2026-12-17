# ForestEye · 智林经纬 (Forestry Survey Data Entry & Quality Control Platform)

[![CI](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml/badge.svg)](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](#tech-stack)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](#tech-stack)
[![Frontend: Vue 3](https://img.shields.io/badge/Frontend-Vue%203-4FC08D?logo=vuedotjs&logoColor=white)](#tech-stack)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-5FA04E?logo=nodedotjs&logoColor=white)](#quick-start)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](#option-1-docker-compose-recommended)

[简体中文](README.md) | English

A runnable web application for forest farms, survey teams, research institutes and forest resource managers. It is built around one principle: **normal data passes quickly, obvious errors are blocked immediately, suspicious data is flagged clearly, and critical corrections must be confirmed by a human.** It supports continuous single-tree entry, historical comparison, real-time validation, Excel/CSV import, PDF/image survey form recognition, an issue workbench, review workflows and audit trails.

> [!NOTE]
> All demo data (organizations, projects, people, coordinates) in this repository is fictional and does not represent any real institution, plot or survey result.

## Table of contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Demo accounts](#demo-accounts)
- [Sample data](#sample-data)
- [Tests & quality](#tests--quality)
- [Maps & third-party services](#maps--third-party-services)
- [Security & deployment notes](#security--deployment-notes)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Screenshots

Captured from the running app with an extra set of fictional showcase data loaded into the local demo database (the repository's `seed.py` is unchanged).

<table align="center">
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/03-entry.png" alt="Continuous single-tree entry and live validation" width="100%">
      <br><sub>Continuous single-tree entry &amp; live validation</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/06-plot-map.png" alt="2D sample plot map" width="100%">
      <br><sub>2D sample plot map</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>More screenshots (click to expand, 10 images)</strong></summary>

<br>

<table align="center">
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/01-login.png" alt="Login" width="100%">
      <br><sub>Login</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/02-dashboard.png" alt="Data quality overview" width="100%">
      <br><sub>Data quality overview</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/04-data-ledger.png" alt="Single-tree data ledger" width="100%">
      <br><sub>Single-tree data ledger</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/05-issues.png" alt="Issue workbench" width="100%">
      <br><sub>Issue workbench</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/07-formulas.png" alt="Volume formula center" width="100%">
      <br><sub>Volume formula center</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/08-basic-calculations.png" alt="Basic forestry calculations" width="100%">
      <br><sub>Basic forestry calculations</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/09-drone-logs.png" alt="Drone field logs" width="100%">
      <br><sub>Drone field logs</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/11-rules.png" alt="Validation rules" width="100%">
      <br><sub>Validation rules</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/12-projects.png" alt="Projects and plots" width="62%">
      <br><sub>Projects &amp; plots</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/10-imports.png" alt="Excel / CSV batch import" width="62%">
      <br><sub>Excel / CSV batch import</sub>
    </td>
  </tr>
</table>

</details>

All screenshot files are in [`docs/screenshots/`](docs/screenshots/).

## Features

### Data entry & batch import

- **Continuous single-tree entry**: 300ms debounced live validation, inline findings, suggested-value confirmation, observation history panel and automatic draft recovery.
- **Core records**: CRUD for projects, plots, stable tree records and repeated observations.
- **Excel / CSV batch import**: field mapping, project-level templates, unit normalization, row-by-row validation, batch audit and transactional commit.
- **PDF / image survey form recognition**: local table extraction for text PDFs; scans and photos can use a configurable external OCR HTTP service (`FORESTRY_OCR_SERVICE_URL`, `FORESTRY_OCR_SERVICE_API_KEY`, `FORESTRY_OCR_SERVICE_TIMEOUT_SECONDS` in `.env.example`).

### Live validation & issue handling

- **Standalone validation engine**: physical/required rules, historical regression, annual growth scaled by the actual interval, species change, unit/decimal suggestions and safe structured rule expressions; findings graded as `ERROR` / `HIGH_RISK` / `WARNING` / `INFO`.
- **Issue workbench & rule management**: risk-based review queue, batch handling, review state transitions, change logs and quality statistics.
- **Volume formula center**: versioned formulas, safe expression evaluation, approval flow and matched calculation.

### Forestry calculation & spatial visualization

- **Basic forestry metrics**: basal area, stand density, thinning intensity, volume estimation, height curves, canopy cover, survival rate, etc.
- **Remote sensing & maps**: GeoTIFF / Shapefile overlay, projection conversion, plot distribution, distance/area measurement and sample-plot grid GeoJSON export.
- **Drone field logs**: flight, aircraft, sensor, altitude/speed/GSD, overlap, area, takeoff/landing coordinates, plus Excel batch import.

### Roles, permissions & audit

- **Authentication**: JWT login with httpOnly refresh cookie.
- **Role & project isolation**: administrator, tutor, student, surveyor, reviewer and forestry expert roles with project-membership-based data isolation.
- **Audit trail**: key changes record before/after values, operator and reason, with audit log queries.

## Tech stack

- Frontend: Vue 3, TypeScript, Vite, Element Plus, Pinia, Vue Router, Axios, Leaflet, Vitest.
- Backend: Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, Pydantic, PyJWT.
- Database: PostgreSQL 16 in production; SQLite is supported for tests and local demos.
- Deployment: Docker Compose (PostgreSQL, FastAPI, Nginx-served static frontend).

## Requirements

- Docker Desktop + Docker Compose (recommended); or
- Python 3.11+, Node.js 22+, pnpm 11+, PostgreSQL 16 (SQLite also works for local demos).

## Quick start

Docker Compose is recommended — no local Python/Node.js installation is needed. Use Option 2 only for local development or debugging.

### Ready-to-run bundle (Release assets)

If you would rather not build from source, download a bundle from [Releases](https://github.com/sydilicode/foresteye/releases/latest):

- `foresteye-<version>-bundle.zip`: **ready-to-run deployment bundle** (requires Docker Desktop). Unzip it, enter the `foresteye-<version>` folder, run `docker compose up --build -d` (or double-click `start-docker.cmd` on Windows), then open <http://localhost:5173> and sign in with `admin` / `Forestry@2026`. A `QUICKSTART.txt` with usage notes is included.
- `foresteye-<version>-frontend-dist.zip`: built frontend static files only, for a self-hosted Nginx or an existing backend.

Pushing a `v*` tag makes the [`Release Bundle`](https://github.com/sydilicode/foresteye/actions/workflows/release-bundle.yml) workflow build the frontend, package the assets above and create/update the matching GitHub Release automatically.

### Option 1: Docker Compose (recommended)

```bash
docker compose up --build
```

Then open:

| Entry | URL | Notes |
| --- | --- | --- |
| Web UI | <http://localhost:5173> | Nginx serves the built static frontend inside the container, mapped to host port 5173 |
| API docs | <http://localhost:8000/api/docs> | Enabled outside `production`; disabled by default when `FORESTRY_ENVIRONMENT=production` |
| Health check | <http://localhost:8000/health> | Liveness check; `/ready` also checks database connectivity |

> [!NOTE]
> Browser URLs are identical in both modes: port `5173` is Nginx (static build) under Docker Compose and the Vite dev server under local development; the API is always served at <http://localhost:8000/api>.
>
> Docker Compose binds ports `5173` and `8000` to `127.0.0.1` only (local machine access), so other devices on the same LAN or public Wi-Fi cannot reach it. To expose it on a LAN, change the `ports` in `docker-compose.yml` explicitly and assess the risk yourself.

> [!WARNING]
> Database passwords, `FORESTRY_SECRET_KEY` and demo accounts in `docker-compose.yml` are for local demos only. They can be overridden via environment variables or a root `.env` (`FORESTRY_SECRET_KEY`, `FORESTRY_DB_PASSWORD`, `FORESTRY_DEMO_PASSWORD`, `FORESTRY_SEED_DEMO`); replace all of them and disable demo seeding (`FORESTRY_SEED_DEMO=false` or unset) before any real deployment.

### Option 2: Local development

<details>
<summary><strong>macOS / Linux (bash / zsh)</strong></summary>

<br>

```bash
# 1. Install backend dependencies
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt

# 2. Configure environment variables (adjust the database connection as needed)
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# 3. Run migrations and seed demo data
cd backend
../.venv/bin/alembic upgrade head
../.venv/bin/python -m app.seed
../.venv/bin/python -m uvicorn app.main:app --reload

# 4. Frontend (in a new terminal)
cd frontend
pnpm install
pnpm dev
```

</details>

<details>
<summary><strong>Windows (PowerShell)</strong></summary>

<br>

```powershell
# 1. Install backend dependencies
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt

# 2. Configure environment variables (adjust the database connection as needed)
Copy-Item .\backend\.env.example .\backend\.env
Copy-Item .\frontend\.env.example .\frontend\.env

# 3. Run migrations and seed demo data
Set-Location .\backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.seed
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

# 4. Frontend (in a new terminal)
Set-Location .\frontend
pnpm install
pnpm dev
```

</details>

After startup, open <http://localhost:5173> (Vite dev server) and <http://localhost:8000/api/docs>. On Windows you can also install dependencies as in steps 1, 2 and 4 above, then double-click `启动智林经纬.cmd` to launch everything (use `停止智林经纬.cmd` to stop; `创建桌面图标.cmd` recreates desktop shortcuts).

> [!TIP]
> - `backend/.env.example` points to PostgreSQL by default. Without PostgreSQL, set `FORESTRY_DATABASE_URL=sqlite+pysqlite:///./data/forestry.db` in `backend/.env` for local demos.
> - Keep the host name in `frontend/.env`'s `VITE_API_BASE_URL` consistent with the URL you open in the browser (`localhost` or `127.0.0.1`), and match it with `FORESTRY_CORS_ORIGINS` in `backend/.env`, so CORS and the refresh-token cookie work reliably.
> - External OCR is configured in `backend/.env` via `FORESTRY_OCR_SERVICE_URL`, `FORESTRY_OCR_SERVICE_API_KEY` and `FORESTRY_OCR_SERVICE_TIMEOUT_SECONDS` (default `60`).

## Demo accounts

All demo accounts use password `Forestry@2026` (override it with `FORESTRY_DEMO_PASSWORD` when running `python -m app.seed`). Change or remove them before any public deployment.

| Username | Role | Core permissions / suggested tour |
| --- | --- | --- |
| `admin` | Administrator | All projects and audit logs; manages validation rules and formulas and reviews records. Start with the quality overview, issue workbench and rule / formula pages |
| `tutor` | Tutor | All projects and audit logs. Best for exploring the supervisor view and audit trail |
| `student` | Student | Only projects they belong to (`DEMO-2025`, `DEMO-2026`). Best for exploring the restricted view and single-tree entry |
| `surveyor` | Surveyor | Data entry in joined projects (`DEMO-2025`). Best for exploring continuous entry, drafts and batch import |
| `reviewer` | Reviewer | All projects, issue review and record approval, audit logs. Best for exploring the issue workbench and review flow |
| `expert` | Forestry expert | All projects; creates/approves validation rules and volume formulas. Best for exploring rule configuration and the formula approval flow |

`backend/app/seed.py` creates two fictional demo projects (`DEMO-2025`, `DEMO-2026`) with plots, trees and observations.

## Sample data

`sample-data/` contains fictional import templates for trying the Excel/CSV import flow:

- `single-tree-observations.csv`
- `single-tree-observations.xlsx`

## Tests & quality

<details>
<summary><strong>macOS / Linux (bash / zsh)</strong></summary>

<br>

```bash
# Backend (run from the repository root)
cd backend
../.venv/bin/python -m ruff check app tests
../.venv/bin/python -m pytest --cov=app --cov-fail-under=80

# Frontend
cd ../frontend
pnpm typecheck
pnpm test
pnpm lint
pnpm build
```

</details>

<details>
<summary><strong>Windows (PowerShell)</strong></summary>

<br>

```powershell
# Backend (run from the repository root)
Set-Location .\backend
..\.venv\Scripts\python.exe -m ruff check app tests
..\.venv\Scripts\python.exe -m pytest --cov=app --cov-fail-under=80

# Frontend
Set-Location ..\frontend
pnpm typecheck
pnpm test
pnpm lint
pnpm build
```

</details>

These commands match CI (`.github/workflows/ci.yml`): backend `ruff` + `pytest` (coverage threshold 80%) and frontend `typecheck` + `vitest` + `eslint` + `build`.

## Maps & third-party services

The map view uses public tile services from Esri and OpenStreetMap requested directly by the browser; no tiles, proxies or caches are bundled. Follow each provider's terms and attribution requirements, or switch to self-hosted/licensed map services for production. OCR and map basemaps are configurable; no third-party keys or accounts are included.

## Security & deployment notes

> [!WARNING]
> The default configuration is for local demos only — **do not expose it to the public internet as-is**. Before any real deployment:
>
> - Never commit `.env`, database files (`*.db` / `*.sqlite*`) or uploaded data (`backend/data/`).
> - Replace `FORESTRY_SECRET_KEY` and database credentials, and enable HTTPS, a CORS allowlist, backups and monitoring.
> - Change or remove demo accounts and the default password. Containers only seed demo data when `FORESTRY_SEED_DEMO=true` (`docker-compose.yml` enables it by default; set it to `false` or remove it for production). Override the demo password at seed time with `FORESTRY_DEMO_PASSWORD`.
> - With `FORESTRY_ENVIRONMENT=production`, `/api/docs` and `/api/openapi.json` are disabled by default (`FORESTRY_DOCS_ENABLED=true` re-enables them).
> - Docker Compose binds ports `5173` and `8000` to `127.0.0.1` only; for public access put it behind a reverse proxy with HTTPS instead of exposing the ports on `0.0.0.0`.
> - Logout revokes the refresh token server-side by storing its `jti` in the `revoked_tokens` table (shared through the database across processes); access tokens remain valid for up to 30 minutes after logout.
> - Login rate limiting is in-process (with stale-key pruning); add gateway-level limiting for multi-process or multi-instance deployments.
> - No unverified volume formulas are bundled; configure and approve formulas from controlled sources with professional review before production calculations.
> - Large imports are processed synchronously within the request; use a job queue and object storage for large batches.

## Roadmap

- Move large imports and recognition to an async job queue with object storage.
- Queue OCR tasks and support more survey form layouts.
- Move rate limiting to shared storage such as Redis for horizontal scaling, and add a scheduled cleanup job for expired refresh-token revocations.
- More coordinate systems and plot result export templates.
- Continue improving accessibility and mobile field-entry experience.

Discuss ideas in the Issue tracker or open a PR — see [CONTRIBUTING.md](CONTRIBUTING.md).

## Contributing

- Contributing guide: [CONTRIBUTING.md](CONTRIBUTING.md)
- Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- Security policy & vulnerability reporting: [SECURITY.md](SECURITY.md)
- Feedback: use the repository Issue templates
- Optional local checks: `pip install pre-commit && pre-commit install`

## License

[MIT](LICENSE)
