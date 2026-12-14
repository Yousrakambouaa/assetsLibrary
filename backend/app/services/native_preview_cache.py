"""Persistent native preview outcomes. Content artifacts remain in managed storage."""

import hashlib
import json
import time
from uuid import uuid4

from app.services.unity_preview_queue import connection


def native_key(version, logical_id, revision):
    return hashlib.sha256(repr((version, str(logical_id), revision)).encode()).hexdigest()


def read_native(key):
    with connection() as db:
        item = db.execute("SELECT result FROM native_previews WHERE key=?", (key,)).fetchone()
    return json.loads(item["result"]) if item else None


def reserve_native(key):
    owner = uuid4().hex
    now = time.time()
    with connection() as db:
        selected = db.execute("""INSERT INTO native_leases VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET owner=excluded.owner, expires=excluded.expires
            WHERE native_leases.expires<?""", (key, owner, now + 90, now)).rowcount
    return owner if selected else None


def save_native(key, result, owner):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("DELETE FROM native_leases WHERE key=? AND owner=?", (key, owner)).rowcount
        if not changed:
            return
        db.execute("INSERT OR REPLACE INTO native_previews VALUES (?, ?, ?)",
                   (key, json.dumps(result), time.time()))
