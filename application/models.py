"""Data models."""
from flask_login import UserMixin, AnonymousUserMixin

from application import db, login_manager


class Users(db.Model, UserMixin):
    """Default users database model."""

    __tablename__ = "fm_users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String, unique=True)
    password = db.Column(db.String)

    team_id = db.Column(db.Integer, default=None)

    def __repr__(self):
        return f"User {self.username}"


class Teams(db.Model):
    """Build teams datatable model."""

    __tablename__ = "fm_teams"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False, unique=True)
    logo = db.Column(db.Text, default="no-logo")
    league = db.Column(db.String, nullable=False)
    overall = db.Column(db.Integer, default=0)
    attack = db.Column(db.Integer, default=0)
    middle = db.Column(db.Integer, default=0)
    defence = db.Column(db.Integer, default=0)

    def __repr__(self):
        return str(self.name)


class TeamOwnership(db.Model):
    """Ownership is independent of the team selected for a match."""

    __tablename__ = "fm_team_ownership"
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id), nullable=False, index=True)


class Players(db.Model):
    """Build all players' data model."""

    __tablename__ = "fm_players"
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String, nullable=True)
    last_name = db.Column(db.String, nullable=True)
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), nullable=True)
    position = db.Column(db.String, default="NA")
    overall = db.Column(db.Integer, default=0)
    attack = db.Column(db.Integer, default=0)
    middle = db.Column(db.Integer, default=0)
    defence = db.Column(db.Integer, default=0)

    def __repr__(self):
        return self.first_name


class PlayerAttributes(db.Model):
    """Versioned individual game attributes, separate from legacy player columns."""
    __tablename__ = "fm_player_attributes"
    player_id = db.Column(db.Integer, db.ForeignKey(Players.id, ondelete="CASCADE"), primary_key=True)
    skills = db.Column(db.JSON, nullable=False)


class LineupPreference(db.Model):
    """Private saved selection per manager and club."""
    __tablename__ = "fm_lineup_preferences"
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id, ondelete="CASCADE"), primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id, ondelete="CASCADE"), primary_key=True)
    formation = db.Column(db.String(8), nullable=False)
    tactic = db.Column(db.String(16), nullable=False)
    starter_ids = db.Column(db.JSON, nullable=False)
    bench_ids = db.Column(db.JSON, nullable=False)


class ManagedClub(db.Model):
    """A manager's independent catalog-based career and game budget."""
    __tablename__ = "fm_managed_clubs"
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id, ondelete="CASCADE"), primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), primary_key=True)
    player_ids = db.Column(db.JSON, nullable=False)
    balance = db.Column(db.BigInteger, nullable=False)


class ClubTransaction(db.Model):
    """Append-only ledger; unique settlement key prevents duplicate payouts."""
    __tablename__ = "fm_club_transactions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id, ondelete="CASCADE"), nullable=False, index=True)
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), nullable=False)
    description = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.BigInteger, nullable=False)
    created_at = db.Column(db.Float, nullable=False)
    settlement_key = db.Column(db.String(100), unique=True, nullable=True)


class QuickMatch(db.Model):
    """Immutable match snapshots; result visibility is controlled by server time."""

    __tablename__ = "fm_quick_matches"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id), nullable=False, index=True)
    started_at = db.Column(db.Float, nullable=False)
    home = db.Column(db.JSON, nullable=False)
    away = db.Column(db.JSON, nullable=False)
    formation = db.Column(db.String(8), nullable=False)
    tactic = db.Column(db.String(16), nullable=False)
    frames = db.Column(db.JSON, nullable=False)


class CompetitionSeason(db.Model):
    """Private league or knockout season with one pending competitive fixture."""
    __tablename__ = "fm_competition_seasons"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey(Users.id, ondelete="CASCADE"), nullable=False, index=True)
    team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), nullable=False)
    kind = db.Column(db.String(12), nullable=False)
    data = db.Column(db.JSON, nullable=False)
    pending_match_id = db.Column(db.Integer, db.ForeignKey(QuickMatch.id), nullable=True)
    finished = db.Column(db.Boolean, nullable=False, default=False)


class MatchChallenge(db.Model):
    """Private invitation to a shared match between two managers."""
    __tablename__ = "fm_match_challenges"
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey(Users.id), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey(Users.id), nullable=False, index=True)
    sender_team_id = db.Column(db.Integer, db.ForeignKey(Teams.id), nullable=False)
    created_at = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pending")
    match_id = db.Column(db.Integer, db.ForeignKey(QuickMatch.id), nullable=True, unique=True)


class AnonymousUser(AnonymousUserMixin):
    """For non logged users."""

    def __init__(self):
        self.username = "Anonymous"
        self.team_id = None


login_manager.anonymous_user = AnonymousUser
