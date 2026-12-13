"""Quick match preparation, authoritative timeline and history."""
import time

from flask import Blueprint, render_template, session, url_for, redirect, request, abort, flash, jsonify
from flask_login import current_user, login_required

from application import db
from application.misc.match_engine import Club, FORMATIONS, TACTICS, TACTIC_LABELS, TACTIC_NOTES, MATCH_MINUTES, simulate, public_state
from application.models import Teams, Users, QuickMatch, Players, LineupPreference, CompetitionSeason
from application.misc.player_attributes import skills_for_players
from application.misc.career import home_roster, career_for
from application.misc.competitions import next_opponent, CUP_KINDS
from application.misc.multiplayer import matches_for
from application.misc.lineups import requirements, auto_selection, validate_selection, POSITION_LABELS, position_rating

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
        session.pop("competition_id",None)
        session["opp_id"] = team.id
        return redirect(url_for("quick_game.lineup"))
    clubs = Teams.query.order_by(Teams.league, Teams.name).all()
    return render_template("choose-opponent.html", user_team=home, clubs=[t for t in clubs if not home or t.id != home.id])


def roster(team):
    return Players.query.filter_by(team_id=team.id).order_by(Players.id).all() if team else []


def preference(team):
    return db.session.get(LineupPreference, (current_user.id, team.id)) if team else None


def save_preference(team, formation, tactic, starters, bench):
    saved = preference(team)
    if saved is None:
        saved = LineupPreference(user_id=current_user.id, team_id=team.id)
        db.session.add(saved)
    saved.formation = formation
    saved.tactic = tactic
    saved.starter_ids = [p.id for p in starters]
    saved.bench_ids = [p.id for p in bench]


def resolve_selection(team, players, formation):
    if request.form.get("selection_mode") == "manual":
        if request.form.get("team_id", type=int) != team.id:
            raise ValueError("Your selected club changed. Open the lineup again.")
        try:
            starters = [int(x) for x in request.form.getlist("starter")]
            bench = [int(x) for x in request.form.getlist("reserve")]
        except ValueError:
            raise ValueError("Invalid player selection.") from None
    else:
        saved = preference(team)
        if saved and saved.formation == formation:
            try:
                return validate_selection(players, formation, saved.starter_ids, saved.bench_ids)
            except ValueError:
                pass
        starters, bench = auto_selection(players, formation)
    return validate_selection(players, formation, starters, bench)


@quick_game.route("/lineup.html")
@login_required
def lineup():
    home = selected_team()
    away = opponent()
    competition = db.session.get(CompetitionSeason,session.get("competition_id")) if session.get("competition_id") else None
    if not competition or competition.user_id!=current_user.id or not home or competition.team_id!=home.id or competition.finished or competition.pending_match_id or not away or next_opponent(competition)!=away.id:
        competition=None
        session.pop("competition_id",None)
    players = home_roster(current_user.id,home)
    saved = preference(home)
    formation = request.args.get("formation", saved.formation if saved else "4-4-2")
    tactic = request.args.get("tactic", saved.tactic if saved else "balanced")
    if formation not in FORMATIONS or tactic not in TACTICS:
        abort(400)
    starter_ids, bench_ids = auto_selection(players, formation)
    if saved and saved.formation == formation and not request.args.get("auto"):
        try:
            validate_selection(players, formation, saved.starter_ids, saved.bench_ids)
            starter_ids, bench_ids = saved.starter_ids, saved.bench_ids
        except ValueError:
            flash("Your squad changed. Review the new automatic selection.", "error")
    groups = [(pos, label, sorted((p for p in players if p.position == pos), key=lambda p: (-position_rating(p), p.id))) for pos,label in POSITION_LABELS.items()]
    try:
        validate_selection(players, formation, starter_ids, bench_ids)
        ready = True
    except ValueError:
        ready = False
    # Preview team strengths from actual selected players; no future match state.
    selected=[p for p in players if p.id in starter_ids]
    opp_players=roster(away)
    opp_ids,_=auto_selection(opp_players,"4-4-2")
    opp_xi=[p for p in opp_players if p.id in opp_ids]
    def strengths(group):
        return [round(sum(getattr(p,k) or 0 for p in group)/len(group)) for k in ("attack","middle","defence")] if group else [0,0,0]
    scouting=list(zip(("Attack","Midfield","Defence"),strengths(selected),strengths(opp_xi))) if ready and len(opp_xi)==11 else []
    return render_template("lineup.html", user_team=home, opp_team=away, formations=FORMATIONS, tactics=TACTICS, scouting=scouting,
                           formation=formation, tactic=tactic, tactic_labels=TACTIC_LABELS, tactic_notes=TACTIC_NOTES, groups=groups, required=requirements(formation), formation_requirements={shape: requirements(shape) for shape in FORMATIONS},
                           starter_ids=starter_ids, bench_ids=bench_ids, ready=ready,
                           bench_target=min(7, max(0, sum(len(g[2]) for g in groups)-11)), position_rating=position_rating, competition=competition)


@quick_game.post("/lineup/save")
@login_required
def save_lineup():
    home = selected_team()
    if not home:
        abort(400)
    db.session.execute(db.select(Users).where(Users.id == current_user.id).with_for_update()).scalar_one()
    formation = request.form.get("formation", "4-4-2")
    tactic = request.form.get("tactic", "balanced")
    if formation not in FORMATIONS or tactic not in TACTICS:
        abort(400)
    try:
        starters, bench = resolve_selection(home, home_roster(current_user.id,home), formation)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("quick_game.lineup", formation=formation, tactic=tactic))
    save_preference(home, formation, tactic, starters, bench)
    db.session.commit()
    flash("Lineup saved.", "success")
    return redirect(url_for("quick_game.lineup"))


def latest_match():
    return matches_for(current_user.id).order_by(QuickMatch.id.desc()).first()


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
    competition=None
    if request.form.get("competition_id"):
        competition_id=request.form.get("competition_id",type=int)
        competition=CompetitionSeason.query.filter_by(id=competition_id,user_id=current_user.id).first_or_404()
        if competition.team_id!=home.id or competition.finished or competition.pending_match_id or next_opponent(competition)!=away.id or not career_for(current_user.id,home.id):
            abort(409)
    home_players, away_players = home_roster(current_user.id,home), roster(away)
    try:
        starters, bench = resolve_selection(home, home_players, formation)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("quick_game.lineup", formation=formation, tactic=tactic))
    for away_formation in FORMATIONS:
        away_ids, away_bench_ids = auto_selection(away_players, away_formation)
        try:
            away_starters, away_bench = validate_selection(away_players, away_formation, away_ids, away_bench_ids)
            break
        except ValueError:
            continue
    else:
        flash("The opponent does not have enough players to field a valid starting XI.", "error")
        return redirect(url_for("quick_game.lineup", formation=formation, tactic=tactic))
    skills = skills_for_players(home_players + away_players)
    h = Club.from_team(home, home_players, skills)
    a = Club.from_team(away, away_players, skills)
    home_by_id = {p.id: p for p in h.players}
    away_by_id = {p.id: p for p in a.players}
    home_xi = tuple(home_by_id[p.id] for p in starters)
    away_xi = tuple(away_by_id[p.id] for p in away_starters)
    # Form is private to the manager and derived only from completed home matches.
    recent = QuickMatch.query.filter_by(user_id=current_user.id).filter(
        QuickMatch.started_at <= time.time()-MATCH_MINUTES).order_by(QuickMatch.id.desc()).limit(10).all()
    form_samples = {}
    for previous in recent:
        if time.time()-previous.started_at<len(previous.frames) or previous.home.get("team_id") != home.id:
            continue
        for rating in previous.frames[-1].get("ratings", [[],[]])[0]:
            if rating.get("id") is not None:
                form_samples.setdefault(rating["id"], []).append(rating["rating"])
    home_form = {i: max(.90,min(1.10,1+(sum(v)/len(v)-6)*.035)) for i,v in form_samples.items()}
    frames = simulate(h, a, formation, tactic, home_lineup=home_xi, away_lineup=away_xi, away_formation=away_formation,
                      home_bench=tuple(home_by_id[p.id] for p in bench),
                      away_bench=tuple(away_by_id[p.id] for p in away_bench), home_form=home_form, knockout=bool(competition and competition.kind in CUP_KINDS))
    save_preference(home, formation, tactic, starters, bench)

    def snapshot(team, club, xi, reserves, shape):
        def entry(p):
            return {"id": p.id, "name": p.name, "position": p.position}
        return {"team_id": team.id, "name": club.name, "logo": team.logo, "estimated": club.estimated,
                "formation": shape, "starters": [entry(p) for p in xi],
                "bench": [entry(p) for p in reserves]}

    match = QuickMatch(user_id=current_user.id, started_at=time.time(),
                       home=snapshot(home, h, home_xi, [home_by_id[p.id] for p in bench], formation),
                       away=snapshot(away, a, away_xi, [away_by_id[p.id] for p in away_bench], away_formation),
                       formation=formation, tactic=tactic, frames=frames)
    if competition:
        match.home={**match.home,"competition_id":competition.id,"competition_kind":competition.kind}
    db.session.add(match)
    db.session.flush()
    if competition:
        competition.pending_match_id=match.id
        session.pop("competition_id",None)
    db.session.commit()
    return redirect(url_for("quick_game.match_page", match_id=match.id))


def owned_match(match_id):
    return matches_for(current_user.id).filter(QuickMatch.id==match_id).first_or_404()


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
    matches = matches_for(current_user.id).order_by(QuickMatch.id.desc()).limit(30).all()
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
