"""Real Chromium regression: mobile viewport, not just CSS string assertions."""
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from application import create_app, db
from application.misc.career import activate
from application.models import Teams, Users, Players


def test_mobile_layout(tmp_path):
    app = create_app({
        "TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'mobile.db'}",
        "SECRET_KEY": "test-only", "AUTO_INIT_DB": True, "TRUST_LOCAL_PROXY": False,
        "SESSION_COOKIE_SECURE": False,
    })
    with app.app_context():
        team = Teams.query.filter_by(name="Arsenal").one()
        opponent = Teams.query.filter_by(name="Barcelona").one()
        user = Users(username="mobile-manager", team_id=team.id)
        db.session.add(user)
        db.session.flush()
        activate(user.id, team)
        uid, tid, oid = user.id, team.id, opponent.id
        pid = Players.query.filter_by(team_id=tid).first().id
        db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(uid)
        session["_fresh"] = True
        session["opp_id"] = oid
    server = make_server("127.0.0.1", 0, app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    paths = ["/", "/profile.html", "/career", "/transfers?position=GK",
             "/lineup.html", "/competitions", "/multiplayer.html",
             f"/team/{tid}.html", f"/player/{pid}.html", "/choose-opponent.html",
             "/existing.html", "/quick-game.html"]
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (320, 360, 384, 412, 1280):
                mobile = width < 720
                context = browser.new_context(viewport={"width": width, "height": 800},
                                              is_mobile=mobile, has_touch=mobile,
                                              device_scale_factor=3 if mobile else 1)
                context.add_cookies([{"name": "session", "value": client.get_cookie("session").value,
                                      "url": base}])
                page = context.new_page()
                for path in paths:
                    response = page.goto(base + path)
                    assert response.status == 200 and page.url == base + path
                    # Disable the root safety guard to catch real layout overflow.
                    page.add_style_tag(content="html,body{overflow-x:visible!important}")
                    metrics = page.evaluate("""() => ({
                      viewport: document.documentElement.clientWidth,
                      root: document.documentElement.scrollWidth,
                      body: document.body.scrollWidth,
                      offenders: [...document.querySelectorAll('body *')].filter(e => {
                        const b=e.getBoundingClientRect();
                        return b.width && b.right > innerWidth+1 && !e.closest('.pm-squad-scroll,.pm-nav,.main-content,.center-content,.box,.top,.pm-ratings-columns');
                      }).slice(0,8).map(e=>e.className)
                    })""")
                    assert metrics["root"] <= width+1 and metrics["body"] <= width+1, (width,path,metrics)
                    if mobile and path == "/profile.html":
                        assert page.locator("#club-finances").is_visible()
                        assert page.locator(".pm-club-transactions").evaluate(
                            "(e)=>e.scrollWidth<=e.parentElement.clientWidth+1")
                        assert page.locator(".pm-nav").evaluate("(e)=>e.scrollWidth>e.clientWidth")
                        assert page.locator(".pm-nav").evaluate("(e)=>{e.scrollLeft=200;return e.scrollLeft>0}")
                    if mobile and path.startswith("/transfers"):
                        assert page.locator(".pm-squad-scroll").evaluate(
                            "(e)=>{e.scrollLeft=100;return e.scrollLeft>0}")
                context.close()
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=5)
