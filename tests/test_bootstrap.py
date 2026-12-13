"""Smoke and authorization tests."""
import re
from application import db
from application.models import Teams, Users, Players, TeamOwnership
from werkzeug.security import check_password_hash


def csrf(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return re.search(rb'name="csrf_token" value="([^"]+)"', response.data).group(1).decode()


def post(client, path, data, token_path=None, **kwargs):
    return client.post(path, data={**data, "csrf_token": csrf(client, token_path or path)}, **kwargs)


def login(client, username):
    password = "test-only-password"
    assert post(client, "/signup.html", {"username": username, "password": password}).status_code == 302
    user = Users.query.filter_by(username=username).one()
    assert check_password_hash(user.password, password)
    assert user.password != password
    result = post(client, "/login.html", {"username": username, "password": password}, follow_redirects=True)
    assert result.status_code == 200
    assert username.encode() in result.data
    return user.id


def test_seeded_database(app):
    assert Teams.query.count() == 7


def test_signup_login_and_logout(client):
    login(client, "smoke-test-manager")
    assert client.get("/profile.html").status_code == 200
    assert client.get("/logout.html").status_code == 405
    assert post(client, "/logout.html", {}, token_path="/profile.html").status_code == 302
    assert client.get("/profile.html").status_code == 302


def test_blank_signup_rejected(client):
    assert post(client, "/signup.html", {"username": "", "password": ""}).status_code == 302
    assert Users.query.count() == 0


def test_missing_csrf_rejected(client):
    assert client.post("/signup.html", data={"username": "abc", "password": "test-only-password"}).status_code == 400
    assert Users.query.count() == 0


def test_team_ownership(client, app):
    owner_id = login(client, "owner-manager")
    response = post(client, "/build-team.html", {"name": "Owner FC", "league": "English Premier League"})
    assert response.status_code == 302
    team_id = Teams.query.filter_by(name="Owner FC").one().id
    assert db.session.get(TeamOwnership, team_id).user_id == owner_id
    path = f"/add-players/{team_id}.html"
    assert post(client, path, {"position": "GK"}).status_code == 302
    assert Players.query.filter_by(team_id=team_id).count() == 1
    other = app.test_client()
    login(other, "another-manager")
    assert post(other, "/existing.html", {"team_id": str(team_id)}).status_code == 302
    assert other.get(path).status_code == 403
    assert post(other, path, {"position": "ATT"}, token_path="/profile.html").status_code == 403
    assert Players.query.filter_by(team_id=team_id).count() == 1


def test_anonymous_cannot_edit(client):
    assert client.get("/build-team.html").status_code == 302
    assert client.get("/add-players/1.html").status_code == 302
