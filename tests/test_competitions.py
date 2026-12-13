from application.misc.competitions import league_rounds, standings, complete_round
from types import SimpleNamespace


def test_round_robin():
    rounds=league_rounds(list(range(10)))
    assert len(rounds)==9
    pairs=[tuple(sorted(p)) for round_ in rounds for p in round_]
    assert len(pairs)==len(set(pairs))==45
    assert all(len({i for p in round_ for i in p})==10 for round_ in rounds)


def test_cup_elimination_finishes_bracket():
    season=SimpleNamespace(id=1,team_id=1,kind="cup",finished=False,pending_match_id=1,
                           data={"round":0,"clubs":list(range(1,9)),"rounds":[[[1,2],[3,4],[5,6],[7,8]]],"results":[]})
    complete_round(season,[0,1],lambda *args:[1,0])
    assert season.finished and season.pending_match_id is None
    assert len(season.data["results"])==7
    assert season.data["champion"]!=1


def test_points_and_goal_difference():
    result=standings({"clubs":[1,2],"results":[{"clubs":[1,2],"score":[3,1]}]})
    assert result[0]["id"]==1 and result[0]["points"]==3 and result[0]["gf"]==3
