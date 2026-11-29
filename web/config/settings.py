import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from .deployment import postgres_database, required


BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
HOSTED_DEMO = os.environ.get("DISPENSALUD_HOSTED_DEMO", "0") == "1"
FIREBASE_EMULATORS = DEBUG and os.environ.get("DISPENSALUD_FIREBASE_EMULATORS", "0") == "1"
REGISTRATION_ENABLED = os.environ.get("DISPENSALUD_REGISTRATION_ENABLED", "1" if DEBUG and not HOSTED_DEMO else "0") == "1"
if HOSTED_DEMO and DEBUG:
    raise ImproperlyConfigured("La demo alojada no admite DJANGO_DEBUG=1.")
DATA_DIR = Path(os.environ.get("DJANGO_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Configura DJANGO_SECRET_KEY antes de publicar la web.")
    key_path = DATA_DIR / "session-key"
    try:
        with key_path.open("x", encoding="utf-8") as key_file:
            key_file.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    SECRET_KEY = key_path.read_text(encoding="utf-8")

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
CSRF_TRUSTED_ORIGINS = [v for v in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if v]
if os.environ.get("DJANGO_BEHIND_PROXY", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if HOSTED_DEMO:
    hostname = required(os.environ, "RENDER_EXTERNAL_HOSTNAME")
    ALLOWED_HOSTS = [hostname]
    CSRF_TRUSTED_ORIGINS = [f"https://{hostname}"]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    if len(SECRET_KEY) < 50:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY debe tener al menos 50 caracteres.")
INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "rest_framework", "corsheaders", "portal", "inventory"]
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "portal.middleware.BrowserSecurityMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "sessions.sqlite3"}}
DATABASES["default"]["OPTIONS"] = {"timeout": 10}
if HOSTED_DEMO:
    DATABASES = {"default": postgres_database(os.environ)}
LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_AGE = 28800
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_SSL_REDIRECT = not DEBUG
SECURE_REDIRECT_EXEMPT = [r"^salud/$"]
SECURE_HSTS_SECONDS = 3600 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
API_BASE_URL = os.environ.get("DISPENSALUD_API_URL", "http://127.0.0.1:8080/api/v1").rstrip("/")
FIREBASE_PROJECT_ID = "demo-dispensalud-web" if FIREBASE_EMULATORS else "dispensalud-130f5"
FIREBASE_WEB_API_KEY = os.environ.get("FIREBASE_WEB_API_KEY", "AIzaSyC5gYbQx1b2Da1YURyBvC_r9ZW4UEtcyBY")
PRIVATE_PHOTO_ROOT = DATA_DIR / "private-photos"
PRIVATE_PHOTO_UID_BYTES = 8 * 1024 * 1024
PRIVATE_PHOTO_TOTAL_BYTES = 128 * 1024 * 1024
PRIVATE_PHOTO_UID_COUNT = 64

# Optional prescription extraction. Credentials never reach templates or the APK.
AI_ENABLED = os.environ.get("DISPENSALUD_AI_ENABLED", "0") == "1"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
AI_MODEL = os.environ.get("DISPENSALUD_AI_MODEL", "gemini-3.5-flash-lite")
AI_LOCAL_CONFIG = os.environ.get("DISPENSALUD_AI_LOCAL_CONFIG", "1") == "1"
AI_LOCAL_CONFIG_PATH = BASE_DIR.parent / "data/ai.local.json"
AI_USAGE_DIR = DATA_DIR / "private-ai"
AI_DAILY_PER_UID = max(1, int(os.environ.get("DISPENSALUD_AI_DAILY_PER_UID", "5")))
AI_DAILY_TOTAL = max(1, int(os.environ.get("DISPENSALUD_AI_DAILY_TOTAL", "20")))

# The React client uses bearer identity, never Django's administrator session.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["inventory.authentication.FirebaseAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["inventory.parsers.InventoryJSONParser"],
    "EXCEPTION_HANDLER": "inventory.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "inventory.pagination.InventoryPagination",
    "PAGE_SIZE": 20,
}
CORS_ALLOWED_ORIGINS = [v.strip() for v in os.environ.get(
    "DJANGO_CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173" if DEBUG else ""
).split(",") if v.strip()]
CORS_URLS_REGEX = r"^/api/inventory/v1/.*$"
CORS_ALLOW_CREDENTIALS = False
CORS_ALLOW_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
CORS_ALLOW_HEADERS = ["authorization", "content-type", "if-match"]
CORS_PREFLIGHT_MAX_AGE = 600
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# Optional Spring management service; the public Firebase portal works without it.
from urllib.parse import urlsplit
SPRING_API_URL = os.environ.get("DISPENSALUD_SPRING_URL", "").rstrip("/")
if SPRING_API_URL:
    spring_uri = urlsplit(SPRING_API_URL)
    if (spring_uri.scheme != "http" or spring_uri.hostname != "127.0.0.1" or
            spring_uri.username or spring_uri.password or spring_uri.path or spring_uri.query or spring_uri.fragment):
        raise ImproperlyConfigured("DISPENSALUD_SPRING_URL debe ser un servicio HTTP en loopback 127.0.0.1.")
    if FIREBASE_EMULATORS and not DEBUG:
        raise ImproperlyConfigured("La integración con emuladores solo se admite en desarrollo DEBUG.")
