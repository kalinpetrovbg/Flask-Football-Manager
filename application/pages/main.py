import random

from flask import Blueprint, render_template, redirect, url_for, request, flash, abort
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from application import db
from application.misc.names import spanish_l_names, spanish_f_names
from application.misc.oponents import teams_data
from application.models import Teams, Players, TeamOwnership, PlayerAttributes

from application.misc.player_attributes import GROUPS, LABELS, skills_for_players, generate_skills
from application.misc.expanded_rosters import DEMO_CLUB_NAMES
from application.misc.career import career_for, home_roster, view_team, activate, is_catalog, lock_manager

main = Blueprint("main", __name__)


@main.route("/", methods=['GET'])
def index():
    """Homepage."""

    user = current_user
    user_team = Teams.query.filter_by(id=user.team_id).first()

    clubs = Teams.query.filter(Teams.logo != "no-logo").order_by(Teams.name).limit(6).all()
    return render_template("index.html", user_team=view_team(current_user.id if current_user.is_authenticated else None,user_team), clubs=clubs)


@main.route("/settings.html")
def settings():
    """Renders Settings page."""

    user = current_user
    user_team = Teams.query.filter_by(id=user.team_id).first()
    return render_template("settings.html", user_team=user_team)


@main.route("/squad.html")
@login_required
def squad():
    team = db.session.get(Teams, current_user.team_id) if current_user.team_id else None
    if team is None:
        return redirect(url_for("quick_game.select_team"))
    return redirect(url_for("main.team_page", team_id=team.id))


@main.route("/team/<int:team_id>.html")
def team_page(team_id):
    """Renders a page for each team."""

    user = current_user
    user_team = Teams.query.filter_by(id=user.team_id).first()
    team = db.get_or_404(Teams, team_id)
    private = current_user.is_authenticated and current_user.team_id == team.id and career_for(current_user.id,team.id)
    players = home_roster(current_user.id,team) if private else Players.query.filter_by(team_id=team.id).all()
    if private:
        team = view_team(current_user.id,team)
    order = {"GK": 0, "DEF": 1, "MID": 2, "ATT": 3}
    players.sort(key=lambda p: (order.get(p.position, 4), -(p.overall or 0), p.id))
    ownership = db.session.get(TeamOwnership, team_id)
    can_edit = current_user.is_authenticated and ownership is not None and ownership.user_id == current_user.id
    return render_template("team.html", team=team, players=players, user_team=user_team, can_edit=can_edit, demo=team.name in DEMO_CLUB_NAMES, private=private)


@main.get("/player/<int:player_id>.html")
def player_page(player_id):
    player = db.get_or_404(Players, player_id)
    team = db.session.get(Teams, player.team_id) if player.team_id else None
    return render_template("player.html", player=player, team=team, groups=GROUPS, labels=LABELS,
                           skills=skills_for_players([player])[player.id])


@main.route("/existing.html", methods=["POST", "GET"])
@login_required
def existing_teams():
    """Renders Select your team page."""

    user = current_user

    if request.method == "POST":
        selected_id = request.form.get("team_id", type=int)
        if selected_id is None:
            abort(400)
        selected = db.get_or_404(Teams, selected_id)
        lock_manager(user.id)
        user.team_id = selected.id
        if is_catalog(selected):
            activate(user.id,selected)
        db.session.commit()

        return redirect(url_for("auth.profile"))

    else:
        user_team = Teams.query.filter_by(id=user.team_id).first()
        teams = Teams.query.order_by(Teams.league, Teams.name).all()
        data = teams_data(teams)

        return render_template("existing.html", data=data, user_team=user_team)


@main.route("/build-team.html", methods=["GET", "POST"])
@login_required
def build_team():
    """Renders build your team page."""

    user = current_user
    user_team = Teams.query.filter_by(id=user.team_id).first()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        league = request.form.get("league", "").strip()
        if not name or not league or len(name) > 80 or len(league) > 80:
            flash("Please enter a valid team name and league.", "error")
        else:
            team = Teams(name=name, league=league)
            try:
                db.session.add(team)
                db.session.flush()
                db.session.add(TeamOwnership(team_id=team.id, user_id=user.id))
                user.team_id = team.id
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("This team name is already in use.", "error")
                return render_template("build-team.html", user_team=user_team)
            return redirect(url_for("main.add_players", team_id=team.id))

    return render_template("build-team.html", user_team=user_team)


@main.route("/add-players/<int:team_id>.html", methods=["GET", "POST"])
@login_required
def add_players(team_id):
    """Only the recorded owner may change the roster."""
    team = db.get_or_404(Teams, team_id)
    ownership = db.session.get(TeamOwnership, team_id)
    if ownership is None or ownership.user_id != current_user.id:
        abort(403)

    user = current_user
    user_team = Teams.query.filter_by(id=user.team_id).first()

    if request.method == "POST":
        team = Teams.query.filter_by(id=team_id).first()
        players = Players.query.filter_by(team_id=team.id).all()
        player = ""
        position = request.form.get("position")

        if position not in {"GK", "DEF", "MID", "ATT"}:
            abort(400)

        else:
            if position == "GK":
                player = Players(
                    first_name=random.choice(spanish_f_names),
                    last_name=random.choice(spanish_l_names),
                    position="GK",
                    team_id=team_id,
                    attack=random.randint(1, 5),
                    middle=random.randint(1, 10),
                    defence=random.randint(60, 85),
                )
            elif position == "DEF":
                player = Players(
                    first_name=random.choice(spanish_f_names),
                    last_name=random.choice(spanish_l_names),
                    position="DEF",
                    team_id=team_id,
                    attack=random.randint(10, 30),
                    middle=random.randint(20, 40),
                    defence=random.randint(60, 85),
                )

            elif position == "MID":
                player = Players(
                    first_name=random.choice(spanish_f_names),
                    last_name=random.choice(spanish_l_names),
                    position="MID",
                    team_id=team_id,
                    attack=random.randint(15, 35),
                    middle=random.randint(60, 85),
                    defence=random.randint(15, 35),
                )

            elif position == "ATT":
                player = Players(
                    first_name=random.choice(spanish_f_names),
                    last_name=random.choice(spanish_l_names),
                    position="ATT",
                    team_id=team_id,
                    attack=random.randint(60, 85),
                    middle=random.randint(20, 40),
                    defence=random.randint(10, 30),
                )

            player.overall = round((player.attack + player.middle + player.defence) / 3)

            db.session.add(player)
            db.session.flush()
            db.session.add(PlayerAttributes(player_id=player.id, skills=generate_skills(player)))

            total_attack = (
                db.session.query(func.avg(Players.attack))
                    .filter(Players.team_id == team_id).scalar()
            )
            team.attack = round(total_attack)
            total_middle = (
                db.session.query(func.avg(Players.middle))
                    .filter(Players.team_id == team_id).scalar()
            )
            team.middle = round(total_middle)
            total_defence = (
                db.session.query(func.avg(Players.defence))
                    .filter(Players.team_id == team_id)
                    .scalar()
            )
            team.defence = round(total_defence)

            team_overall = round((team.attack + team.middle + team.defence) / 3)
            team.overall = team_overall

            db.session.merge(team)
            db.session.commit()

            flash("Your player has been created.")
            return redirect(url_for("main.add_players", team_id=team_id))
    else:
        team = Teams.query.filter_by(id=team_id).first()
        players = Players.query.filter_by(team_id=team.id).all()

        return render_template(
            "add-players.html",
            team_id=team_id,
            team=team,
            players=players,
            user_team=user_team,
        )
