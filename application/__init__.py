"""Create and configure the application."""
from pathlib import Path

import click
from flask import Flask
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


def create_app(test_config=None):
    """Initialize an independent Flask application."""
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object("config.Config")
    if test_config is not None:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    if app.config['TRUST_LOCAL_PROXY']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
    CSRFProtect(app)
    db.init_app(app)
    login_manager.init_app(app)

    from application.pages.auth import auth
    from application.pages.main import main
    from application.pages.create_team import create_team
    from application.pages.multiplayer import multiplayer
    from application.pages.play_cup import play_cup
    from application.pages.quick_game import quick_game
    from application.pages.career import career
    from application.pages.pwa import pwa
    from application.misc.sample_db import create_sample
    from application.misc.update import update_teams

    for blueprint in (auth, main, create_team, multiplayer, play_cup, quick_game, career, pwa):
        app.register_blueprint(blueprint)

    def initialize_database():
        db.create_all()
        from application.models import Teams
        if not db.session.query(Teams.id).first():
            create_sample()
            update_teams()

    @app.cli.command("init-db")
    def init_db_command():
        """Initialize a fresh database and seed sample teams."""
        initialize_database()
        click.echo("Database initialized.")

    @app.get("/healthz")
    def healthz():
        """Lightweight database connectivity check."""
        from sqlalchemy import text
        db.session.execute(text("SELECT 1"))
        return {"status": "ok"}

    if app.config["AUTO_INIT_DB"]:
        with app.app_context():
            initialize_database()

    # Additive bootstrap migration: existing teams are deliberately not assigned
    # to users based on the old, freely selectable team_id field.
    # The current deployment runs a single Gunicorn worker.
    from application.models import TeamOwnership, QuickMatch, PlayerAttributes, LineupPreference, ManagedClub, ClubTransaction, CompetitionSeason, MatchChallenge
    with app.app_context():
        schema = inspect(db.engine)
        if schema.has_table('fm_users') and schema.has_table('fm_teams'):
            TeamOwnership.__table__.create(bind=db.engine, checkfirst=True)
            QuickMatch.__table__.create(bind=db.engine, checkfirst=True)
            LineupPreference.__table__.create(bind=db.engine, checkfirst=True)
            ManagedClub.__table__.create(bind=db.engine, checkfirst=True)
            ClubTransaction.__table__.create(bind=db.engine, checkfirst=True)
            CompetitionSeason.__table__.create(bind=db.engine, checkfirst=True)
            MatchChallenge.__table__.create(bind=db.engine, checkfirst=True)
            from application.misc.demo_rosters import fill_empty_demo_rosters
            fill_empty_demo_rosters()
            PlayerAttributes.__table__.create(bind=db.engine, checkfirst=True)
            from application.misc.expanded_rosters import expand_rosters
            from application.misc.player_attributes import fill_missing_attributes
            expand_rosters()
            fill_missing_attributes()

    return app
