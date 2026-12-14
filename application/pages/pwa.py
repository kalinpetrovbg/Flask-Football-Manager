"""Public install metadata and a network-only service worker."""
import re
from flask import Blueprint, Response, abort, current_app, jsonify, send_from_directory, url_for
from application.misc.app_icons import icon_png

pwa = Blueprint("pwa", __name__)
PACKAGE = "com.kalinpetrov.pythonmanager"

@pwa.get("/manifest.webmanifest")
def manifest():
    data = {
        "id": "/", "name": "PythonManager", "short_name": "PythonManager",
        "description": "Build your team, play 90-second matches and compete in tournaments.",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#f3f5f8", "theme_color": "#193e70",
        "icons": [
            {"src": url_for("pwa.icon", size=size), "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any"}
            for size in (192, 512)
        ] + [{"src": url_for("pwa.maskable_icon"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }
    response = jsonify(data)
    response.mimetype = "application/manifest+json"
    response.headers["Cache-Control"] = "no-cache"
    return response

@pwa.get("/app-icon/<int:size>.png")
def icon(size):
    if size not in (192, 512):
        abort(404)
    return Response(icon_png(size), mimetype="image/png", headers={"Cache-Control": "public, max-age=86400"})

@pwa.get("/app-icon/maskable.png")
def maskable_icon():
    return Response(icon_png(512, True), mimetype="image/png", headers={"Cache-Control": "public, max-age=86400"})

@pwa.get("/sw.js")
def worker():
    response = send_from_directory(current_app.static_folder + "/pwa", "sw.js", mimetype="application/javascript", max_age=0)
    response.headers["Service-Worker-Allowed"] = "/"
    return response

@pwa.get("/offline.html")
def offline():
    return send_from_directory(current_app.static_folder + "/pwa", "offline.html", max_age=0)

@pwa.get("/.well-known/assetlinks.json")
def assetlinks():
    fingerprints = list(dict.fromkeys(value.strip().upper() for value in current_app.config["ANDROID_SHA256_CERT_FINGERPRINTS"].split(",")
                        if re.fullmatch(r"(?:[0-9A-Fa-f]{2}:){31}[0-9A-Fa-f]{2}", value.strip())))
    data = [{"relation": ["delegate_permission/common.handle_all_urls"], "target": {
        "namespace": "android_app", "package_name": PACKAGE, "sha256_cert_fingerprints": fingerprints,
    }}] if fingerprints else []
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-cache"
    return response
