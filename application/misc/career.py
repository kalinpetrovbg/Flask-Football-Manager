"""Private career roster, transfers and ledger services.
All mutations run under a lock on the authenticated manager's Users row.
Catalog players are immutable templates; ownership is local to each career.
"""
import time
from types import SimpleNamespace
from application import db
from application.models import ManagedClub, ClubTransaction, Users, Players, Teams, TeamOwnership
from application.misc.expanded_rosters import DEMO_CLUB_NAMES
from application.misc.lineups import auto_selection, validate_selection, position_rating
from application.misc.match_engine import FORMATIONS

START_BUDGET = 30_000_000
MIN_SQUAD, MAX_SQUAD = 18, 20


def lock_manager(user_id):
    return db.session.execute(db.select(Users).where(Users.id == user_id).with_for_update()).scalar_one()


def is_catalog(team):
    return team is not None and team.name in DEMO_CLUB_NAMES and db.session.get(TeamOwnership,team.id) is None


def career_for(user_id, team_id):
    return db.session.get(ManagedClub,(user_id,team_id)) if user_id and team_id else None


def career_players(career):
    return Players.query.filter(Players.id.in_(career.player_ids)).order_by(Players.id).all()


def home_roster(user_id, team):
    if not team:
        return []
    career = career_for(user_id,team.id)
    if career:
        return career_players(career)
    return Players.query.filter_by(team_id=team.id).order_by(Players.id).all()


def view_team(user_id, team):
    if not team:
        return team
    career = career_for(user_id,team.id)
    if not career:
        return team
    roster = career_players(career)
    ratings = {k: round(sum(getattr(p,k) or 0 for p in roster)/len(roster)) if roster else 0
               for k in ("attack","middle","defence")}
    return SimpleNamespace(id=team.id,name=team.name,logo=team.logo,league=team.league,
                           overall=round(sum(ratings.values())/3),**ratings)


def ledger(career, amount, description, key=None):
    career.balance += amount
    db.session.add(ClubTransaction(user_id=career.user_id,team_id=career.team_id,amount=amount,
                                  description=description,created_at=time.time(),settlement_key=key))


def activate(user_id, team):
    if not is_catalog(team):
        raise ValueError("Choose a supported catalog club.")
    current = career_for(user_id,team.id)
    if current:
        return current
    players = Players.query.filter_by(team_id=team.id).all()
    if len(players) < MIN_SQUAD:
        raise ValueError("This club does not have a complete starter squad.")
    career = ManagedClub(user_id=user_id,team_id=team.id,player_ids=[p.id for p in players],balance=0)
    db.session.add(career)
    ledger(career,START_BUDGET,"Starting budget")
    return career


def fee(player):
    return 100_000 + 1000*position_rating(player)**2


def wages(player):
    return 5000 + 200*position_rating(player)


def catalog_players():
    return Players.query.join(Teams,Players.team_id==Teams.id).outerjoin(
        TeamOwnership,TeamOwnership.team_id==Teams.id).filter(
        Teams.name.in_(DEMO_CLUB_NAMES),TeamOwnership.team_id.is_(None)).order_by(Players.last_name,Players.id)


def valid_squad(players):
    for formation in FORMATIONS:
        try:
            starters,bench = auto_selection(players,formation)
            validate_selection(players,formation,starters,bench)
            return True
        except ValueError:
            continue
    return False


def buy(career, player_id):
    if player_id in career.player_ids:
        raise ValueError("This player is already in your squad.")
    if len(career.player_ids) >= MAX_SQUAD:
        raise ValueError("Maximum squad size is 20.")
    player = catalog_players().filter(Players.id==player_id).first()
    if not player:
        raise ValueError("Player is not available on the catalog market.")
    price = fee(player)
    if career.balance < price:
        raise ValueError("Insufficient transfer budget.")
    career.player_ids = [*career.player_ids,player.id]
    ledger(career,-price,"Signed "+player_name(player))


def player_name(player):
    return " ".join(x for x in (player.first_name,player.last_name) if x)


def sell(career, player_id):
    if player_id not in career.player_ids:
        raise ValueError("Player is not in your squad.")
    if len(career.player_ids) <= MIN_SQUAD:
        raise ValueError("Keep at least 18 players. Sign a replacement first.")
    players = career_players(career)
    player = next((p for p in players if p.id==player_id),None)
    if not player or not valid_squad([p for p in players if p.id != player_id]):
        raise ValueError("Selling this player would leave an invalid squad.")
    career.player_ids = [i for i in career.player_ids if i != player_id]
    ledger(career,fee(player)*60//100,"Sold "+player_name(player))


def settle_fixture(career, key, score, roster_wages):
    """Settle a completed competitive fixture once. Never used for friendlies."""
    prefix = f"{career.user_id}:{career.team_id}:{key}"
    if ClubTransaction.query.filter_by(settlement_key=prefix+":income").first():
        return False
    reward = 650_000 + (250_000 if score[0]>score[1] else 100_000 if score[0]==score[1] else 0)
    ledger(career,reward,"Match revenue and sponsor bonus",prefix+":income")
    ledger(career,-roster_wages,"Matchday squad wages",prefix+":wages")
    return True
