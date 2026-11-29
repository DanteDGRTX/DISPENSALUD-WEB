from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import sqlite3

from django.conf import settings

from .errors import ExtractionError


def reserve(uid, request_id, content):
    """Persistent usage counters only: no image, prescription text, name or raw UID."""
    root = Path(settings.AI_USAGE_DIR)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = hashlib.sha256(uid.encode()).hexdigest()
    digest = hashlib.sha256(content).hexdigest()
    day = datetime.now(timezone.utc).date()
    with closing(sqlite3.connect(root / "usage.sqlite3", timeout=3)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS requests (identity TEXT, request_id TEXT, digest TEXT, day TEXT, PRIMARY KEY(identity,request_id))")
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM requests WHERE day < ?", ((day - timedelta(days=7)).isoformat(),))
        previous = db.execute("SELECT digest FROM requests WHERE identity=? AND request_id=?", (identity, request_id)).fetchone()
        if previous:
            raise ExtractionError("REQUEST_ALREADY_SENT", "Esta solicitud ya se envió. Comprueba el resultado antes de reintentar con una solicitud nueva.", 409)
        own = db.execute("SELECT COUNT(*) FROM requests WHERE identity=? AND day=?", (identity, day.isoformat())).fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM requests WHERE day=?", (day.isoformat(),)).fetchone()[0]
        if own >= settings.AI_DAILY_PER_UID or total >= settings.AI_DAILY_TOTAL:
            raise ExtractionError("AI_RATE_LIMITED", "Se alcanzó el límite diario de análisis. Continúa con el registro manual.", 429)
        db.execute("INSERT INTO requests VALUES (?,?,?,?)", (identity, request_id, digest, day.isoformat()))
