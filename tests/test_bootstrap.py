"""Smoke tests for the application factory and authentication."""
from application import db
from application.models import Teams, Users
from werkzeug.security import check_password_hash


def test_seeded_database(app):
    assert Teams.query.count() == 7


def test_signup_login_and_logout(client):
    assert client.get("/signup.html").status_code == 200
    response = client.post(
        "/signup.html",
        data={"username": "smoke-test-manager", "password": "test-only-password"},
    )
    assert response.status_code in (200, 302)
    user = Users.query.filter_by(username="smoke-test-manager").one()
    assert check_password_hash(user.password, "test-only-password")
    assert user.password != "test-only-password"

    response = client.post(
        "/login.html",
        data={"username": "smoke-test-manager", "password": "test-only-password"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"smoke-test-manager" in response.data
    assert client.get("/profile.html").status_code == 200
    assert client.get("/logout.html").status_code == 302
    assert client.get("/profile.html").status_code == 302


def test_blank_signup_rejected(client):
    response = client.post("/signup.html", data={"username": "", "password": ""})
    assert response.status_code == 302
    assert Users.query.count() == 0
