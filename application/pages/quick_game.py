"""Quick match preparation, authoritative timeline and history."""
import time

from flask import Blueprint, render_template, session, url_for, redirect, request, abort, flash, jsonify
from flask_login import current_user, login_required

from application import db
from application.misc.match_engine import Club, FORMATIONS, TACTICS, MATCH_MINUTES, simulate, public_state
from application.models import Teams, Users, QuickMatch, Players
from application.misc.player_attributes import skills_for_players

quick_game = Blueprint("quick_game", __name__)


def selected_team():
    return db.session.get(Teams, current_user.team_id) if current_user.team_id else None


def opponent():
    opp_id = session.get("opp_id")
    try:
        return db.session.get(Teams, int(opp_id)) if opp_id else None
    except (ValueError, TypeError):
        return None


@quick_game.route("/quick-game.html")
def quick_games():
    return render_template("quick-game.html", user_team=selected_team())


@quick_game.route("/select-team.html")
def select_team():
    return render_template("select-team.html", user_team=selected_team())


@quick_game.route("/choose-opponent.html", methods=["GET", "POST"])
@login_required
def choose_opponent():
    home = selected_team()
    if request.method == "POST":
        team_id = request.form.get("team_id", type=int)
        if team_id is None or (home and team_id == home.id):
            abort(400)
        team = db.get_or_404(Teams, team_id)
        session["opp_id"] = team.id
        return redirect(url_for("quick_game.lineup"))
    clubs = Teams.query.order_by(Teams.league, Teams.name).all()
    return render_template("choose-opponent.html", user_team=home, clubs=[t for t in clubs if not home or t.id != home.id])


@quick_game.route("/lineup.html")
@login_required
def lineup():
    return render_template("lineup.html", user_team=selected_team(), opp_team=opponent(), formations=FORMATIONS, tactics=TACTICS)


def latest_match():
    return QuickMatch.query.filter_by(user_id=current_user.id).order_by(QuickMatch.id.desc()).first()


def state(match, now=None):
    return public_state(match.frames, (time.time() if now is None else now) - match.started_at)


@quick_game.route("/play.html")
@login_required
def play():
    match = latest_match()
    if match and not state(match)["finished"]:
        return redirect(url_for("quick_game.match_page", match_id=match.id))
    return redirect(url_for("quick_game.lineup"))


@quick_game.post("/matches/start")
@login_required
def start_match():
    # Serialize match starts by account on PostgreSQL; prevent parallel live matches.
    db.session.execute(db.select(Users).where(Users.id == current_user.id).with_for_update()).scalar_one()
    match = latest_match()
    if match and not state(match)["finished"]:
        return redirect(url_for("quick_game.match_page", match_id=match.id))
    home, away = selected_team(), opponent()
    formation = request.form.get("formation", "4-4-2")
    tactic = request.form.get("tactic", "balanced")
    if formation not in FORMATIONS or tactic not in TACTICS:
        abort(400)
    if not home or not away or home.id == away.id:
        flash("Choose two different teams before kick-off.", "error")
        return redirect(url_for("quick_game.lineup"))
    home_players = Players.query.filter_by(team_id=home.id).all()
    away_players = Players.query.filter_by(team_id=away.id).all()
    skills = skills_for_players(home_players + away_players)
    h = Club.from_team(home, home_players, skills)
    a = Club.from_team(away, away_players, skills)
    frames = simulate(h, a, formation, tactic)
    match = QuickMatch(user_id=current_user.id, started_at=time.time(), home={"name": h.name, "logo": home.logo, "estimated": h.estimated}, away={"name": a.name, "logo": away.logo, "estimated": a.estimated}, formation=formation, tactic=tactic, frames=frames)
    db.session.add(match)
    db.session.commit()
    return redirect(url_for("quick_game.match_page", match_id=match.id))


def owned_match(match_id):
    return QuickMatch.query.filter_by(id=match_id, user_id=current_user.id).first_or_404()


@quick_game.get("/matches/<int:match_id>")
@login_required
def match_page(match_id):
    match = owned_match(match_id)
    response = render_template("play.html", match=match, initial=state(match))
    return response, 200, {"Cache-Control": "no-store"}


@quick_game.get("/matches/<int:match_id>/state")
@login_required
def match_state(match_id):
    response = jsonify(state(owned_match(match_id)))
    response.headers["Cache-Control"] = "no-store"
    return response


@quick_game.get("/matches")
@login_required
def match_history():
    matches = QuickMatch.query.filter_by(user_id=current_user.id).order_by(QuickMatch.id.desc()).limit(30).all()
    return render_template("match-history.html", matches=[(m, state(m)) for m in matches])


# Old bookmarks lead to the unified opponent picker.
@quick_game.route("/opp-england.html")
@quick_game.route("/opp-spain.html")
@quick_game.route("/opp-italy.html")
@quick_game.route("/opp-germany.html")
@quick_game.route("/opp-france.html")
@quick_game.route("/opp-restofworld.html")
def legacy_opponents():
    return redirect(url_for("quick_game.choose_opponent"))
