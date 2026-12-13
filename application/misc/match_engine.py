"""Quick-match simulation, independent of HTTP and persistence.

The server creates a fixed timeline once. Only elapsed minutes are released.
Ratings are preliminary: clubs without roster data use neutral estimates.
"""
from dataclasses import dataclass
import random

MATCH_MINUTES = 90
FORMATIONS = {"4-4-2": (1.0, 1.0, 1.0), "4-3-3": (1.12, .96, .94), "4-5-1": (.88, 1.12, 1.04), "5-3-2": (.91, .94, 1.15)}
TACTICS = {"balanced": (1., 1., 1.), "attacking": (1.15, 1.02, .87), "defensive": (.86, .98, 1.16)}
STAT_NAMES = ("possession", "shots", "shots_on_target", "corners", "fouls", "yellow_cards")


@dataclass(frozen=True)
class Club:
    name: str
    attack: int
    middle: int
    defence: int
    estimated: bool = False

    @classmethod
    def from_team(cls, team):
        values = (team.attack, team.middle, team.defence)
        estimated = not any(values)
        return cls(team.name, *(45 if estimated else max(1, min(100, int(v or 0))) for v in values), estimated)


def simulate(home, away, formation="4-4-2", tactic="balanced", rng=None):
    rng = rng or random.Random()
    fm, tm = FORMATIONS[formation], TACTICS[tactic]
    h = [v * x * y for v, x, y in zip((home.attack, home.middle, home.defence), fm, tm)]
    a = [away.attack, away.middle, away.defence]
    clubs = (home, away)
    strength = (h, a)
    possession = max(.25, min(.75, (h[1] + 4) / (h[1] + a[1] + 4)))
    score = [0, 0]
    stats = {key: [0, 0] for key in STAT_NAMES}
    frames = []
    for minute in range(1, MATCH_MINUTES + 1):
        events = []
        side = 0 if rng.random() < possession else 1
        stats["possession"][side] += 1
        name = clubs[side].name
        attack, defence = strength[side][0], strength[1-side][2]
        chance = max(.09, min(.40, .20 * (attack + 20) / (defence + 20)))
        if rng.random() < chance:
            stats["shots"][side] += 1
            on_target = rng.random() < max(.20, min(.72, .45 * (attack + 25) / (defence + 25)))
            if on_target:
                stats["shots_on_target"][side] += 1
                goal = rng.random() < max(.12, min(.52, .31 * (attack + 25) / (defence + 25)))
                if goal:
                    score[side] += 1
                    text = rng.choice(("find the back of the net!", "score after a well-worked attack!", "finish brilliantly from inside the box!"))
                    events.append({"kind": "goal", "text": f"GOAL! {name} {text}"})
                else:
                    events.append({"kind": "save", "text": f"{name} force a save from the goalkeeper."})
            else:
                events.append({"kind": "miss", "text": f"{name} send a shot wide of the target."})
        elif rng.random() < .095:
            stats["corners"][side] += 1
            events.append({"kind": "corner", "text": f"{name} win a corner."})
        elif rng.random() < .12:
            foul_side = 1 - side
            stats["fouls"][foul_side] += 1
            foul_name = clubs[foul_side].name
            if rng.random() < .17:
                stats["yellow_cards"][foul_side] += 1
                events.append({"kind": "card", "text": f"Yellow card for {foul_name} after a foul."})
            else:
                events.append({"kind": "foul", "text": f"{foul_name} concede a free kick."})
        if minute == 45:
            events.append({"kind": "whistle", "text": f"Half-time. {score[0]}–{score[1]}."})
        if minute == 90:
            events.append({"kind": "whistle", "text": f"Full-time. {home.name} {score[0]}–{score[1]} {away.name}."})
        home_pct = round(stats["possession"][0] * 100 / minute)
        snapshot = {k: list(v) for k, v in stats.items()}
        snapshot["possession"] = [home_pct, 100-home_pct]
        frames.append({"minute": minute, "score": list(score), "stats": snapshot, "events": events})
    return frames


def public_state(frames, elapsed):
    minute = max(0, min(MATCH_MINUTES, int(elapsed)))
    frame = frames[minute-1] if minute else {"score": [0, 0], "stats": {key: [50, 50] if key == "possession" else [0, 0] for key in STAT_NAMES}}
    events = [{"minute": 0, "kind": "whistle", "text": "Kick-off! The match is underway."}]
    for item in frames[:minute]:
        events.extend({"minute": item["minute"], **event} for event in item["events"])
    return {"minute": minute, "finished": minute == MATCH_MINUTES, "score": frame["score"], "stats": frame["stats"], "events": events}
