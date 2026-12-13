"""Stable illustrative game skills, initialized once per player."""
import hashlib
import random

GROUPS = {
    "Attack": ("finishing", "long_shots", "heading", "dribbling", "first_touch"),
    "Midfield": ("passing", "vision", "crossing"),
    "Defence": ("tackling", "marking", "positioning", "interceptions"),
    "Goalkeeping": ("reflexes", "handling", "aerial_reach"),
    "Physical & mental": ("pace", "acceleration", "strength", "stamina", "composure"),
}
LABELS = {key: key.replace("_", " ").title() for keys in GROUPS.values() for key in keys}


def generate_skills(player):
    """Deterministic game-design estimates, not measured real-world skills."""
    seed = hashlib.sha256(f"{player.first_name}|{player.last_name}|{player.position}".encode()).digest()
    rng = random.Random(int.from_bytes(seed[:8], "big"))
    a, m, d = (getattr(player, key) or 0 for key in ("attack", "middle", "defence"))
    gk = player.position == "GK"
    bases = dict(finishing=a, long_shots=a, heading=(a+d)/2, dribbling=(a+m)/2,
                 first_touch=(a+m)/2, passing=m, vision=m, crossing=(a+m)/2,
                 tackling=d if not gk else 15, marking=d if not gk else 15,
                 positioning=d, interceptions=d if not gk else 15,
                 reflexes=d if gk else 12, handling=d if gk else 12,
                 aerial_reach=d if gk else 15, pace=62 if not gk else 42,
                 acceleration=64 if not gk else 45, strength=62, stamina=70,
                 composure=max(a,m,d)*.7+15)
    return {key: max(1,min(99,round(value+rng.randint(-8,8)))) for key,value in bases.items()}


def fill_missing_attributes():
    from application import db
    from application.models import Players, PlayerAttributes
    missing = db.session.execute(db.select(Players).outerjoin(PlayerAttributes, Players.id == PlayerAttributes.player_id)
                                 .where(PlayerAttributes.player_id.is_(None))).scalars().all()
    for p in missing:
        db.session.add(PlayerAttributes(player_id=p.id, skills=generate_skills(p)))
    if missing:
        db.session.commit()
    return len(missing)


def skills_for_players(players):
    from application import db
    from application.models import PlayerAttributes
    ids = [p.id for p in players]
    stored = {r.player_id: r.skills for r in db.session.execute(db.select(PlayerAttributes)
              .where(PlayerAttributes.player_id.in_(ids))).scalars()}
    return {p.id: stored.get(p.id) or generate_skills(p) for p in players}
