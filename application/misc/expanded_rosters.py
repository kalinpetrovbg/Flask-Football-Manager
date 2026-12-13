"""Classic-era demonstration squads. Not an official or current roster feed."""
from application import db
from application.models import Players, Teams, TeamOwnership
from application.misc.demo_rosters import BASE

RESERVES = {
    "Manchester United": ("man", "Dean|Henderson:GK;Victor|Lindelöf:DEF;Aaron|Wan-Bissaka:DEF;Fred|:MID;Nemanja|Matić:MID;Jesse|Lingard:MID;Edinson|Cavani:ATT"),
    "Arsenal": ("ars", "Bernd|Leno:GK;Rob|Holding:DEF;Nuno|Tavares:DEF;Mohamed|Elneny:MID;Albert|Sambi Lokonga:MID;Eddie|Nketiah:ATT;Nicolas|Pépé:ATT"),
    "Barcelona": ("bar", "Neto|:GK;Eric|García:DEF;Clément|Lenglet:DEF;Gavi|:MID;Nico|González:MID;Riqui|Puig:MID;Memphis|Depay:ATT"),
    "Real Madrid": ("rea", "Andriy|Lunin:GK;Nacho|:DEF;Marcelo|:DEF;Federico|Valverde:MID;Eduardo|Camavinga:MID;Isco|:MID;Marco|Asensio:ATT"),
    "Juventus": ("juv", "Mattia|Perin:GK;Giorgio|Chiellini:DEF;Daniele|Rugani:DEF;Weston|McKennie:MID;Federico|Bernardeschi:MID;Denis|Zakaria:MID;Moise|Kean:ATT"),
    "Roma": ("rom", "Daniel|Fuzato:GK;Marash|Kumbulla:DEF;Roger|Ibañez:DEF;Sérgio|Oliveira:MID;Amadou|Diawara:MID;Edoardo|Bove:MID;Eldor|Shomurodov:ATT"),
}

NEW_CLUBS = {
    "Liverpool": ("English Premier League", "Alisson|:GK;Caoimhín|Kelleher:GK;Trent|Alexander-Arnold:DEF;Virgil|van Dijk:DEF;Joël|Matip:DEF;Andrew|Robertson:DEF;Ibrahima|Konaté:DEF;Joe|Gomez:DEF;Fabinho|:MID;Jordan|Henderson:MID;Thiago|Alcântara:MID;Naby|Keïta:MID;James|Milner:MID;Curtis|Jones:MID;Mohamed|Salah:ATT;Sadio|Mané:ATT;Roberto|Firmino:ATT;Diogo|Jota:ATT"),
    "Manchester City": ("English Premier League", "Ederson|:GK;Zack|Steffen:GK;Kyle|Walker:DEF;Rúben|Dias:DEF;Aymeric|Laporte:DEF;João|Cancelo:DEF;John|Stones:DEF;Nathan|Aké:DEF;Rodri|:MID;Kevin|De Bruyne:MID;Bernardo|Silva:MID;İlkay|Gündoğan:MID;Fernandinho|:MID;Phil|Foden:MID;Raheem|Sterling:ATT;Gabriel|Jesus:ATT;Riyad|Mahrez:ATT;Jack|Grealish:ATT"),
    "Bayern Munich": ("German Bundesliga", "Manuel|Neuer:GK;Sven|Ulreich:GK;Benjamin|Pavard:DEF;Dayot|Upamecano:DEF;Lucas|Hernández:DEF;Alphonso|Davies:DEF;Niklas|Süle:DEF;Tanguy|Nianzou:DEF;Joshua|Kimmich:MID;Leon|Goretzka:MID;Thomas|Müller:MID;Jamal|Musiala:MID;Marcel|Sabitzer:MID;Corentin|Tolisso:MID;Robert|Lewandowski:ATT;Kingsley|Coman:ATT;Leroy|Sané:ATT;Serge|Gnabry:ATT"),
    "Paris Saint-Germain": ("French Ligue 1", "Gianluigi|Donnarumma:GK;Keylor|Navas:GK;Achraf|Hakimi:DEF;Marquinhos|:DEF;Presnel|Kimpembe:DEF;Nuno|Mendes:DEF;Sergio|Ramos:DEF;Thilo|Kehrer:DEF;Marco|Verratti:MID;Leandro|Paredes:MID;Idrissa|Gueye:MID;Ander|Herrera:MID;Georginio|Wijnaldum:MID;Danilo|Pereira:MID;Lionel|Messi:ATT;Kylian|Mbappé:ATT;Neymar|:ATT;Ángel|Di María:ATT"),
}
DEMO_CLUB_NAMES = frozenset(RESERVES) | frozenset(NEW_CLUBS)


def expand_rosters():
    """Add missing catalog players up to 18, never delete or edit their attributes."""
    added = 0
    catalog = []
    for name, (logo, entries) in RESERVES.items():
        team = Teams.query.filter_by(name=name, logo=logo).first()
        if team:
            catalog.append((team, entries))
    for name, (league, entries) in NEW_CLUBS.items():
        team = Teams.query.filter_by(name=name).first()
        if team is None:
            team = Teams(name=name, league=league, logo="no-logo")
            db.session.add(team)
            db.session.flush()
        if team.league == league and team.logo == "no-logo":
            catalog.append((team, entries))
    for team, entries in catalog:
        if db.session.get(TeamOwnership, team.id) is not None:
            continue
        roster = Players.query.filter_by(team_id=team.id).all()
        existing = {(p.first_name or "", p.last_name or "") for p in roster}
        changed = False
        for i, entry in enumerate(entries.split(";")):
            if len(roster) >= 18:
                break
            full_name, position = entry.rsplit(":", 1)
            first, last = full_name.split("|")
            if (first, last) in existing:
                continue
            attack, middle, defence = (v + (i % 7 - 3) for v in BASE[position])
            p = Players(first_name=first, last_name=last, team_id=team.id, position=position,
                        attack=attack, middle=middle, defence=defence, overall=round((attack+middle+defence)/3))
            db.session.add(p)
            roster.append(p)
            existing.add((first, last))
            changed = True
            added += 1
        if changed:
            team.attack, team.middle, team.defence = (round(sum(getattr(p, k) or 0 for p in roster)/len(roster)) for k in ("attack", "middle", "defence"))
            team.overall = round((team.attack+team.middle+team.defence)/3)
    db.session.commit()
    return added
