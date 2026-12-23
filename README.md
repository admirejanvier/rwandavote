# RwandaVote

RwandaVote is a Django REST API and React/Vite web application for election administration and voting.

## Run the backend

From the repository root, install the backend dependencies into your Python environment:

```powershell
python -m pip install -r backend/requirements.txt
```

Then run:

```powershell
cd backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Set DJANGO_DEBUG=True for local development and configure the local PostgreSQL values.
python manage.py migrate
python manage.py runserver
```

The API is served at `http://localhost:8000/api`. The backend expects PostgreSQL. `.env.example` is a development template; use a unique local secret key and valid database credentials. Do not publish `.env` files or local databases. Debug mode defaults to off if `DJANGO_DEBUG` is omitted.

## Run the frontend

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

The frontend reads the API base URL from `VITE_API_URL` in `frontend/.env`. Copy `frontend/.env.example` and change the value if your backend uses a different address. Vite serves the app at `http://localhost:5173`.

## Roles and administration

Public registration can create an unverified voter or candidate account; it cannot assign staff or administrator roles. An officer or administrator must verify identity, and candidate applications additionally require officer approval. Candidate accounts cannot vote. Provision administrator, officer, observer, security-auditor, and results-officer accounts through trusted backend administration.

Administrators use the dedicated `/admin` workspace for the overview, election setup, identity and candidacy review, operations, and audit log. Its voter metrics distinguish verified accounts, age-eligible voters, and unique participants; election turnout is shown separately for an election whose lifecycle permits reporting. Officers, observers, candidates, and voters keep their role-specific routes and do not see the administrator navigation.

## Results verification

New elections require an independent results-verification step by default. After voting closes, a results officer or administrator prepares a versioned result snapshot; a different results officer or administrator verifies it; then a different administrator publishes it. The election creator cannot verify or publish their own election's results, and the verifier cannot publish them. Authorized administrators and results officers can download the result CSV. Existing elections are migrated with this requirement disabled so their prior closed-to-published workflow remains unchanged.

Audit events are SHA-256 chained and can be checked in the audit screen or with the API. This detects changes to individual events or a broken chain, but does not stop a database owner from rewriting the full chain. Independently anchor the chain head in a separately controlled system before treating it as evidence. Neither the audit chain nor the results workflow cryptographically verifies ballots or proves that a real-world election was conducted correctly. RwandaVote remains a prototype and is not authorized for real public elections.

## Rwanda geography and privacy

Registration and election scoping use province and district codes. Existing accounts retain nullable locations until updated. Sector, cell, and village selectors are intentionally not populated with guessed data; an authoritative NISR/NEC fixture is needed before those levels can be offered. Turnout is aggregated from voter participation records only and never joined to anonymous ballots; district counts below 10 are suppressed after publication.

The interface includes English, draft Kinyarwanda, and French labels. Kinyarwanda translations still need review by a native speaker before production use. Sector, cell, and village selectors must not be added until an authoritative NISR/NEC data fixture is sourced and validated.

## Deployment readiness

The app is not a one-click production election service. A deployment operator must provide a supported PostgreSQL database and secrets, set `DJANGO_DEBUG=False`, configure exact `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` and (where needed) `CSRF_TRUSTED_ORIGINS`, and configure an authorized email provider for login codes. Production settings fail if the secret key, hosts, database credentials, or SMTP host are missing. Never put real credentials in `.env.example`, source control, or build logs.

For a backend deployment, run migrations, `python manage.py collectstatic`, and serve `config.wsgi:application` with a production WSGI server such as Gunicorn behind HTTPS. Configure the reverse proxy/static host to serve `STATIC_ROOT`; set `TRUST_X_FORWARDED_PROTO=True` only when the app is behind a trusted proxy that overwrites that header. Point the frontend's `VITE_API_URL` at the deployed API and allow only its exact origin. Candidate photo uploads use local `MEDIA_ROOT` by default, so configure persistent, access-controlled media storage and backups before deployment; this repository does not include a cloud storage adapter.

Before any real-world use, independently complete legal/NEC authorization, security and accessibility reviews, operational rehearsals, backup/restore and incident-response plans, privacy/retention controls for National IDs, independent audit-chain anchoring, authoritative geography sourcing, and native-speaker review. Do not use this prototype to conduct a public election.

## Checks

Run `npm run build` in `frontend` to verify the production frontend bundle. Run backend tests from `backend` with `python manage.py test`; use a dedicated test database that can be safely created and dropped.
