"""League and cup management using the existing timed match centre."""
import time
from flask import Blueprint, render_template, redirect, url_for, request, session, abort, flash
from flask_login import login_required,current_user
from application import db
from application.models import CompetitionSeason, Teams, QuickMatch
from application.misc.career import career_for, lock_manager, settle_fixture
from application.misc.competitions import new_season, next_opponent, standings, complete_round
from application.misc.match_engine import MATCH_MINUTES

play_cup=Blueprint("play_cup",__name__)


def owned(season_id):
    return CompetitionSeason.query.filter_by(id=season_id,user_id=current_user.id).first_or_404()


@play_cup.get("/cup.html")
@play_cup.get("/cup-champions.html")
@play_cup.get("/competitions")
@login_required
def cup():
    club=career_for(current_user.id,current_user.team_id)
    seasons=CompetitionSeason.query.filter_by(user_id=current_user.id,team_id=current_user.team_id).order_by(
        CompetitionSeason.id.desc()).all()
    return render_template("competitions.html",club=club,seasons=seasons)


@play_cup.post("/competitions/start")
@login_required
def start():
    lock_manager(current_user.id)
    kind=request.form.get("kind")
    if kind not in {"league","cup"}:
        abort(400)
    team_id=current_user.team_id
    if not career_for(current_user.id,team_id):
        return redirect(url_for("career.overview"))
    season=CompetitionSeason.query.filter_by(user_id=current_user.id,team_id=team_id,kind=kind,finished=False).first()
    if not season:
        season=new_season(current_user.id,team_id,kind)
        db.session.commit()
    return redirect(url_for("play_cup.detail",season_id=season.id))


@play_cup.get("/competitions/<int:season_id>")
@login_required
def detail(season_id):
    season=owned(season_id)
    names={t.id:t.name for t in Teams.query.filter(Teams.id.in_(season.data["clubs"])).all()}
    match=db.session.get(QuickMatch,season.pending_match_id) if season.pending_match_id else None
    return render_template("competition.html",season=season,names=names,opponent=next_opponent(season),
                           table=standings(season.data),match=match,
                           ready=match and time.time()-match.started_at>=MATCH_MINUTES)


@play_cup.post("/competitions/<int:season_id>/prepare")
@login_required
def prepare(season_id):
    season=owned(season_id)
    if season.team_id!=current_user.team_id or season.finished:
        abort(400)
    if season.pending_match_id:
        return redirect(url_for("quick_game.match_page",match_id=season.pending_match_id))
    session["opp_id"]=next_opponent(season)
    session["competition_id"]=season.id
    return redirect(url_for("quick_game.lineup"))


@play_cup.post("/competitions/<int:season_id>/complete")
@login_required
def finish(season_id):
    lock_manager(current_user.id)
    season=owned(season_id)
    if not season.pending_match_id:
        return redirect(url_for("play_cup.detail",season_id=season.id))
    match=db.session.get(QuickMatch,season.pending_match_id)
    if not match or match.user_id!=current_user.id or match.home.get("competition_id")!=season.id:
        abort(409)
    if time.time()-match.started_at<MATCH_MINUTES:
        return redirect(url_for("quick_game.match_page",match_id=match.id))
    club=career_for(current_user.id,season.team_id)
    if not club:
        abort(409)
    score=match.frames[-1]["score"]
    settle_fixture(club,f"season:{season.id}:round:{season.data['round']}",score,match.home["wage_bill"])
    complete_round(season,score)
    db.session.commit()
    return redirect(url_for("play_cup.detail",season_id=season.id))
