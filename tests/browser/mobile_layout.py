"""Real Chromium regression: mobile viewport, not just CSS string assertions."""
from threading import Thread
import re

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
    lineup = client.get("/lineup.html")
    csrf = re.search(rb'name="csrf_token" value="([^"]+)"', lineup.data).group(1).decode()
    match = client.post("/matches/start", data={"formation":"4-4-2","csrf_token":csrf})
    assert match.status_code == 302 and match.location.startswith("/matches/")
    match_path = match.location
    server = make_server("127.0.0.1", 0, app)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    paths = ["/", "/profile.html", "/career", "/transfers?position=GK",
             "/lineup.html", "/competitions", "/multiplayer.html",
             f"/team/{tid}.html", f"/player/{pid}.html", "/choose-opponent.html",
             "/existing.html", "/quick-game.html", match_path]
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (320, 360, 384, 412, 1024, 1280, 1920):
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
                    if not mobile:
                        # The full-width blue background must not stretch its inner navigation.
                        nav = page.locator(".pm-nav").bounding_box()
                        header = page.locator(".pm-header-inner").bounding_box()
                        main = page.locator(".pm-main").bounding_box()
                        footer = page.locator(".pm-footer").bounding_box()
                        assert nav and header and main and footer
                        assert abs(nav["width"]-min(width,1120)) <= 1, (width,path,nav)
                        for box in (header, main, footer):
                            assert abs(nav["x"]-box["x"]) <= 1, (width,path,nav,box)
                            assert abs(nav["width"]-box["width"]) <= 1
                        assert abs(nav["x"]+nav["width"]/2-width/2) <= 1
                        if width >= 1280:
                            assert page.locator(".pm-nav").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
                    if mobile and path == "/profile.html":
                        assert page.locator("#club-finances").is_visible()
                        assert page.locator(".pm-club-transactions").evaluate(
                            "(e)=>e.scrollWidth<=e.parentElement.clientWidth+1")
                        assert page.locator(".pm-nav").evaluate("(e)=>e.scrollWidth>e.clientWidth")
                        assert page.locator(".pm-nav").evaluate("(e)=>{e.scrollLeft=200;return e.scrollLeft>0}")
                    if mobile and path == "/lineup.html":
                        tables = page.locator(".pm-lineup-table")
                        assert tables.count() == 4
                        for table in tables.all():
                            assert table.evaluate("(e)=>e.parentElement.scrollWidth<=e.parentElement.clientWidth+1"), (width, table.evaluate("(e)=>({table:e.getBoundingClientRect().width, parent:e.parentElement.clientWidth, scroll:e.parentElement.scrollWidth})"))
                        assert page.locator(".pm-rating-compact").first.is_visible()
                        # Every checkbox and its touch target must fit inside the viewport.
                        for control in page.locator(".pm-lineup-touch").all():
                            box = control.bounding_box()
                            assert box and box["x"] >= 0 and box["x"]+box["width"] <= width+1
                            assert box["width"] >= 44 and box["height"] >= 44
                        # Swap goalkeepers using only touch on labels, no horizontal scroll.
                        keepers = page.locator('[data-position="GK"] [data-player]')
                        first = keepers.filter(has=page.locator('input[name="starter"]:checked')).first
                        second = keepers.filter(has=page.locator('input[name="reserve"]:checked')).first
                        # Resolve rows before modifying their checked state.
                        first_id = first.get_attribute("data-player")
                        second_id = second.get_attribute("data-player")
                        first = page.locator(f'[data-player="{first_id}"]')
                        second = page.locator(f'[data-player="{second_id}"]')
                        second.locator(".pm-lineup-touch").nth(0).tap()
                        assert second.locator('input[name="starter"]').is_checked()
                        assert not second.locator('input[name="reserve"]').is_checked()
                        first.locator(".pm-lineup-touch").nth(1).tap()
                        assert first.locator('input[name="reserve"]').is_checked()
                        assert not first.locator('input[name="starter"]').is_checked()
                        assert page.locator("#lineup-count").inner_text() == "11/11 starters · 7/7 reserves"
                        assert page.locator('button[formaction="/lineup/save"]').is_enabled()
                    if path == match_path:
                        fitness = page.locator(".pm-fitness")
                        assert fitness.is_visible()
                        home = page.locator("#fitness-home").bounding_box()
                        away = page.locator("#fitness-away").bounding_box()
                        label = fitness.locator("span").bounding_box()
                        stat = page.locator('[data-stat="possession"]')
                        home_stat = stat.locator("[data-home]").bounding_box()
                        away_stat = stat.locator("[data-away]").bounding_box()
                        assert home["x"] < label["x"] < away["x"]
                        assert abs(home["x"]-home_stat["x"]) <= 1
                        assert abs(away["x"]+away["width"]-away_stat["x"]-away_stat["width"]) <= 1
                        assert abs(home["y"]-away["y"]) <= 1
                        assert page.locator('[data-stat="yellow_cards"] .pm-card-yellow').is_visible()
                        assert page.locator('[data-stat="red_cards"] .pm-card-red').is_visible()
                    if mobile and path.startswith("/transfers"):
                        assert page.locator(".pm-squad-scroll").evaluate(
                            "(e)=>{e.scrollLeft=100;return e.scrollLeft>0}")
                context.close()
            # The signed-out home page must use exactly the same centered navigation.
            anonymous = browser.new_context(viewport={"width":1920,"height":1080})
            page = anonymous.new_page()
            page.goto(base + "/")
            assert page.get_by_role("link", name="Log in", exact=True).is_visible()
            assert page.locator(".pm-nav").evaluate("(e)=>Math.abs(e.getBoundingClientRect().left-(innerWidth-1120)/2)<=1 && e.scrollWidth<=e.clientWidth+1")
            anonymous.close()
            # Stop the real HTTP server rather than emulating offline on the page:
            # Chromium can leave service-worker network requests online in emulation.
            context = browser.new_context(viewport={"width":360,"height":800}, is_mobile=True, has_touch=True)
            context.add_cookies([{"name":"session","value":client.get_cookie("session").value,"url":base}])
            page = context.new_page()
            page.goto(base + "/profile.html")
            page.wait_for_function("navigator.serviceWorker.controller !== null")
            assert page.locator("#club-finances").is_visible()
            assert page.evaluate("""async () => {
                const cache = await caches.open("pythonmanager-offline-v1");
                const keys = await cache.keys();
                return keys.length === 1 && new URL(keys[0].url).pathname === "/offline.html";
            }""")
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
            page.goto(base + "/profile.html?offline=1")
            assert page.get_by_role("heading", name="You're offline").is_visible()
            assert not page.locator("#club-finances").count()
            context.close()
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=5)
