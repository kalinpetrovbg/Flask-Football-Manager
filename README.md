# PythonManager

<img src="application/static/images/pythonmanager-logo.webp" alt="PythonManager logo" width="240">

A football management game where you build your team, play quick matches, compete in tournaments and challenge friends in multiplayer mode. Built with Python and Flask.

## Features
You can select a team and play matches in a single or multiplayer mode.
There are a couple of different game options - to play a quick game, participate in a tournament or play agains a friend.

## Local development

Use Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python wsgi.py
```

Open http://127.0.0.1:5000. The default local SQLite database is initialized automatically.
To override it, set `SQLALCHEMY_DATABASE_URI` in a local `.env` file.
Set a stable, private `SECRET_KEY` to preserve sessions across restarts.

Run the tests with `python -m pytest`. Tests use independent in-memory SQLite databases.

### Private server smoke test

Configure `.env` using `.env.example`. For PostgreSQL use the `postgresql+psycopg://` URI and URL-encode the password. Set a stable random secret and `AUTO_INIT_DB=0`.

```bash
python -m flask --app wsgi init-db
gunicorn --bind 127.0.0.1:8001 --workers 1 --threads 1 wsgi:app
```

Check `curl http://127.0.0.1:8001/healthz` from the server. Keep the port private.

**Development only:** CSRF, authorization, database migrations and public production deployment are pending.

![FM preview](application/static/images/fm-preview.JPG)
