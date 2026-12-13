from application.misc.demo_rosters import fill_empty_demo_rosters
from application.models import Players, Teams

def test_roster_seed_is_idempotent(app):
    before = Players.query.count()
    assert fill_empty_demo_rosters() == 0
    assert Players.query.count() == before
    for name in ("Barcelona", "Real Madrid", "Juventus", "Roma"):
        team = Teams.query.filter_by(name=name).one()
        assert Players.query.filter_by(team_id=team.id).count() == 11
        assert team.overall > 0
