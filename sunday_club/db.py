"""SQLite storage, schema and the redacted audit log."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager

from . import util

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    is_owner INTEGER NOT NULL DEFAULT 0,
    approved_recipient INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS identities (
    channel TEXT NOT NULL,
    external_id TEXT NOT NULL,
    player_id TEXT NOT NULL REFERENCES players(id),
    PRIMARY KEY (channel, external_id)
);
CREATE TABLE IF NOT EXISTS rounds (
    id TEXT PRIMARY KEY,
    host_id TEXT NOT NULL REFERENCES players(id),
    tee_time_id TEXT NOT NULL,
    course_name TEXT NOT NULL,
    destination TEXT NOT NULL,
    start_at TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    fees_cents INTEGER,
    capacity INTEGER NOT NULL DEFAULT 4 CHECK (capacity BETWEEN 1 AND 4),
    data_status TEXT NOT NULL,
    source TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    price_basis TEXT NOT NULL DEFAULT 'green_fee_plus_fees'
        CHECK (price_basis IN ('green_fee_plus_fees','all_in')),
    trip_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rsvps (
    round_id TEXT NOT NULL REFERENCES rounds(id),
    player_id TEXT NOT NULL REFERENCES players(id),
    status TEXT NOT NULL CHECK (status IN ('confirmed','waitlisted','declined','cancelled')),
    role TEXT NOT NULL DEFAULT 'guest' CHECK (role IN ('host','guest')),
    seq INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (round_id, player_id)
);
CREATE TABLE IF NOT EXISTS invitations (
    round_id TEXT NOT NULL REFERENCES rounds(id),
    player_id TEXT NOT NULL REFERENCES players(id),
    transport TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    PRIMARY KEY (round_id, player_id)
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transport TEXT NOT NULL,
    to_player TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_id TEXT NOT NULL REFERENCES rounds(id),
    fingerprint TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending','approved','invalidated','rejected')),
    requested_at TEXT NOT NULL,
    decided_by TEXT,
    decided_at TEXT,
    invalidated_reason TEXT
);
CREATE TABLE IF NOT EXISTS trips (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    request TEXT NOT NULL,
    plan TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supplied_offers (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    supplied_by TEXT NOT NULL,
    offer TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT,
    detail TEXT NOT NULL DEFAULT '{}'
);
"""


def connect(path=None) -> sqlite3.Connection:
    """Open the database in autocommit mode; callers wrap writes in tx()."""
    p = path or util.db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def tx(conn: sqlite3.Connection):
    """One atomic write transaction. BEGIN IMMEDIATE takes the write lock up
    front, so two RSVPs can never both read 'one seat left'."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


# Keys whose values must never reach the audit log.
_REDACT = {"external_id", "sender_id", "token", "body", "phone", "email"}


def redact(detail: dict) -> dict:
    out = {}
    for key, value in detail.items():
        if key in _REDACT:
            out[key] = "[redacted]"
        elif isinstance(value, dict):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


def audit(conn, actor: str, action: str, entity: str, from_state=None, to_state=None, **detail):
    conn.execute(
        "INSERT INTO audit_log (at, actor, action, entity, from_state, to_state, detail)"
        " VALUES (?,?,?,?,?,?,?)",
        (util.now().isoformat(), actor, action, entity, from_state, to_state,
         json.dumps(redact(detail), sort_keys=True)),
    )


def setting(conn, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


TABLES = ("supplied_offers", "audit_log", "approvals", "outbox", "invitations", "rsvps", "rounds", "trips",
          "identities", "players", "settings")


def recreate(conn):
    """Drop and rebuild every table (used by reset, so schema changes apply)."""
    conn.execute("PRAGMA foreign_keys = OFF")
    for table in TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)


def audit_rows(conn, limit: int = 50, entity: str | None = None) -> list[dict]:
    sql = "SELECT * FROM audit_log"
    args: list = []
    if entity:
        sql += " WHERE entity = ?"
        args.append(entity)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    rows = [dict(r) for r in conn.execute(sql, args)]
    for r in rows:
        r["detail"] = json.loads(r["detail"])
    return list(reversed(rows))
