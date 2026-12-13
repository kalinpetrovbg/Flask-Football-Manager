"""Quick-match simulation, independent of HTTP and persistence.

The server creates a fixed timeline once. Only elapsed minutes are released.
Ratings are preliminary: clubs without roster data use neutral estimates.
"""
from dataclasses import dataclass, field
import random

MATCH_MINUTES = 90
FORMATIONS = {"4-4-2": (1.0, 1.0, 1.0), "4-3-3": (1.12, .96, .94), "4-5-1": (.88, 1.12, 1.04), "5-3-2": (.91, .94, 1.15)}
TACTICS = {"balanced": (1., 1., 1.), "attacking": (1.15, 1.02, .87), "defensive": (.86, .98, 1.16)}
STAT_NAMES = ("possession", "shots", "shots_on_target", "corners", "fouls", "yellow_cards")


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    position: str
    attack: int
    middle: int
    defence: int

    skills: dict = field(default_factory=dict)

    def skill(self, name, fallback):
        return self.skills.get(name, fallback)

    @classmethod
    def from_record(cls, p, skills=None):
        return cls(p.id, " ".join(x for x in (p.first_name, p.last_name) if x) or "Unnamed player",
                   p.position, p.attack or 0, p.middle or 0, p.defence or 0, skills or {})


@dataclass(frozen=True)
class Club:
    name: str
    attack: int
    middle: int
    defence: int
    estimated: bool = False
    players: tuple = ()

    @classmethod
    def from_team(cls, team, records=(), skills=None):
        players = tuple(Player.from_record(p, (skills or {}).get(p.id)) for p in records)
        values = (team.attack, team.middle, team.defence)
        estimated = not any(values) or len(players) < 11
        if players:
            values = tuple(round(sum(getattr(p, key) for p in players)/len(players)) for key in ("attack", "middle", "defence"))
        return cls(team.name, *(45 if not any(values) else max(1, min(100, int(v or 0))) for v in values), estimated, players)


def select_eleven(club, formation):
    slots = [1, *map(int, formation.split("-"))]
    chosen = []
    for pos, count, skill in zip(("GK", "DEF", "MID", "ATT"), slots, ("defence", "defence", "middle", "attack")):
        pool = sorted((p for p in club.players if p.position == pos), key=lambda p: (-getattr(p, skill), p.id))
        chosen.extend(pool[:count])
    remaining = sorted((p for p in club.players if p not in chosen), key=lambda p: (-(p.attack+p.middle+p.defence), p.id))
    return tuple((chosen + remaining)[:11])


def actor(rng, lineup, skill, exclude=None, position=None):
    pool = [p for p in lineup if p != exclude and (position is None or p.position == position)]
    if not pool:
        return None
    return rng.choices(pool, weights=[max(1, p.skill({'attack':'finishing','middle':'passing','defence':'tackling'}.get(skill, skill), getattr(p, skill))) for p in pool], k=1)[0]


def simulate(home, away, formation="4-4-2", tactic="balanced", rng=None, *, home_lineup=None, away_lineup=None, away_formation="4-4-2"):
    rng = rng or random.Random()
    fm, tm = FORMATIONS[formation], TACTICS[tactic]
    lineups = (select_eleven(home, formation) if home_lineup is None else tuple(home_lineup),
               select_eleven(away, away_formation) if away_lineup is None else tuple(away_lineup))
    def lineup_strength(club, lineup):
        if not lineup:
            return (club.attack, club.middle, club.defence)
        return tuple(max(1, sum(getattr(p, k) for p in lineup)/len(lineup)) for k in ("attack", "middle", "defence"))
    h = [v*x*y for v,x,y in zip(lineup_strength(home,lineups[0]),fm,tm)]
    a = [v*x for v,x in zip(lineup_strength(away,lineups[1]), FORMATIONS[away_formation])]
    clubs = (home, away)
    strength = (h, a)
    ratings = [{p.id: 6.0 for p in lineup} for lineup in lineups]
    goals = [{p.id: 0 for p in lineup} for lineup in lineups]
    assists = [{p.id: 0 for p in lineup} for lineup in lineups]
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
            shooter = actor(rng, lineups[side], 'attack')
            creator = actor(rng, lineups[side], 'middle', exclude=shooter)
            keeper = actor(rng, lineups[1-side], 'defence', position='GK')
            finishing = attack if shooter is None else .55*attack + .45*shooter.skill('finishing', shooter.attack)
            saving = defence if keeper is None else .75*defence + .25*keeper.skill('reflexes', keeper.defence)
            on_target = rng.random() < max(.20, min(.72, .45 * (finishing + 25) / (saving + 25)))
            if on_target:
                stats["shots_on_target"][side] += 1
                goal = rng.random() < max(.12, min(.52, .31 * (finishing + 25) / (saving + 25)))
                if goal:
                    score[side] += 1
                    if shooter:
                        goals[side][shooter.id] += 1
                        ratings[side][shooter.id] += .9
                    if creator and shooter:
                        assists[side][creator.id] += 1
                        ratings[side][creator.id] += .45
                    if keeper:
                        ratings[1-side][keeper.id] -= .15
                    who = shooter.name if shooter else name
                    if creator and shooter:
                        text = rng.choice((
                            f"{creator.name} threads a pass through the defence. {who} buries the chance!",
                            f"{creator.name} delivers a precise cross and {who} heads it home!",
                            f"A clever combination with {creator.name} sends {who} clear. The finish is clinical!",
                            f"{creator.name} finds {who} in space. A low drive beats the goalkeeper!",
                        ))
                    else:
                        text = f"{who} finds the back of the net!"
                    events.append({"kind": "goal", "text": f"GOAL! {name}: {text}", "side": side,
                                   "player": shooter.name if shooter else None, "player_id": shooter.id if shooter else None,
                                   "assist": creator.name if creator and shooter else None})
                else:
                    if keeper:
                        ratings[1-side][keeper.id] += .25
                    who = shooter.name if shooter else name
                    text = f"{who} tests the goalkeeper. " + (f"{keeper.name} makes the save." if keeper else "The goalkeeper makes the save.")
                    events.append({"kind": "save", "text": text})
            else:
                if shooter:
                    ratings[side][shooter.id] -= .07
                who = shooter.name if shooter else name
                events.append({"kind": "miss", "text": rng.choice((
                    f"{who} pulls the shot wide of the far post.",
                    f"{who} attempts a long-range effort, but it flies over the bar.",
                    f"{who} finds space in the box but cannot hit the target.",
                ))})
        elif rng.random() < .095:
            stats["corners"][side] += 1
            taker = actor(rng, lineups[side], "middle")
            text = f"{taker.name} prepares to take a corner for {name}." if taker else f"{name} win a corner."
            events.append({"kind": "corner", "text": text})
        elif rng.random() < .12:
            foul_side = 1 - side
            stats["fouls"][foul_side] += 1
            foul_name = clubs[foul_side].name
            offender = actor(rng, lineups[foul_side], "defence")
            offender_name = offender.name if offender else foul_name
            if rng.random() < .17:
                stats["yellow_cards"][foul_side] += 1
                if offender:
                    ratings[foul_side][offender.id] -= .35
                events.append({"kind": "card", "text": f"Yellow card for {offender_name} ({foul_name}) after a late challenge."})
            else:
                events.append({"kind": "foul", "text": f"{offender_name} commits a foul. The referee awards a free kick."})
        if minute == 45:
            events.append({"kind": "whistle", "text": f"Half-time. {score[0]}–{score[1]}."})
        if minute == 90:
            events.append({"kind": "whistle", "text": f"Full-time. {home.name} {score[0]}–{score[1]} {away.name}."})
        home_pct = round(stats["possession"][0] * 100 / minute)
        snapshot = {k: list(v) for k, v in stats.items()}
        snapshot["possession"] = [home_pct, 100-home_pct]
        frames.append({"minute": minute, "score": list(score), "stats": snapshot, "events": events})
    frames[-1]["ratings"] = [
        [{"id": p.id, "name": p.name, "position": p.position, "rating": round(max(1, min(10, ratings[side][p.id])), 1),
          "goals": goals[side][p.id], "assists": assists[side][p.id]} for p in lineup]
        for side, lineup in enumerate(lineups)
    ]
    return frames


def public_state(frames, elapsed):
    minute = max(0, min(MATCH_MINUTES, int(elapsed)))
    frame = frames[minute-1] if minute else {"score": [0, 0], "stats": {key: [50, 50] if key == "possession" else [0, 0] for key in STAT_NAMES}}
    events = [{"minute": 0, "kind": "whistle", "text": "Kick-off! The match is underway."}]
    for item in frames[:minute]:
        events.extend({"minute": item["minute"], **event} for event in item["events"])
    scorers = [{"minute": event["minute"], "side": event["side"], "player": event.get("player") or "Unknown scorer"}
               for event in events if event["kind"] == "goal" and "side" in event]
    return {"minute": minute, "finished": minute == MATCH_MINUTES, "score": frame["score"], "stats": frame["stats"],
            "events": events, "scorers": scorers, "ratings": frame.get("ratings", []) if minute == MATCH_MINUTES else []}
