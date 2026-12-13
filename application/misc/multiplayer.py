"""Shared matches: both managers see one immutable authoritative timeline."""
from sqlalchemy import or_
from application import db
from application.models import MatchChallenge, QuickMatch, Teams, LineupPreference
from application.misc.career import career_for, home_roster
from application.misc.lineups import auto_selection, validate_selection
from application.misc.match_engine import Club, FORMATIONS, TACTICS
from application.misc.player_attributes import skills_for_players


def matches_for(user_id):
    invited = db.select(MatchChallenge.match_id).where(
        MatchChallenge.recipient_id==user_id,MatchChallenge.status=="accepted")
    return QuickMatch.query.filter(or_(QuickMatch.user_id==user_id,QuickMatch.id.in_(invited)))


def has_live_match(user_id,now):
    return any(now-m.started_at < len(m.frames) for m in
               matches_for(user_id).filter(QuickMatch.started_at>now-120).all())


def prepare_manager(user):
    team=db.session.get(Teams,user.team_id) if user.team_id else None
    if not team or not career_for(user.id,team.id):
        raise ValueError("Both managers must activate a catalog club career.")
    players=home_roster(user.id,team)
    pref=db.session.get(LineupPreference,(user.id,team.id))
    selection=None
    if pref and pref.formation in FORMATIONS and pref.tactic in TACTICS:
        try:
            selection=validate_selection(players,pref.formation,pref.starter_ids,pref.bench_ids)
            formation,tactic=pref.formation,pref.tactic
        except ValueError:
            raise ValueError("A saved lineup is no longer valid. Save a new lineup before playing.") from None
    if selection is None:
        for formation in FORMATIONS:
            try:
                xi,bench=auto_selection(players,formation)
                selection=validate_selection(players,formation,xi,bench)
                tactic="balanced"
                break
            except ValueError:
                continue
    if selection is None:
        raise ValueError("Both managers need a valid starting XI.")
    club=Club.from_team(team,players,skills_for_players(players))
    by_id={p.id:p for p in club.players}
    xi,bench=([by_id[p.id] for p in group] for group in selection)
    def entry(p):
        return {"id":p.id,"name":p.name,"position":p.position}
    snapshot={"team_id":team.id,"name":team.name,"logo":team.logo,"estimated":club.estimated,
              "formation":formation,"tactic":tactic,"manager":user.username,
              "starters":[entry(p) for p in xi],"bench":[entry(p) for p in bench]}
    return club,xi,bench,formation,tactic,snapshot
