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
