# PythonManager

<img src="application/static/images/pythonmanager-logo.webp" alt="PythonManager logo" width="240">

A match-first football management game built with Python, Flask and SQLAlchemy.

## v1.1.0 — installable web app and Android project

Install PythonManager from the Android browser using **Install app** / **Add to Home screen**. The PWA opens in standalone mode and uses the existing online game; no private pages, credentials or match responses are cached for offline use. The Android TWA project and build instructions are in [android/README.md](android/README.md).

## Game features

- Ten classic demonstration clubs, 180 reference players, 20 illustrative game attributes per player.
- Private club careers, 18–20 player squads, manual starting XI and reserve selection, four formations and seven tactical styles.
- Text-only match centre: one simulated minute per real second. Regular matches last 90 seconds; knockout draws extend to 120 seconds and resolve with a text penalty shootout if needed.
- Match statistics, scorers, player ratings, fatigue, form, injuries, red cards and automatic substitutions.
- Mini Cup (4 clubs), Champions Cup (8 clubs), Manager League (10 clubs).
- Direct multiplayer challenges between registered managers, shared server-authoritative match timeline.
- Fixed-price transfer market with a virtual starting budget. No player contracts, wages, sponsors, or operating-finance management.

Rosters and ratings are fictional game estimates based on classic-era squads, not current licensed data. Multiplayer tournaments, live manual tactical interventions, cross-manager transfer auctions and persistent injuries are not included. Production deployment and browser acceptance should be verified separately.

## Local development

Use Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python wsgi.py
python -m pytest
```

Open http://127.0.0.1:5000. The default local SQLite database is initialized automatically. Set a stable private SECRET_KEY and use the provided .env.example to configure PostgreSQL.

## Deployment

The staging deployment uses Gunicorn behind Nginx with TLS and a private PostgreSQL database. The automated GitHub workflow gates deployment on tests. Keep the application and database ports private. For existing databases, additive bootstrap migrations create new tables without dropping historical data. The current bootstrap is designed for a single application worker; use a formal migration system before scaling to multiple workers.

Run a production smoke test after deployment: log in, select or activate a club, save a lineup, watch a full match, play a Mini Cup, and verify multiplayer with two accounts. Do not treat passing SQLite tests as a substitute for production PostgreSQL verification.
