"""Fail closed before production Gunicorn starts; no environment values printed."""
import os
from pathlib import Path
import sys

def require(condition, message):
    if not condition:
        sys.exit(message)


require(sys.platform == "linux" and (3, 14, 4) <= sys.version_info[:3] < (3, 15), "Review Linux/Python runtime.")
require(os.environ.get("DJANGO_DEBUG") == "0", "DEBUG must be disabled.")
require(os.environ.get("DJANGO_DATA_DIR") == "/srv/dispensalud-web/shared", "Unexpected data directory.")
require(os.environ.get("DISPENSALUD_AI_LOCAL_CONFIG") == "0", "Local AI configuration must be disabled.")
root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "web"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
from django.conf import settings
require(not settings.DEBUG and not settings.HOSTED_DEMO and not settings.FIREBASE_EMULATORS, "Unexpected runtime mode.")
require(len(settings.SECRET_KEY) >= 50, "Missing existing Django secret.")
require(settings.SPRING_API_URL == "http://127.0.0.1:8091", "Unexpected Spring endpoint.")
require(settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https"), "Missing HTTPS proxy settings.")
require(settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE and settings.SECURE_SSL_REDIRECT, "HTTPS/cookies required.")
require(not settings.SECURE_HSTS_INCLUDE_SUBDOMAINS and not settings.SECURE_HSTS_PRELOAD, "Unexpected global HSTS.")
for name in ["portal/firebase/app.js", "portal/firebase/inventory-client.js", "portal/firebase/panel-web.css"]:
    require((settings.STATIC_ROOT / name).is_file(), "Missing prebuilt static asset.")
print("Production checks passed.")
