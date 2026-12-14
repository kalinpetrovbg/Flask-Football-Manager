import random
from application.misc.match_engine import Club, simulate, public_state


def test_timeline_and_visibility():
    frames = simulate(Club("Home", 60, 55, 60), Club("Away", 50, 50, 50), rng=random.Random(12))
    assert len(frames) == 90
    assert [f["minute"] for f in frames] == list(range(1, 91))
    assert public_state(frames, 0)["score"] == [0, 0]
    assert public_state(frames, 44.99)["minute"] == 44
    assert public_state(frames, 45)["minute"] == 45
    assert not public_state(frames, 89.99)["finished"]
    assert public_state(frames, 90)["finished"]
    assert public_state(frames, 150)["minute"] == 90
    for minute in range(91):
        current = public_state(frames, minute)
        assert all(e["minute"] <= minute for e in current["events"])
        assert sum(current["stats"]["possession"]) == 100
        assert all(g <= t <= s for g,t,s in zip(current["score"], current["stats"]["shots_on_target"], current["stats"]["shots"]))
        assert sum(e["kind"] == "goal" for e in current["events"]) == sum(current["score"])


def test_strength_changes_results():
    strong = Club("Strong", 85, 85, 85)
    weak = Club("Weak", 25, 25, 25)
    scores = [simulate(strong, weak, rng=random.Random(i))[-1]["score"] for i in range(100)]
    assert sum(s[0] for s in scores) > 2 * sum(s[1] for s in scores)


def test_named_events_and_final_ratings():
    from application.misc.match_engine import Player
    squad = tuple(Player(i, f"Player {i}", pos, 65, 65, 65) for i,pos in enumerate(["GK"]+["DEF"]*4+["MID"]*3+["ATT"]*3, 1))
    home = Club("Home", 65, 65, 65, players=squad)
    away = Club("Away", 50, 50, 50, players=squad)
    frames = simulate(home, away, rng=random.Random(12))
    assert public_state(frames, 89)["ratings"] == []
    result = public_state(frames, 90)
    assert len(result["ratings"][0]) == len(result["ratings"][1]) == 11
    assert len(result["scorers"]) == sum(result["score"])
    assert all(g["player"].startswith("Player") for g in result["scorers"])
    for side in range(2):
        assert sum(p["goals"] for p in result["ratings"][side]) == result["score"][side]
        assert all(1 <= p["rating"] <= 10 for p in result["ratings"][side])


def test_legacy_match_without_ratings_or_scorers():
    frames = simulate(Club("Home", 45, 45, 45), Club("Away", 45, 45, 45), rng=random.Random(12))
    for f in frames:
        f.pop("ratings", None)
        for event in f["events"]:
            event.pop("side", None)
    state = public_state(frames, 90)
    assert state["finished"] and state["ratings"] == [] and state["scorers"] == []


def test_fatigue_and_substitution_limits():
    from application.misc.match_engine import Player, MAX_SUBSTITUTIONS
    positions = ["GK"]*2+["DEF"]*6+["MID"]*6+["ATT"]*4
    squad = tuple(Player(i,f"P{i}",pos,65,65,65,{"stamina":20}) for i,pos in enumerate(positions,1))
    home = Club("Home",65,65,65,players=squad)
    away = Club("Away",65,65,65,players=squad)
    from application.misc.match_engine import select_eleven
    xi = select_eleven(home,"4-4-2")
    bench = tuple(p for p in squad if p not in xi)
    frames = simulate(home,away,tactic="high_press",rng=random.Random(44),home_lineup=xi,home_bench=bench,away_lineup=xi,away_bench=bench)
    result = public_state(frames,90)
    assert result["fitness"][0] < 100
    assert 0 < result["stats"]["substitutions"][0] <= MAX_SUBSTITUTIONS
    assert len(result["ratings"][0]) == 11+result["stats"]["substitutions"][0]
    active = {p.id for p in xi}
    used = set()
    for event in result["events"]:
        if event.get("side") != 0:
            continue
        if event["kind"] == "substitution":
            assert event["out_id"] in active and event["in_id"] not in active|used
            active.remove(event["out_id"])
            active.add(event["in_id"])
            used.add(event["in_id"])
        elif event["kind"] == "red_card":
            active.discard(event["player_id"])
        elif event["kind"] == "goal":
            assert event["player_id"] in active
    assert sum(p["minutes"] for p in result["ratings"][0]) <= 990


def test_knockout_extra_time_and_penalties_visibility():
    home=Club("Home",45,45,45)
    away=Club("Away",45,45,45)
    matches=[simulate(home,away,rng=random.Random(i),knockout=True) for i in range(80)]
    assert any(len(f)==90 for f in matches)
    extra=next(f for f in matches if len(f)==120)
    assert public_state(extra,89)["duration"]==90
    assert not public_state(extra,90)["finished"]
    assert public_state(extra,90)["duration"]==120
    assert not public_state(extra,119)["finished"]
    assert public_state(extra,120)["finished"]
    shootout=next(f for f in matches if f[-1].get("penalties"))
    assert public_state(shootout,119)["penalties"] is None
    final=public_state(shootout,120)
    assert final["penalties"][0]!=final["penalties"][1]
    assert final["score"][0]==final["score"][1]


def test_booking_metadata_matches_player_ratings():
    from application.misc.match_engine import Player
    from collections import Counter
    squad = tuple(Player(i, f"P{i}", pos, 65, 65, 65) for i,pos in enumerate(["GK"]+["DEF"]*4+["MID"]*4+["ATT"]*2, 1))
    clubs = (Club("Home",65,65,65,players=squad), Club("Away",65,65,65,players=squad))
    saw_yellow = saw_red = False
    for seed in range(100):
        frames = simulate(*clubs, rng=random.Random(seed))
        state = public_state(frames,90)
        cards = Counter((e["side"],e["player_id"],e["kind"]) for e in state["events"] if e["kind"] in {"card","red_card"})
        for side in range(2):
            for player in state["ratings"][side]:
                assert player["yellow_cards"] == cards[side,player["id"],"card"]
                assert player["red_cards"] == cards[side,player["id"],"red_card"]
                saw_yellow |= player["yellow_cards"] > 0
                saw_red |= player["red_cards"] > 0
        if saw_yellow and saw_red:
            break
    assert saw_yellow and saw_red
