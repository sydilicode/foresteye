# ForestEye · 智林经纬 (Forestry Survey Data Entry & Quality Control Platform)

[![CI](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml/badge.svg)](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml)

[简体中文](README.md) | English

A runnable web application for forest farms, survey teams, research institutes and forest resource managers. It is built around one principle: **normal data passes quickly, obvious errors are blocked immediately, suspicious data is flagged clearly, and critical corrections must be confirmed by a human.** It supports continuous single-tree entry, historical comparison, real-time validation, Excel/CSV import, PDF/image survey form recognition, an issue workbench, review workflows and audit trails.

> All demo data (organizations, projects, people, coordinates) in this repository is fictional and does not represent any real institution, plot or survey result.

## Screenshots

Captured from the running app with an extra set of fictional showcase data loaded into the local demo database (the repository's `seed.py` is unchanged).

| Login | Quality overview |
| --- | --- |
| ![Login](docs/screenshots/01-login.png) | ![Dashboard](docs/screenshots/02-dashboard.png) |
| Continuous single-tree entry & live validation | Issue workbench |
| ![Entry](docs/screenshots/03-entry.png) | ![Issues](docs/screenshots/05-issues.png) |

More screenshots (data ledger, plot map, formula center, basic calculations, drone logs, imports, rules, projects) are available in [`docs/screenshots/`](docs/screenshots/).

## Features

- JWT login with httpOnly refresh cookie, role-based access and project-level data isolation.
- CRUD for projects, plots, stable tree records and repeated observations.
- Standalone validation engine: physical/required rules, historical regression, annual growth scaled by actual interval, species change, unit/decimal suggestions and safe structured rule expressions; findings graded as `ERROR` / `HIGH_RISK` / `WARNING` / `INFO`.
- Continuous single-tree entry page with debounced inline validation, suggested-value confirmation, history panel and draft recovery.
- Excel/CSV import with field mapping, project-level templates, unit normalization, row-by-row validation, batch audit and transactional commit.
- PDF/image recognition: local table extraction for text PDFs; configurable external OCR HTTP service for scans and photos.
- Issue workbench, rule management, review state transitions, change logs and quality statistics.
- Volume formula center with versioning, safe expression evaluation, approval flow and matched calculation.
- Basic forestry metrics (basal area, stand density, thinning intensity, volume estimation, height curves, canopy cover, survival rate, etc.).
- Remote sensing & maps: GeoTIFF / shapefile overlay, projection conversion, plot distribution, distance/area measurement, sample-plot grid GeoJSON export.
- Drone field logs: flight, aircraft, sensor, altitude/speed/GSD, overlap, area, takeoff/landing coordinates, plus Excel batch import.

## Tech stack

- Frontend: Vue 3, TypeScript, Vite, Element Plus, Pinia, Vue Router, Axios, Leaflet, Vitest.
- Backend: Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, Pydantic, PyJWT.
- Database: PostgreSQL 16 in production; SQLite is supported for tests and local demos.
- Deployment: Docker Compose (PostgreSQL, FastAPI, Nginx-served static frontend).

## Quick start

### Option 1: Docker Compose

```bash
docker compose up --build
```

Then open <http://localhost:5173>; API docs are at <http://localhost:8000/api/docs> and health check at <http://localhost:8000/health>.

> Credentials in `docker-compose.yml` are for local demo only. Replace them before any real deployment.

### Option 2: Local development

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt   # Linux/macOS: .venv/bin/python

cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

cd backend
../.venv/Scripts/alembic upgrade head
../.venv/Scripts/python -m app.seed
../.venv/Scripts/python -m uvicorn app.main:app --reload

# In another terminal
cd frontend
pnpm install
pnpm dev
```

## Demo accounts

All demo accounts use password `Forestry@2026` (override it with `FORESTRY_DEMO_PASSWORD` when running `python -m app.seed`). Change or remove them before any public deployment.

| Username | Role |
| --- | --- |
| `admin` | Administrator |
| `tutor` | Tutor (all projects + audit logs) |
| `student` | Student (joined projects only) |
| `surveyor` | Surveyor |
| `reviewer` | Reviewer |
| `expert` | Forestry expert |

`backend/app/seed.py` creates two fictional demo projects (`DEMO-2025`, `DEMO-2026`) with plots, trees and observations.

## Tests & quality

```bash
# Backend
cd backend
ruff check app tests
pytest --cov=app --cov-fail-under=80

# Frontend
cd frontend
pnpm typecheck
pnpm test
pnpm lint
pnpm build
```

## Security notes

- Never commit `.env`, database files, or uploaded data.
- Replace `FORESTRY_SECRET_KEY` and database credentials in production; enable HTTPS, CORS allowlist, backups and monitoring.
- Containers only seed demo data when `FORESTRY_SEED_DEMO=true`.
- With `FORESTRY_ENVIRONMENT=production`, `/api/docs` and `/api/openapi.json` are disabled by default (`FORESTRY_DOCS_ENABLED=true` re-enables them).
- Login rate limiting is in-process; add gateway-level limiting for multi-instance deployments.

## Maps & third-party services

The map view uses public tile services from Esri and OpenStreetMap requested directly by the browser; no tiles, proxies or caches are bundled. Follow each provider's terms and attribution requirements, or switch to self-hosted/licensed map services for production. OCR and map basemaps are configurable; no third-party keys or accounts are included.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE)
