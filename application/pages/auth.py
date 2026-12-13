from flask import Blueprint, render_template, redirect, request, flash, url_for, session
from flask_login import logout_user, login_required, login_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.exc import IntegrityError

from application import db, login_manager
from application.models import Teams, Users, ClubTransaction
from application.misc.career import view_team, career_for, is_catalog

auth = Blueprint("auth", __name__)


@login_manager.user_loader
def load_user(user_id):
    """Get user function."""
    try:
        return db.session.get(Users, int(user_id))
    except (TypeError, ValueError):
        return None


@auth.route("/login.html", methods=["GET", "POST"])
def login():
    """Renders Login page."""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        remember = True if request.form.get("remember") else False

        user = Users.query.filter_by(username=username).first()

        if not user or not password or len(password) > 256 or not user.password or not check_password_hash(user.password, password):
            flash("Please check your login details and try again.")
            return render_template("login.html")

        session.clear()
        login_user(user, remember=remember)
        return redirect("/profile.html")  # Todo

    elif request.method == "GET":
        return render_template("login.html")


@auth.route("/logout.html", methods=["POST"])
@login_required
def logout():
    """Renders Logout page."""

    session.clear()
    logout_user()
    return redirect("/")


@auth.route("/signup.html", methods=["GET", "POST"])
def signup():
    """Renders Signup page."""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not 3 <= len(username) <= 64 or not 8 <= len(password) <= 256:
            flash("Use a username of 3–64 characters and a password of 8–256 characters.")
            return redirect(url_for("auth.signup"))

        existing_user = Users.query.filter_by(username=username).first()

        if existing_user:
            flash("There is already an user with this username.")
            return redirect("/signup.html")

        user = Users()
        user.username = username
        user.password = generate_password_hash(password, method="pbkdf2:sha256")

        try:
            db.session.add(user)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("There is already a user with this username.")
            return redirect(url_for("auth.signup"))

        return redirect(url_for("auth.login"))
    else:
        return render_template("signup.html")


@auth.route("/profile.html")
def profile():
    """Renders Profile page."""

    user = current_user
    if not current_user.is_authenticated:
        return redirect(url_for("auth.nologin"))

    team = db.session.get(Teams, user.team_id) if user.team_id else None
    user_team = view_team(user.id, team)
    club = career_for(user.id, team.id) if team else None
    transactions = ClubTransaction.query.filter_by(user_id=user.id, team_id=team.id).order_by(
        ClubTransaction.id.desc()).limit(5).all() if club else []
    opp_id = session.get("opp_id")
    opp_team = db.session.get(Teams, opp_id) if opp_id else None
    return render_template(
        "profile.html", user=user, user_team=user_team, opp_team=opp_team,
        club=club, transactions=transactions, eligible=is_catalog(team)
    )


@auth.route("/no-login.html")
def nologin():
    """Error page for unauthorized users."""

    return render_template("no-login.html")
