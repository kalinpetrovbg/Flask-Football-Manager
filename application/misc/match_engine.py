"""Quick-match simulation, independent of HTTP and persistence.

The server creates a fixed timeline once. Only elapsed minutes are released.
Ratings are preliminary: clubs without roster data use neutral estimates.
"""
from dataclasses import dataclass, field
import random

MATCH_MINUTES = 90
EXTRA_TIME_MINUTES = 120
FORMATIONS = {"4-4-2": (1.0, 1.0, 1.0), "4-3-3": (1.12, .96, .94), "4-5-1": (.88, 1.12, 1.04), "5-3-2": (.91, .94, 1.15)}
TACTICS = {
    "balanced": (1., 1., 1.),
    "attacking": (1.15, 1.02, .87),
    "defensive": (.86, .98, 1.16),
    "counterattack": (1.10, .86, 1.13),
    "possession": (.95, 1.20, .98),
    "high_press": (1.12, 1.12, .94),
    "direct_play": (1.14, .92, .99),
}
TACTIC_LABELS = {
    "balanced": "Balanced", "attacking": "Attacking", "defensive": "Defensive",
    "counterattack": "Counterattack", "possession": "Possession",
    "high_press": "High press", "direct_play": "Direct play",
}
TACTIC_NOTES = {
    "balanced": "No special bonuses or risks.",
    "attacking": "More attacking threat, less defensive protection.",
    "defensive": "Protect your goal at the cost of attacking chances.",
    "counterattack": "Concede possession and threaten on the break.",
    "possession": "Control the midfield with patient passing.",
    "high_press": "Win the ball higher up, but tire faster and risk more fouls.",
    "direct_play": "Create chances through quicker, more direct attacks.",
}
WORK_RATE = {"high_press": 1.35, "attacking": 1.13, "defensive": .87, "counterattack": .98, "possession": .92, "direct_play": 1.07, "balanced": 1.}
MAX_SUBSTITUTIONS = 5
STAT_NAMES = ("possession", "shots", "shots_on_target", "corners", "fouls", "yellow_cards", "red_cards", "injuries", "substitutions")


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


def simulate(home, away, formation="4-4-2", tactic="balanced", rng=None, *, home_lineup=None, away_lineup=None, away_formation="4-4-2", home_bench=(), away_bench=(), home_form=None, knockout=False, away_tactic='balanced'):
    rng = rng or random.Random()
    fm, tm = FORMATIONS[formation], TACTICS[tactic]
    lineups = [list(select_eleven(home, formation) if home_lineup is None else home_lineup),
               list(select_eleven(away, away_formation) if away_lineup is None else away_lineup)]
    benches = [list(home_bench), list(away_bench)]
    participants = [list(x) for x in lineups]
    energy = [{p.id: 100. for p in lineups[i] + benches[i]} for i in range(2)]
    minutes = [{p.id: 0 for p in lineups[i] + benches[i]} for i in range(2)]
    bookings = [{p.id: 0 for p in lineups[i] + benches[i]} for i in range(2)]
    ratings = [{p.id: 6.0 for p in lineups[i] + benches[i]} for i in range(2)]
    goals = [{p.id: 0 for p in lineups[i] + benches[i]} for i in range(2)]
    assists = [{p.id: 0 for p in lineups[i] + benches[i]} for i in range(2)]
    clubs = (home, away)
    forms = (home_form or {}, {})
    work_rates = (WORK_RATE[tactic], WORK_RATE[away_tactic])
    def lineup_strength(side):
        lineup = lineups[side]
        club = clubs[side]
        if not participants[side]:
            return (club.attack, club.middle, club.defence)
        return tuple(max(1, sum(getattr(p,k) * (.65 + .35*energy[side][p.id]/100)
                         * max(.9,min(1.1,forms[side].get(p.id,1.))) for p in lineup)/11)
                     for k in ("attack", "middle", "defence"))
    def replace_player(side, player, events, reason):
        if stats["substitutions"][side] >= MAX_SUBSTITUTIONS:
            return False
        candidates = [p for p in benches[side] if p.position == player.position]
        if not candidates:
            return False
        replacement = max(candidates, key=lambda p: p.attack+p.middle+p.defence)
        benches[side].remove(replacement)
        lineups[side].remove(player)
        lineups[side].append(replacement)
        participants[side].append(replacement)
        stats["substitutions"][side] += 1
        events.append({"kind":"substitution","side":side,"out_id":player.id,"in_id":replacement.id,
                       "text":f"SUBSTITUTION ({clubs[side].name}): {replacement.name} replaces {player.name} ({reason})."})
        return True
    score = [0, 0]
    stats = {key: [0, 0] for key in STAT_NAMES}
    frames = []
    for minute in range(1, (EXTRA_TIME_MINUTES if knockout else MATCH_MINUTES) + 1):
        events = []
        for team_side in range(2):
            for player in list(lineups[team_side]):
                # Small per-player match-only injury risk, increased by fatigue.
                risk = .00018 + (100-energy[team_side][player.id])*.000009
                if rng.random() < risk:
                    stats["injuries"][team_side] += 1
                    events.append({"kind":"injury","side":team_side,"player_id":player.id,
                                   "text":f"INJURY: {player.name} cannot continue."})
                    if not replace_player(team_side, player, events, "injury"):
                        lineups[team_side].remove(player)
                elif minute in (60, 70, 80) and player.position != "GK" and energy[team_side][player.id] < 76:
                    if stats["substitutions"][team_side] < 3:
                        replace_player(team_side, player, events, "fatigue")
            for player in lineups[team_side]:
                minutes[team_side][player.id] += 1
                stamina = max(1,min(99,player.skill("stamina",70)))
                energy[team_side][player.id] = max(25, energy[team_side][player.id] - (1.05-.006*stamina)*work_rates[team_side])
        h = [v*x*y for v,x,y in zip(lineup_strength(0),fm,tm)]
        a = [v*x*y for v,x,y in zip(lineup_strength(1),FORMATIONS[away_formation],TACTICS[away_tactic])]
        strength = (h,a)
        possession = max(.25,min(.75,(h[1]+4)/(h[1]+a[1]+4)))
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
        elif rng.random() < (.15 if (tactic,away_tactic)[1-side] == "high_press" else .12):
            foul_side = 1 - side
            stats["fouls"][foul_side] += 1
            foul_name = clubs[foul_side].name
            offender = actor(rng, lineups[foul_side], "defence")
            offender_name = offender.name if offender else foul_name
            if rng.random() < .17:
                stats["yellow_cards"][foul_side] += 1
                if offender:
                    ratings[foul_side][offender.id] -= .35
                    bookings[foul_side][offender.id] += 1
                events.append({"kind": "card", "side": foul_side, "player_id": offender.id if offender else None,
                               "text": f"Yellow card for {offender_name} ({foul_name}) after a late challenge."})
                if offender and bookings[foul_side][offender.id] == 2:
                    stats["red_cards"][foul_side] += 1
                    ratings[foul_side][offender.id] -= .8
                    lineups[foul_side].remove(offender)
                    events.append({"kind":"red_card","side":foul_side,"player_id":offender.id,
                                   "text":f"RED CARD! {offender.name} is sent off for a second booking."})
            else:
                events.append({"kind": "foul", "text": f"{offender_name} commits a foul. The referee awards a free kick."})
        if minute == 45:
            events.append({"kind": "whistle", "text": f"Half-time. {score[0]}–{score[1]}."})
        extra = knockout and minute == 90 and score[0] == score[1]
        if extra:
            events.append({"kind":"whistle","text":"90 minutes played. Extra time begins!"})
        if minute == 105:
            events.append({"kind":"whistle","text":"Extra-time half-time."})
        final = (minute == 90 and not extra) or minute == 120
        if final:
            events.append({"kind":"whistle","text":f"Full-time. {home.name} {score[0]}–{score[1]} {away.name}."})
        home_pct = round(stats["possession"][0] * 100 / minute)
        snapshot = {k: list(v) for k, v in stats.items()}
        snapshot["possession"] = [home_pct, 100-home_pct]
        fitness = [round(sum(energy[i][p.id] for p in lineups[i])/len(lineups[i])) if lineups[i] else 0 for i in range(2)]
        frames.append({"minute": minute, "score": list(score), "stats": snapshot, "events": events, "fitness": fitness})
        if final:
            break
    if knockout and score[0] == score[1]:
        penalties = [0,0]
        for kick in range(15):
            for side in range(2):
                shooters = sorted(lineups[side],key=lambda p:p.skill("composure",65)+p.skill("finishing",p.attack),reverse=True)
                shooter = shooters[kick % len(shooters)] if shooters else None
                keeper = next((p for p in lineups[1-side] if p.position=="GK"),None)
                finishing = shooter.skill("finishing",shooter.attack) if shooter else 50
                composure = shooter.skill("composure",65) if shooter else 65
                reflexes = keeper.skill("reflexes",keeper.defence) if keeper else 50
                probability = max(.5,min(.9,.73+(finishing+composure-100)/400-(reflexes-50)/300))
                scored = rng.random() < probability
                penalties[side] += int(scored)
                frames[-1]["events"].append({"kind":"penalty","side":side,"text":f"Penalty: {shooter.name if shooter else clubs[side].name} {'scores' if scored else 'misses'}. Shootout {penalties[0]}–{penalties[1]}."})
            if kick>=4 and penalties[0]!=penalties[1]:
                break
        if penalties[0]==penalties[1]:
            side=rng.randrange(2)
            penalties[side]+=1
            frames[-1]["events"].append({"kind":"penalty","side":side,"text":f"Decisive penalty for {clubs[side].name}."})
        frames[-1]["penalties"]=penalties
        frames[-1]["events"].append({"kind":"whistle","text":f"{clubs[0 if penalties[0]>penalties[1] else 1].name} win the penalty shootout {penalties[0]}–{penalties[1]}."})
    frames[-1]["ratings"] = [
        [{"id": p.id, "name": p.name, "position": p.position, "rating": round(max(1, min(10, ratings[side][p.id])), 1),
          "goals": goals[side][p.id], "assists": assists[side][p.id], "minutes": minutes[side][p.id], "fitness": round(energy[side][p.id]),
          "yellow_cards": bookings[side][p.id], "red_cards": int(bookings[side][p.id] >= 2)} for p in lineup]
        for side, lineup in enumerate(participants)
    ]
    return frames


def public_state(frames, elapsed):
    duration = len(frames)
    minute = max(0, min(duration, int(elapsed)))
    frame = frames[minute-1] if minute else {"score": [0, 0], "stats": {key: [50, 50] if key == "possession" else [0, 0] for key in STAT_NAMES}}
    events = [{"minute": 0, "kind": "whistle", "text": "Kick-off! The match is underway."}]
    for item in frames[:minute]:
        events.extend({"minute": item["minute"], **event} for event in item["events"])
    scorers = [{"minute": event["minute"], "side": event["side"], "player": event.get("player") or "Unknown scorer"}
               for event in events if event["kind"] == "goal" and "side" in event]
    return {"minute": minute, "finished": minute == duration, "score": frame["score"], "stats": {key: frame["stats"].get(key, [0,0]) for key in STAT_NAMES},
            "events": events, "scorers": scorers, "ratings": frame.get("ratings", []) if minute == duration else [], "fitness": frame.get("fitness", [100,100]), "duration": 120 if minute >= 90 and duration > 90 else 90, "penalties": frame.get("penalties") if minute == duration else None}
