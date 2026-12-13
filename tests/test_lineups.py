from collections import Counter
from types import SimpleNamespace
import pytest
from application.misc.lineups import auto_selection, validate_selection, requirements
from application.misc.match_engine import FORMATIONS


def squad():
    return [SimpleNamespace(id=i, position=pos, attack=i, middle=i, defence=i)
            for i,pos in enumerate(["GK"]*2+["DEF"]*6+["MID"]*6+["ATT"]*4,1)]


@pytest.mark.parametrize("formation", FORMATIONS)
def test_auto_selection(formation):
    players = squad()
    xi, bench = auto_selection(players, formation)
    starters, reserves = validate_selection(players, formation, xi, bench)
    assert Counter(p.position for p in starters) == requirements(formation)
    assert len(starters) == 11 and len(reserves) == 7
    assert len(set(xi+bench)) == 18


def test_incomplete_squad_rejected():
    players = squad()[:9]
    xi, bench = auto_selection(players, "4-4-2")
    with pytest.raises(ValueError):
        validate_selection(players, "4-4-2", xi, bench)
