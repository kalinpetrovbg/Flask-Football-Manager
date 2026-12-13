"""Formation-aware lineup selection. No database or request dependencies."""
from collections import Counter
from application.misc.match_engine import FORMATIONS

POSITIONS = ("GK", "DEF", "MID", "ATT")
POSITION_LABELS = {"GK": "Goalkeepers", "DEF": "Defenders", "MID": "Midfielders", "ATT": "Forwards"}


def requirements(formation):
    if formation not in FORMATIONS:
        raise ValueError("Unknown formation.")
    return dict(zip(POSITIONS, (1, *map(int, formation.split("-")))))


def position_rating(player):
    return getattr(player, {"GK": "defence", "DEF": "defence", "MID": "middle", "ATT": "attack"}.get(player.position, "overall"), 0) or 0


def auto_selection(players, formation):
    counts = requirements(formation)
    ordered = sorted(players, key=lambda p: (-position_rating(p), p.id))
    starters = [p for pos, count in counts.items() for p in [x for x in ordered if x.position == pos][:count]]
    ids = {p.id for p in starters}
    reserves = [p for p in ordered if p.id not in ids and p.position in POSITIONS]
    # Prefer a reserve goalkeeper and at least one reserve in each available position.
    bench = []
    for pos in POSITIONS:
        candidate = next((p for p in reserves if p.position == pos), None)
        if candidate:
            bench.append(candidate)
    bench += [p for p in reserves if p not in bench]
    return [p.id for p in starters], [p.id for p in bench[:7]]


def validate_selection(players, formation, starter_ids, bench_ids):
    counts = requirements(formation)
    by_id = {p.id: p for p in players if p.position in POSITIONS}
    combined = starter_ids + bench_ids
    if len(combined) != len(set(combined)):
        raise ValueError("A player can only be selected once.")
    if any(i not in by_id for i in combined):
        raise ValueError("Every selected player must belong to your current squad.")
    if len(starter_ids) != 11 or Counter(by_id[i].position for i in starter_ids) != counts:
        raise ValueError("Select exactly 11 starters in the positions required by your formation.")
    if len(bench_ids) != min(7, len(by_id) - 11):
        raise ValueError("Select seven reserves, or all remaining eligible players if fewer are available.")
    starters = sorted((by_id[i] for i in starter_ids), key=lambda p: (POSITIONS.index(p.position), p.id))
    return starters, [by_id[i] for i in bench_ids]
