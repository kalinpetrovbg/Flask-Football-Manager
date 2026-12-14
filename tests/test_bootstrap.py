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
    assert home.data.count(b"v1.1.0") == 1
    assert b'id="release-marker"' not in home.data
    assert b'<span>v1.1.0</span>' in home.data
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
    assert len(client.get(path + "/state").json["ratings"][0]) >= 11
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
    assert b"Your private squad" in page.data
    assert b"Busquets" in page.data
    assert b"Add players" not in page.data


def test_manual_lineup_persistence_validation_and_match(client, app, monkeypatch):
    from importlib import import_module
    from application.models import LineupPreference, QuickMatch
    from application.misc.lineups import auto_selection
    quick = import_module("application.pages.quick_game")
    clock = [2000.0]
    monkeypatch.setattr(quick, "time", type("Clock", (), {"time": staticmethod(lambda: clock[0])}))
    uid = login(client, "manual-manager")
    with app.app_context():
        home = Teams.query.filter_by(name="Barcelona").one().id
        away = Teams.query.filter_by(name="Arsenal").one().id
        players = Players.query.filter_by(team_id=home).all()
        starters, bench = auto_selection(players, "4-3-3")
        # Choose the reserve goalkeeper as starter instead.
        gk = next(p.id for p in players if p.position == "GK" and p.id in starters)
        reserve_gk = next(p.id for p in players if p.position == "GK" and p.id in bench)
        starters[starters.index(gk)] = reserve_gk
        bench[bench.index(reserve_gk)] = gk
        foreign = Players.query.filter_by(team_id=away).first().id
    assert post(client, "/existing.html", {"team_id": str(home)}).status_code == 302
    assert b"Starting XI" in client.get("/lineup.html").data
    payload = {"selection_mode": "manual", "team_id": str(home), "formation": "4-3-3", "tactic": "defensive", "starter": [str(i) for i in starters], "reserve": [str(i) for i in bench]}
    for bad in ({**payload, "starter": [str(foreign)]+payload["starter"][1:]},
                {**payload, "starter": [payload["starter"][1]]+payload["starter"][1:]},
                {**payload, "reserve": payload["reserve"][:-1]},
                {**payload, "formation": "4-5-1"}):
        response = post(client, "/lineup/save", bad, token_path="/lineup.html", follow_redirects=True)
        assert response.status_code == 200
        with app.app_context():
            assert db.session.get(LineupPreference, (uid, home)) is None
    response = post(client, "/lineup/save", payload, token_path="/lineup.html", follow_redirects=True)
    assert b"Lineup saved." in response.data
    with app.app_context():
        saved = db.session.get(LineupPreference, (uid, home))
        assert set(saved.starter_ids) == set(starters)
        assert set(saved.bench_ids) == set(bench)
    assert post(client, "/choose-opponent.html", {"team_id": str(away)}).status_code == 302
    response = post(client, "/matches/start", payload, token_path="/lineup.html")
    path = response.location
    assert client.get(path).status_code == 200
    assert b"Starting lineups" in client.get(path).data
    clock[0] += 90
    state = client.get(path + "/state").json
    assert set(starters) <= {p["id"] for p in state["ratings"][0]} <= set(starters+bench)
    assert all(g["player_id"] in starters+bench for g in state["events"] if g["kind"] == "goal" and g.get("side") == 0)
    with app.app_context():
        match = QuickMatch.query.filter_by(user_id=uid).one()
        assert {p["id"] for p in match.home["bench"]} == set(bench)
    other = app.test_client()
    other_uid = login(other, "different-lineup-manager")
    assert post(other, "/existing.html", {"team_id": str(home)}).status_code == 302
    with app.app_context():
        assert db.session.get(LineupPreference, (other_uid, home)) is None


def test_private_career_transfer_and_ledger(client,app):
    from application.models import ManagedClub,ClubTransaction
    from application.misc.career import START_BUDGET, fee
    u1=login(client,"career-manager")
    with app.app_context():
        team=Teams.query.filter_by(name="Barcelona").one().id
        candidate=Players.query.filter_by(last_name="Salah").one()
        pid,price=candidate.id,fee(candidate)
    assert post(client,"/existing.html",{"team_id":str(team)}).status_code==302
    assert b"30,000,000" in client.get("/career").data
    other=app.test_client()
    u2=login(other,"other-career")
    assert post(other,"/existing.html",{"team_id":str(team)}).status_code==302
    payload={"team_id":str(team),"player_id":str(pid)}
    assert post(client,"/transfers/buy",payload,token_path="/transfers").status_code==302
    assert post(client,"/transfers/buy",payload,token_path="/transfers").status_code==302
    with app.app_context():
        c1=db.session.get(ManagedClub,(u1,team))
        c2=db.session.get(ManagedClub,(u2,team))
        assert len(c1.player_ids)==19 and pid in c1.player_ids
        assert len(c2.player_ids)==18 and pid not in c2.player_ids
        assert c1.balance==START_BUDGET-price
        assert c2.balance==START_BUDGET
        assert Players.query.filter_by(team_id=team).count()==18
        assert ClubTransaction.query.filter_by(user_id=u1).count()==2
    assert b"Salah" in client.get("/squad.html",follow_redirects=True).data
    assert b"Salah" not in other.get("/squad.html",follow_redirects=True).data
    assert post(client,"/transfers/sell",payload,token_path="/career").status_code==302
    with app.app_context():
        c1=db.session.get(ManagedClub,(u1,team))
        assert len(c1.player_ids)==18 and c1.balance==START_BUDGET-price+price*60//100


def test_competitive_round_does_not_change_budget(client,app,monkeypatch):
    from importlib import import_module
    from application.models import CompetitionSeason,ClubTransaction,ManagedClub
    clock=[4000.]
    fake=type("Clock",(),{"time":staticmethod(lambda:clock[0])})
    monkeypatch.setattr(import_module("application.pages.quick_game"),"time",fake)
    monkeypatch.setattr(import_module("application.pages.play_cup"),"time",fake)
    uid=login(client,"league-manager")
    with app.app_context():
        team=Teams.query.filter_by(name="Barcelona").one().id
    post(client,"/existing.html",{"team_id":str(team)})
    response=post(client,"/competitions/start",{"kind":"league"},token_path="/competitions")
    path=response.location
    sid=int(path.rsplit("/",1)[1])
    assert client.get(path).status_code==200
    assert post(client,path+"/prepare",{},token_path=path).status_code==302
    response=post(client,"/matches/start",{"formation":"4-4-2","competition_id":str(sid)},token_path="/lineup.html")
    match_path=response.location
    assert match_path.startswith("/matches/")
    assert post(client,path+"/complete",{},token_path=path).location==match_path
    with app.app_context():
        assert ClubTransaction.query.filter_by(user_id=uid).count()==1
    clock[0]+=90
    assert post(client,path+"/complete",{},token_path=path).status_code==302
    assert post(client,path+"/complete",{},token_path=path).status_code==302
    with app.app_context():
        season=db.session.get(CompetitionSeason,sid)
        assert season.data["round"]==1 and len(season.data["results"])==5
        assert season.pending_match_id is None
        assert ClubTransaction.query.filter_by(user_id=uid).count()==1
        assert db.session.get(ManagedClub,(uid,team)).balance==30_000_000
    assert b"League table" in client.get(path).data
    other=app.test_client()
    login(other,"league-other")
    assert other.get(path).status_code==404


def test_shared_multiplayer_match(client,app,monkeypatch):
    from importlib import import_module
    from application.models import MatchChallenge,QuickMatch
    clock=[5000.]
    fake=type("Clock",(),{"time":staticmethod(lambda:clock[0])})
    monkeypatch.setattr(import_module("application.pages.quick_game"),"time",fake)
    monkeypatch.setattr(import_module("application.pages.multiplayer"),"time",fake)
    uid=login(client,"challenger")
    other=app.test_client()
    vid=login(other,"challenged")
    with app.app_context():
        home=Teams.query.filter_by(name="Barcelona").one().id
        away=Teams.query.filter_by(name="Arsenal").one().id
    post(client,"/existing.html",{"team_id":str(home)})
    post(other,"/existing.html",{"team_id":str(away)})
    post(other,"/lineup/save",{"formation":"4-3-3","tactic":"high_press"},token_path="/lineup.html")
    for _ in range(2):
        assert post(client,"/multiplayer/challenge",{"username":"challenged"},token_path="/multiplayer.html").status_code==302
    with app.app_context():
        row=MatchChallenge.query.one()
        cid=row.id
    url=f"/multiplayer/challenge/{cid}/accept"
    assert post(client,url,{},token_path="/multiplayer.html").status_code==403
    response=post(other,url,{},token_path="/multiplayer.html")
    path=response.location
    assert path.startswith("/matches/")
    assert post(other,url,{},token_path="/multiplayer.html").location==path
    assert client.get(path).status_code==other.get(path).status_code==200
    assert client.get(path+"/state").json==other.get(path+"/state").json
    clock[0]+=90
    assert client.get(path+"/state").json==other.get(path+"/state").json
    assert client.get(path+"/state").json["finished"]
    assert b"Multiplayer" in other.get("/matches").data
    third=app.test_client()
    login(third,"outside-manager")
    assert third.get(path).status_code==404
    assert third.get(path+"/state").status_code==404
    with app.app_context():
        match=QuickMatch.query.one()
        assert match.away["tactic"]=="high_press"
        assert match.away["formation"]=="4-3-3"


def test_mini_cup_full_round_flow(client,app,monkeypatch):
    from importlib import import_module
    from application.models import CompetitionSeason,QuickMatch,ManagedClub
    from application.misc.match_engine import simulate
    import random
    clock=[6000.]
    fake=type("Clock",(),{"time":staticmethod(lambda:clock[0])})
    quick=import_module("application.pages.quick_game")
    monkeypatch.setattr(quick,"time",fake)
    monkeypatch.setattr(import_module("application.pages.play_cup"),"time",fake)
    # Choose reproducible real engine outcomes, not fabricated match frames.
    def controlled(*args,**kwargs):
        assert kwargs["knockout"]
        for seed in range(300):
            frames=simulate(*args,**kwargs,rng=random.Random(seed))
            if len(frames)==120 and frames[-1].get("penalties",[0,0])[0]>frames[-1].get("penalties",[0,0])[1]:
                return frames
        raise AssertionError("No winning shootout found")
    monkeypatch.setattr(quick,"simulate",controlled)
    uid=login(client,"mini-cup-manager")
    with app.app_context():
        team=Teams.query.filter_by(name="Barcelona").one().id
    post(client,"/existing.html",{"team_id":str(team)})
    assert b"Mini Cup" in client.get("/competitions").data
    path=post(client,"/competitions/start",{"kind":"mini_cup"},token_path="/competitions").location
    sid=int(path.rsplit("/",1)[1])
    for round_number in range(2):
        post(client,path+"/prepare",{},token_path=path)
        assert b"Opponent scouting" in client.get("/lineup.html").data
        match_path=post(client,"/matches/start",{"formation":"4-4-2","competition_id":str(sid)},token_path="/lineup.html").location
        clock[0]+=90
        assert not client.get(match_path+"/state").json["finished"]
        assert post(client,path+"/complete",{},token_path=path).location==match_path
        clock[0]+=30
        assert client.get(match_path+"/state").json["finished"]
        post(client,path+"/complete",{},token_path=path)
        with app.app_context():
            season=db.session.get(CompetitionSeason,sid)
            assert season.data["round"]==round_number+1
    with app.app_context():
        season=db.session.get(CompetitionSeason,sid)
        assert season.finished and season.data["champion"]==team
        assert len(season.data["results"])==3
        assert db.session.get(ManagedClub,(uid,team)).balance==30_000_000
    assert b"Champion:" in client.get(path).data


@pytest.mark.parametrize("shape,counts",[("4-4-2",[1,4,4,2]),("4-3-3",[1,4,3,3]),("4-5-1",[1,4,5,1]),("5-3-2",[1,5,3,2])])
def test_lineup_formation_metadata(client,app,shape,counts):
    import json
    from application.misc.lineups import POSITIONS
    login(client,"formation-manager")
    with app.app_context():
        team=Teams.query.filter_by(name="Barcelona").one().id
    post(client,"/existing.html",{"team_id":str(team)})
    response=client.get("/lineup.html?formation="+shape)
    assert response.status_code==200
    html=response.data.decode()
    match=re.search(r'<option value="'+shape+r'" data-requirements=\'([^\']+)\'',html)
    assert match
    assert json.loads(match.group(1))==dict(zip(POSITIONS,counts))
    for pos,count in zip(POSITIONS,counts):
        assert f'data-position="{pos}" data-required="{count}"' in html
    assert 'name="formation" value="'+shape+'"' in html
    assert "lineup.js?v=102" in html


def test_my_club_finances_are_private_and_follow_transfers(client, app):
    from application.misc.career import fee
    from application.models import ManagedClub
    uid = login(client, "finance-manager")
    assert b'id="club-transfer-budget"' not in client.get("/profile.html").data
    with app.app_context():
        team = Teams.query.filter_by(name="Arsenal").one().id
        player = Players.query.filter_by(last_name="Salah").one()
        pid, price = player.id, fee(player)
    post(client, "/existing.html", {"team_id": str(team)})
    page = client.get("/profile.html")
    assert b"Finances" in page.data and b"30,000,000" in page.data
    payload = {"team_id": str(team), "player_id": str(pid)}
    post(client, "/transfers/buy", payload, token_path="/transfers")
    page = client.get("/profile.html")
    assert f'€{30_000_000-price:,}'.encode() in page.data
    assert b"Signed Mohamed Salah" in page.data
    other = app.test_client()
    login(other, "finance-other")
    post(other, "/existing.html", {"team_id": str(team)})
    page = other.get("/profile.html")
    assert b"30,000,000" in page.data
    assert b"Signed Mohamed Salah" not in page.data
    post(client, "/transfers/sell", payload, token_path="/career")
    page = client.get("/profile.html")
    assert b"Sold Mohamed Salah" in page.data
    assert f'€{30_000_000-price+price*60//100:,}'.encode() in page.data


def test_transfer_sorting_preserves_filters(client, app):
    from application.misc.career import fee
    from urllib.parse import parse_qs, urlparse
    login(client, "sorting-manager")
    with app.app_context():
        team_id = Teams.query.filter_by(name="Arsenal").one().id
        names = {t.id:t.name for t in Teams.query.all()}
        records = {p.id: {"price":fee(p), "player":f"{p.first_name or ''} {p.last_name or ''}".strip().lower(),
                          "club":names[p.team_id].lower(), "position":p.position}
                   for p in Players.query.all() if p.team_id != team_id}
    post(client, "/existing.html", {"team_id":str(team_id)})
    def ids(response):
        assert response.status_code == 200
        return [int(i) for i in re.findall(rb'data-market-player="(\d+)"', response.data)]
    for key in ("player", "club", "position", "price"):
        for direction in ("asc","desc"):
            page = client.get("/transfers", query_string={"sort":key,"direction":direction})
            result = ids(page)
            assert result
            values = [records[i][key] for i in result]
            # SQLite lower() is ASCII-only; compare its actual case-folding semantics.
            if key == "player":
                with app.app_context():
                    values = [db.session.execute(db.select(db.func.lower(db.func.trim(db.func.coalesce(Players.first_name,"") + " " + db.func.coalesce(Players.last_name,"")))).where(Players.id==i)).scalar_one() for i in result]
            assert values == sorted(values, reverse=direction=="desc")
            assert f'aria-sort="{"ascending" if direction=="asc" else "descending"}"'.encode() in page.data
    page = client.get("/transfers?q=&position=GK&sort=price&direction=desc")
    result = ids(page)
    assert result and all(records[i]["position"]=="GK" for i in result)
    assert [records[i]["price"] for i in result] == sorted((records[i]["price"] for i in result), reverse=True)
    assert b'name="sort" value="price"' in page.data
    assert b'name="direction" value="desc"' in page.data
    filtered = ids(client.get("/transfers?q=Neuer&position=GK&sort=price&direction=desc"))
    assert filtered and set(filtered)<=set(result)
    assert ids(client.get("/transfers?sort=bad&direction=bad")) == ids(client.get("/transfers"))
    response = post(client, "/transfers/buy", {"team_id":str(team_id),"player_id":str(result[0]),
        "q":"","position":"GK","sort":"price","direction":"desc"}, token_path="/transfers")
    assert response.status_code == 302
    args = parse_qs(urlparse(response.location).query)
    assert args["position"]==["GK"] and args["sort"]==["price"] and args["direction"]==["desc"]


def test_pwa_public_resources(client, app):
    from PIL import Image
    from io import BytesIO
    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200 and manifest.mimetype == "application/manifest+json"
    assert manifest.json["display"] == "standalone"
    assert manifest.json["scope"] == "/" and manifest.json["start_url"] == "/"
    for icon in manifest.json["icons"]:
        response = client.get(icon["src"])
        assert response.status_code == 200 and response.mimetype == "image/png"
        size = int(icon["sizes"].split("x")[0])
        assert Image.open(BytesIO(response.data)).size == (size,size)
    assert client.get("/app-icon/12.png").status_code == 404
    sw = client.get("/sw.js")
    assert sw.mimetype == "application/javascript"
    assert sw.headers["Service-Worker-Allowed"] == "/"
    assert "no-cache" in sw.headers["Cache-Control"]
    assert client.get("/offline.html").status_code == 200
    assert client.get("/.well-known/assetlinks.json").json == []
    app.config["ANDROID_SHA256_CERT_FINGERPRINTS"] = ",".join([":".join(["AB"]*32), "not-a-fingerprint"])
    links = client.get("/.well-known/assetlinks.json").json
    assert links[0]["target"]["package_name"] == "com.kalinpetrov.pythonmanager"
    assert links[0]["target"]["sha256_cert_fingerprints"] == [":".join(["AB"]*32)]
    assert b'rel="manifest"' in client.get("/").data
