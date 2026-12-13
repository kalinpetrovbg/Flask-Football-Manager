"""Illustrative classic-era squads, not current roster data.
Never overwrite existing players or manager-owned clubs.
"""
from application import db
from application.models import Players, Teams, TeamOwnership

ROSTERS = {
    "Barcelona": ("bar", ["Marc-André|ter Stegen", "Dani|Alves", "Gerard|Piqué", "Ronald|Araújo", "Jordi|Alba", "Sergio|Busquets", "Frenkie|de Jong", "|Pedri", "Ousmane|Dembélé", "Pierre-Emerick|Aubameyang", "Ferran|Torres"]),
    "Real Madrid": ("rea", ["Thibaut|Courtois", "Dani|Carvajal", "Éder|Militão", "David|Alaba", "Ferland|Mendy", "|Casemiro", "Luka|Modrić", "Toni|Kroos", "|Rodrygo", "Karim|Benzema", "Vinícius|Júnior"]),
    "Juventus": ("juv", ["Wojciech|Szczęsny", "|Danilo", "Matthijs|de Ligt", "Leonardo|Bonucci", "Alex|Sandro", "Manuel|Locatelli", "Adrien|Rabiot", "Arthur|Melo", "Paulo|Dybala", "Dušan|Vlahović", "Álvaro|Morata"]),
    "Roma": ("rom", ["Rui|Patrício", "Rick|Karsdorp", "Gianluca|Mancini", "Chris|Smalling", "Matías|Viña", "Bryan|Cristante", "Jordan|Veretout", "Lorenzo|Pellegrini", "Nicolò|Zaniolo", "Tammy|Abraham", "Stephan|El Shaarawy"]),
}
BASE = {"GK": (5, 8, 84), "DEF": (18, 35, 78), "MID": (30, 78, 35), "ATT": (82, 32, 18)}
POSITIONS = ["GK"] + ["DEF"] * 4 + ["MID"] * 3 + ["ATT"] * 3


def fill_empty_demo_rosters():
    """Idempotent additive seed; preserve users, rosters and match history."""
    added = 0
    for name, (logo, roster) in ROSTERS.items():
        team = Teams.query.filter_by(name=name, logo=logo).first()
        if team is None or db.session.get(TeamOwnership, team.id) is not None:
            continue
        if Players.query.filter_by(team_id=team.id).first() is not None:
            continue
        values = []
        for i, (full_name, position) in enumerate(zip(roster, POSITIONS)):
            first, last = full_name.split("|")
            attack, middle, defence = (v + (i % 5 - 2) for v in BASE[position])
            values.append((attack, middle, defence))
            db.session.add(Players(first_name=first, last_name=last, team_id=team.id,
                position=position, attack=attack, middle=middle, defence=defence,
                overall=round((attack + middle + defence)/3)))
            added += 1
        team.attack, team.middle, team.defence = (round(sum(column)/len(values)) for column in zip(*values))
        team.overall = round((team.attack + team.middle + team.defence)/3)
    if added:
        db.session.commit()
    return added
