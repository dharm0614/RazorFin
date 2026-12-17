# RazorFin

Mobile app and API that follow public-company filings, portfolios, and earnings for individual investors.

A subscriber links a brokerage or builds a watchlist, and the API stores holdings in PostgreSQL. A poller reads SEC EDGAR, turns new 10-K, 10-Q, and 8-K filings into chunks and embeddings, and can send a push when the filing text changes. The app also has cited chat over those chunks, company comparison, an investment thesis page, health scores, insider Form 4 activity, and Gold or Platinum subscriptions.

## Demo

Capture these from a signed-in build and commit them at the paths below. The repo does not include the images yet.

| File | What to capture |
| --- | --- |
| `docs/screenshots/01-home.png` | Home screen with holdings or the empty state |
| `docs/screenshots/02-company-profile.png` | Company profile with the health score and filing activity |
| `docs/screenshots/03-chat.png` | Chat answer with a citation chip |
| `docs/screenshots/04-filing-detail.png` | Filing detail opened from a citation or alert |
| `docs/screenshots/05-compare.png` | Compare screen with two companies |
| `docs/screenshots/06-watchlist.png` | Watchlist tab |

## Key features

- Account registration, email verification, and password reset. `backend/app/api/auth_routes.py`, `backend/app/email_service.py`, `backend/app/password_reset_pages.py`. Mobile screens live under `mobile/screens/`.
- Brokerage holdings through Plaid, plus a manual portfolio. `backend/app/api/plaid_routes.py`, `backend/app/plaid_client.py`, `backend/app/api/portfolio_routes.py`.
- SEC filing ingest. `backend/workers/polling/live_poller.py` fetches the EDGAR feed and calls `process_filing_record` in `backend/workers/processing/filing_processor.py`, which chunks text, embeds it, and writes vectors to Pinecone.
- Filing-change alerts and push delivery. `backend/workers/alerts/engine.py`, `backend/workers/alerts/delta.py`, `backend/workers/alerts/materiality.py`, `backend/services/push_notifications.py`.
- Chat over filings, transcripts, and insider chunks, with citation tokens. `backend/app/api/chat_routes.py`, `backend/app/rag/pipeline.py`, `backend/app/rag/citations.py`, `backend/app/rag/chat_messages.py`.
- Side-by-side company comparison and an investment thesis checked against filings. `backend/app/services/company_comparison.py`, `backend/app/api/compare_routes.py`, `backend/app/api/thesis_routes.py`.
- Company health scores, earnings dates, and earnings briefs. `backend/app/health_scores.py`, `backend/workers/fmp/sync_earnings_dates.py`, `backend/app/api/company_routes.py`.
- Insider Form 4 ingest. `backend/workers/insider/monitor.py`, `backend/app/api/insider_routes.py`.
- Watchlist and per-company notes. `backend/app/api/watchlist_routes.py`, `backend/app/api/notes_routes.py`.
- Gold and Platinum plans through Stripe and Apple in-app purchase, plus query credits and referral codes. `backend/app/api/subscription_routes.py`, `backend/app/credits_service.py`, `backend/app/api/referral_routes.py`, `mobile/services/iap.ts`.

## Architecture

```mermaid
flowchart LR
  app[Expo app]
  api[FastAPI]
  pg[(PostgreSQL)]
  redis[(Redis)]
  poller[Live poller]
  edgar[SEC EDGAR]
  processor[Filing processor]
  voyage[Voyage]
  pinecone[(Pinecone)]
  claude[Anthropic]
  fmp[Financial Modeling Prep]
  plaid[Plaid]
  push[APNs and FCM]

  app --> api
  api --> pg
  api --> redis
  api --> claude
  api --> pinecone
  api --> fmp
  api --> plaid
  poller --> edgar
  poller --> processor
  processor --> pg
  processor --> voyage
  voyage --> pinecone
  processor --> push
  push --> app
```

The phone calls the FastAPI app in `backend/app/main.py`. Accounts, portfolios, filings, chunks, and subscriptions sit in PostgreSQL. Redis holds queues and the chat cache. `backend/workers/polling/live_poller.py` is the process Railway starts beside the API: it reads EDGAR, stores the filing, and runs the processor in-process. The processor embeds chunks with Voyage and upserts them to Pinecone. Chat embeds the question, retrieves chunks, and asks Anthropic for an answer. Alert code in the same processing path can send a push through APNs or Firebase. Financial Modeling Prep supplies market and earnings data. Plaid supplies brokerage holdings.

Separate arq worker entry points also exist for filing jobs, alert activation, earnings briefs, and transcripts. They are not in the `Procfile`. The commands are in the docstrings of `backend/workers/processing/filing_processor.py`, `backend/workers/alerts/activation.py`, `backend/workers/earnings_brief_notify.py`, and `backend/workers/transcripts/earnings_calendar.py`.

## Tech stack

Imported and used by this repo:

- API: FastAPI, Uvicorn, Pydantic, SQLAlchemy, asyncpg (the database URL is rewritten to the asyncpg driver in `backend/app/database.py`)
- Data stores: PostgreSQL, Redis, Pinecone
- Models and documents: Anthropic, Voyage AI, LlamaParse
- Market and account data: Financial Modeling Prep HTTP client, Plaid, Stripe
- Auth and mail: bcrypt, python-jose, PyJWT, Resend
- Jobs: APScheduler in `backend/workers/scheduler.py`, arq queue helpers
- Push and analytics: firebase-admin, Google Cloud BigQuery
- App: Expo SDK 54, React Native 0.81, React Navigation, Axios, expo-notifications, expo-secure-store, react-native-plaid-link-sdk, expo-in-app-purchases

`requirements.txt` is a pinned `pip freeze`, so it also contains libraries this code does not import.

## Repo structure

```text
backend/    FastAPI app, background workers, shared services, ops scripts, and manual integration scripts
mobile/     Expo client
docs/       App Store Connect listing copy
scripts/    Container entrypoint and Railway env sync
```

Root files that are part of running the system: `config.py` (settings loaded from `.env`; imported as `config` and re-exported by `backend/app/config.py`), `requirements.txt`, `Dockerfile`, `Dockerfile.poller`, `Procfile`, `railway.toml`, and `railway.json`.

`GET /terms` and `GET /privacy` serve `backend/app/static/legal/`.

## Setup and run

From this checkout, with the existing virtualenv and a filled-in `.env`, `uvicorn backend.app.main:app --host 127.0.0.1 --port 8765` reached startup and `GET /health` returned status ok. A fresh clone still needs the install commands below and real credentials. The API process opens PostgreSQL during startup (`backend/app/init_db.py`), so it will not serve traffic with the empty example file.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill `.env`. Then, from the repo root:

```bash
source venv/bin/activate
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

`GET /health` returns `{"status":"ok",...}` when startup succeeds.

The poller is a second process:

```bash
python -m backend.workers.polling.live_poller
```

Mobile app:

```bash
cd mobile
npm install --legacy-peer-deps
npx expo start
```

`mobile/config.ts` sends both dev and release builds to `https://razorfin-api-production.up.railway.app`. To use the local API, set `DEVELOPMENT_API_URL` in that file to your machine's LAN address.

There is no pytest suite and no configured linter. `backend/tests/` holds manual scripts that talk to live services. Example:

```bash
python -m backend.tests.test_phase7
```

Do not run those scripts against a production database unless you mean to create test users and call Stripe.

Docker images:

```bash
docker build -f Dockerfile -t razorfin-api .
docker build -f Dockerfile.poller -t razorfin-poller .
```

`railway.toml` tells Railway to use Nixpacks. `railway.json` tells Railway to use the Dockerfile. Confirm which file the project actually uses before changing either one.

## Results or metrics

This repo does not contain a measured result. No script output, log, or eval file is checked in for citation rate, test pass count, company count, or chunk count. `backend/tests/` can be run against a live database, and that run is the measurement. The numbers in older commit messages are not reproduced here.

## Limitations and what I would do next

- Dev builds call the production API until `mobile/config.ts` is changed.
- The chat system prompt in `backend/app/rag/system_prompt.py` tells the model to answer from its own knowledge when filing excerpts are missing. Citation chips only appear when the model emits a citation token.
- `POST /debug/push-test` in `backend/app/api/debug_routes.py` is mounted in the API and does not check the caller.
- CORS in `backend/app/main.py` allows every origin.
- `backend/app/reviewer.py` skips email verification and the paywall for apple-review@razorfin.app and for any addresses in `REVIEWER_EMAILS`. The app reads the same extra list from `EXPO_PUBLIC_REVIEWER_EMAILS` at bundle time.
- Plaid defaults to sandbox in `config.py`.
- Two Railway config files disagree on the builder, as noted above.
- I would point local dev at a local API, drop or authenticate the debug route, and add tests that do not write to production. I would also check in the output of an eval script before quoting a citation rate or a corpus size.
