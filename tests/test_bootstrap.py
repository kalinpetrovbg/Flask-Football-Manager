"""Smoke and authorization tests."""
import re
import pytest
from application import create_app
from application import db
from application.models import Teams, Users, Players, TeamOwnership
from werkzeug.security import check_password_hash


@pytest.fixture
def app():
    # Keep request contexts independent, including Flask's CSRF and login caches.
    return create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:", "SECRET_KEY": "test-only-secret", "AUTO_INIT_DB": True, "TRUST_LOCAL_PROXY": False, "SESSION_COOKIE_SECURE": False})


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return re.search(rb'name="csrf_token" value="([^"]+)"', response.data).group(1).decode()


def post(client, path, data, token_path=None, **kwargs):
    return client.post(path, data={**data, "csrf_token": csrf(client, token_path or path)}, **kwargs)


def login(client, username):
    password = "test-only-password"
    assert post(client, "/signup.html", {"username": username, "password": password}).status_code == 302
    with client.application.app_context():
        user = Users.query.filter_by(username=username).one()
        assert check_password_hash(user.password, password)
        assert user.password != password
        user_id = user.id
    result = post(client, "/login.html", {"username": username, "password": password}, follow_redirects=True)
    assert result.status_code == 200
    assert username.encode() in result.data
    return user_id


def test_seeded_database(app):
    with app.app_context():
        assert Teams.query.count() == 11


def test_signup_login_and_logout(client):
    login(client, "smoke-test-manager")
    assert client.get("/profile.html").status_code == 200
    assert client.get("/logout.html").status_code == 405
    assert post(client, "/logout.html", {}, token_path="/profile.html").status_code == 302
    assert client.get("/profile.html").status_code == 302


def test_blank_signup_rejected(client):
    assert post(client, "/signup.html", {"username": "", "password": ""}).status_code == 302
    with client.application.app_context():
        assert Users.query.count() == 0


def test_missing_csrf_rejected(client):
    assert client.post("/signup.html", data={"username": "abc", "password": "test-only-password"}).status_code == 400
    with client.application.app_context():
        assert Users.query.count() == 0


def test_team_ownership(client, app):
    owner_id = login(client, "owner-manager")
    response = post(client, "/build-team.html", {"name": "Owner FC", "league": "English Premier League"})
    assert response.status_code == 302
    with app.app_context():
        team_id = Teams.query.filter_by(name="Owner FC").one().id
        assert db.session.get(TeamOwnership, team_id).user_id == owner_id
    path = f"/add-players/{team_id}.html"
    assert post(client, path, {"position": "GK"}).status_code == 302
    with app.app_context():
        assert Players.query.filter_by(team_id=team_id).count() == 1
    other = app.test_client()
    login(other, "another-manager")
    assert post(other, "/existing.html", {"team_id": str(team_id)}).status_code == 302
    assert other.get(path).status_code == 403
    assert post(other, path, {"position": "ATT"}, token_path="/profile.html").status_code == 403
    with app.app_context():
        assert Players.query.filter_by(team_id=team_id).count() == 1


def test_anonymous_cannot_edit(client):
    assert client.get("/build-team.html").status_code == 302
    assert client.get("/add-players/1.html").status_code == 302


def test_redesigned_pages(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"Club management" in home.data
    assert b"pythonmanager-logo.webp" in home.data
    assert b"Manchester United" in home.data
    assert b"Available clubs" in home.data
    assert b"v0.4.2" in home.data
    assert b"app.css" in home.data
    assert client.get("/static/app.css").status_code == 200
    for path in ("/login.html", "/signup.html"):
        assert csrf(client, path)


def test_match_clock_persistence_and_isolation(client, app, monkeypatch):
    from importlib import import_module
    from application.models import QuickMatch
    quick = import_module("application.pages.quick_game")
    clock = [1000.0]
    monkeypatch.setattr(quick, "time", type("Clock", (), {"time": staticmethod(lambda: clock[0])}))
    login(client, "match-manager")
    with app.app_context():
        home = Teams.query.filter_by(name="Barcelona").one().id
        away = Teams.query.filter_by(name="Arsenal").one().id
    assert post(client, "/existing.html", {"team_id": str(home)}).status_code == 302
    assert post(client, "/choose-opponent.html", {"team_id": str(home)}).status_code == 400
    assert post(client, "/choose-opponent.html", {"team_id": str(away)}).status_code == 302
    response = post(client, "/matches/start", {"formation": "4-3-3", "tactic": "attacking"}, token_path="/lineup.html")
    assert response.status_code == 302
    path = response.location
    assert client.get(path).status_code == 200
    assert client.get(path + "/state").json["score"] == [0, 0]
    assert client.get(path + "/state").headers["Cache-Control"] == "no-store"
    duplicate = post(client, "/matches/start", {}, token_path="/lineup.html")
    assert duplicate.location == path
    clock[0] += 45
    assert client.get(path + "/state").json["minute"] == 45
    assert b"Half-time" in client.get(path).data
    clock[0] += 44.99
    assert not client.get(path + "/state").json["finished"]
    clock[0] += .02
    assert client.get(path + "/state").json["finished"]
    assert len(client.get(path + "/state").json["ratings"][0]) == 11
    assert b"Match report" in client.get(path).data
    assert b"Barcelona" in client.get("/matches").data
    other = app.test_client()
    login(other, "other-manager")
    assert other.get(path).status_code == 404
    assert other.get(path + "/state").status_code == 404
    with app.app_context():
        assert QuickMatch.query.count() == 1


def test_squad_navigation(client, app):
    assert client.get("/squad.html").status_code == 302
    login(client, "squad-manager")
    assert client.get("/squad.html").location.endswith("/select-team.html")
    with app.app_context():
        team_id = Teams.query.filter_by(name="Barcelona").one().id
        assert Players.query.filter_by(team_id=team_id).count() == 18
    assert post(client, "/existing.html", {"team_id": str(team_id)}).status_code == 302
    page = client.get("/squad.html", follow_redirects=True)
    assert page.status_code == 200
    assert b"First team" in page.data
    assert b"Busquets" in page.data
    assert b"Add players" not in page.data
