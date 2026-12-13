from application.misc.demo_rosters import fill_empty_demo_rosters
from application.misc.expanded_rosters import DEMO_CLUB_NAMES, expand_rosters
from application.misc.player_attributes import fill_missing_attributes, GROUPS
from application.models import Players, Teams, PlayerAttributes
from collections import Counter


def test_catalog_and_attributes_are_idempotent(app):
    before = Players.query.count()
    assert fill_empty_demo_rosters() == 0
    assert expand_rosters() == 0
    assert fill_missing_attributes() == 0
    assert Players.query.count() == before == 180
    for name in DEMO_CLUB_NAMES:
        team = Teams.query.filter_by(name=name).one()
        roster = Players.query.filter_by(team_id=team.id).all()
        assert len(roster) == 18
        count = Counter(p.position for p in roster)
        assert count["GK"] == 2 and count["DEF"] >= 5 and count["MID"] >= 5 and count["ATT"] >= 3
        assert team.overall > 0
    assert PlayerAttributes.query.count() == before
    for profile in PlayerAttributes.query.all():
        assert set(profile.skills) == {key for keys in GROUPS.values() for key in keys}
        assert len(profile.skills) == 20
        assert all(1 <= val <= 99 for val in profile.skills.values())


def test_player_profile(client):
    player = Players.query.filter_by(last_name="Busquets").one()
    page = client.get(f"/player/{player.id}.html")
    assert page.status_code == 200
    assert b"Finishing" in page.data and b"Stamina" in page.data
    assert client.get("/player/999999.html").status_code == 404
