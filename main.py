"""Compatibility entry point for local development."""
from wsgi import app

if __name__ == "__main__":
    app.run()
