"""Flask configuration."""
from os import environ, path
from secrets import token_hex

from dotenv import load_dotenv

basedir = path.abspath(path.dirname(__file__))
load_dotenv(path.join(basedir, ".env"))


class Config:
    """Local-development defaults; configure explicit secrets for deployment."""

    SECRET_KEY = environ.get("SECRET_KEY") or token_hex(32)
    SQLALCHEMY_DATABASE_URI = environ.get(
        "SQLALCHEMY_DATABASE_URI",
        "sqlite:///" + path.join(basedir, "db.sqlite3"),
    )
    AUTO_INIT_DB = environ.get("AUTO_INIT_DB", "1") == "1"
    SQLALCHEMY_ECHO = False
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    TRUST_LOCAL_PROXY = environ.get("TRUST_LOCAL_PROXY", "1" if not AUTO_INIT_DB else "0") == "1"
    SESSION_COOKIE_SECURE = TRUST_LOCAL_PROXY
    REMEMBER_COOKIE_SECURE = TRUST_LOCAL_PROXY
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 64 * 1024
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    ANDROID_SHA256_CERT_FINGERPRINTS = environ.get("ANDROID_SHA256_CERT_FINGERPRINTS", "")
