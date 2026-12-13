import json
import os
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager


class Conflict(Exception):
    pass


@contextmanager
def tx():
    with (
        closing(
            sqlite3.connect(os.getenv("RELAY_DB", "relay.sqlite3"), timeout=8)
        ) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        yield db


def init():
    with tx() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, created INTEGER, payload TEXT, state TEXT, capability TEXT)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS assignments (trade TEXT PRIMARY KEY, owner TEXT, note TEXT, version INTEGER)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS log (id TEXT, time INTEGER, action TEXT, trade TEXT)"
        )


def current(db, trade):
    row = db.execute(
        "SELECT owner,note,version FROM assignments WHERE trade=?", (trade,)
    ).fetchone()
    return dict(zip(["owner", "note", "version"], row or ("—", "—", 0)))


def event(db, key, state, trade):
    db.execute(
        "INSERT INTO log VALUES (?,?,?,?)", (key, int(time.time()), state, trade)
    )


def propose(fields):
    key = secrets.token_urlsafe(24)
    with tx() as db:
        data = {**fields, "before": current(db, fields["trade"])}
        db.execute(
            "INSERT INTO plans VALUES (?,?,?,'pending',NULL)",
            (key, int(time.time()), json.dumps(data)),
        )
        event(db, key, "Preview", fields["trade"])
    return dict(data, id=key)


def transition(key, action, cap=None, submitted=None):
    with tx() as db:
        row = db.execute(
            "SELECT created,payload,state,capability FROM plans WHERE id=?", (key,)
        ).fetchone()
        if not row:
            raise Conflict("Unknown preview")
        created, payload, state, secret = row
        data = json.loads(payload)
        if time.time() - created >= 300:
            raise Conflict("Preview expired. Run again.")
        trade = data["trade"]
        if action in ("Approve", "Cancel") and state == "pending":
            if action == "Approve" and current(db, trade) != data["before"]:
                raise Conflict("Dane zmienione. Uruchom nowy podgląd.")
            secret = secrets.token_urlsafe(32) if action == "Approve" else None
        elif action == "Saved" and state == "Approve" and secret and secret == cap:
            if submitted != {k: data[k] for k in ("trade", "owner", "note")}:
                raise Conflict("Fields changed")
            if current(db, trade) != data["before"]:
                raise Conflict("Stale preview")
            db.execute(
                "INSERT OR REPLACE INTO assignments VALUES(?,?,?,?)",
                (trade, data["owner"], data["note"], data["before"]["version"] + 1),
            )
            secret = None
        else:
            raise Conflict("Decision already taken or unauthorized")
        db.execute(
            "UPDATE plans SET state=?,capability=? WHERE id=?", (action, secret, key)
        )
        event(db, key, action, trade)
        return data, secret


def history():
    with tx() as db:
        return db.execute(
            "SELECT time,action,trade FROM log ORDER BY rowid DESC LIMIT 12"
        ).fetchall()
