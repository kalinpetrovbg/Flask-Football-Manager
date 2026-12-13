"""Independent club management and catalog transfer market."""
from flask import Blueprint, render_template, redirect, url_for, request, flash, abort
from flask_login import login_required, current_user
from sqlalchemy import case, func, or_
from application import db
from application.models import Teams, ClubTransaction, Players
from application.misc.career import (activate, lock_manager, career_for, career_players,
    catalog_players, buy, sell, fee, is_catalog, MIN_SQUAD, MAX_SQUAD)

career = Blueprint("career",__name__)


def selected():
    return db.session.get(Teams,current_user.team_id) if current_user.team_id else None


@career.get("/career")
@login_required
def overview():
    team = selected()
    club = career_for(current_user.id,team.id) if team else None
    transactions = ClubTransaction.query.filter_by(user_id=current_user.id,team_id=team.id).order_by(
        ClubTransaction.id.desc()).limit(50).all() if club else []
    players = career_players(club) if club else []
    return render_template("career.html",team=team,club=club,transactions=transactions,
                           players=players,eligible=is_catalog(team),fee=fee,min_squad=MIN_SQUAD,max_squad=MAX_SQUAD)


@career.post("/career/activate")
@login_required
def start():
    lock_manager(current_user.id)
    team=selected()
    if not team or request.form.get("team_id",type=int)!=team.id:
        abort(400)
    try:
        activate(current_user.id,team)
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc),"error")
    return redirect(url_for("career.overview"))


@career.get("/transfers")
@login_required
def market():
    team=selected()
    club=career_for(current_user.id,team.id) if team else None
    if not club:
        return redirect(url_for("career.overview"))
    query=request.args.get("q","").strip()[:80]
    pos=request.args.get("position","")
    sort = request.args.get("sort", "player")
    direction = request.args.get("direction", "asc")
    name = func.lower(func.trim(func.coalesce(Players.first_name, "") + " " + func.coalesce(Players.last_name, "")))
    rating = func.coalesce(case(
        (Players.position.in_(("GK", "DEF")), Players.defence),
        (Players.position == "MID", Players.middle),
        (Players.position == "ATT", Players.attack),
        else_=Players.overall,
    ), 0)
    columns = {
        "player": name,
        "club": func.lower(Teams.name),
        "position": Players.position,
        "price": 100_000 + 1000 * rating * rating,
    }
    if sort not in columns:
        sort = "player"
    if direction not in {"asc", "desc"}:
        direction = "asc"
    order = columns[sort].desc() if direction == "desc" else columns[sort].asc()
    players=catalog_players().filter(~Players.id.in_(club.player_ids))
    if query:
        players=players.filter(or_(Players.first_name.ilike("%"+query+"%"),Players.last_name.ilike("%"+query+"%")))
    if pos in {"GK","DEF","MID","ATT"}:
        players=players.filter(Players.position==pos)
    results=players.order_by(None).order_by(order, Players.id.asc()).limit(200).all()
    teams={t.id:t.name for t in Teams.query.all()}
    return render_template("transfers.html",team=team,club=club,players=results,teams=teams,
                           fee=fee,q=query,position=pos,max_squad=MAX_SQUAD,sort=sort,direction=direction)


@career.post("/transfers/<action>")
@login_required
def transfer(action):
    if action not in {"buy","sell"}:
        abort(404)
    lock_manager(current_user.id)
    team=selected()
    club=career_for(current_user.id,team.id) if team else None
    player_id=request.form.get("player_id",type=int)
    if not club or player_id is None or request.form.get("team_id",type=int)!=team.id:
        abort(400)
    try:
        (buy if action=="buy" else sell)(club,player_id)
        db.session.commit()
        flash("Transfer completed.","success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc),"error")
    if action == "buy":
        return redirect(url_for("career.market", q=request.form.get("q", "")[:80],
                                position=request.form.get("position", ""),
                                sort=request.form.get("sort", "player"),
                                direction=request.form.get("direction", "asc")))
    return redirect(url_for("career.overview"))
