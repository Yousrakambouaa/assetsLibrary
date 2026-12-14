"""Persistent opt-in queue shared by the web API and standalone preview runner."""

import json
import sqlite3
import time
from contextlib import contextmanager
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import func, select

from app.config import settings
from app.models import Asset

VERSION = "unity-builtin-2"
METADATA_REJECTION = "A source sidecar has an unfamiliar importer or GUID."
STAGING_REVISION = 2
ELIGIBLE = {".fbx", ".mat", ".prefab", ".unity"}


@contextmanager
def connection():
    root = settings.UNITY_PREVIEW_WORKSPACE.resolve()
    original = settings.STORAGE_ROOT.resolve()
    if (any(root.is_relative_to(original / path) for path in ("packages", "archives"))
        or any((parent / "ProjectSettings").exists() for parent in (root, *root.parents))):
        raise ValueError("Unity workspace must be separate from stored sources and Unity projects.")
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "preview-queue.sqlite3", timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                key TEXT PRIMARY KEY, logical_id TEXT NOT NULL, status TEXT NOT NULL,
                result TEXT, updated REAL NOT NULL, owner TEXT, lease REAL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS unity_jobs_v2 (
                key TEXT PRIMARY KEY, logical_id TEXT NOT NULL, status TEXT NOT NULL,
                result TEXT, updated REAL NOT NULL, owner TEXT, lease REAL)""")
            db.execute("CREATE TABLE IF NOT EXISTS job_attempts (key TEXT PRIMARY KEY, attempts INTEGER NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS native_leases (
                key TEXT PRIMARY KEY, owner TEXT NOT NULL, expires REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS native_previews (
                key TEXT PRIMARY KEY, result TEXT NOT NULL, updated REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS preview_workers (
                name TEXT PRIMARY KEY, seen REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS package_previews (
                id TEXT PRIMARY KEY, phase TEXT NOT NULL, prepared INTEGER NOT NULL,
                total INTEGER NOT NULL, updated REAL NOT NULL, owner TEXT, lease REAL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS package_preview_members (
                package TEXT NOT NULL, logical_id TEXT NOT NULL, unity_key TEXT,
                PRIMARY KEY (package, logical_id))""")
            yield db
    finally:
        db.close()


def revision(session, row, asset, package, latest=None, version=VERSION):
    if latest is None:
        latest = session.scalar(select(func.max(Asset.updated_at)).where(Asset.package_id == package.id))
    data = (version, settings.UNITY_PREVIEW_EDITOR_VERSION, str(row.id), asset.sha256,
            str(asset.updated_at), str(package.updated_at), str(latest))
    return sha256(json.dumps(data).encode()).hexdigest()


def status(session, row, asset, package, *, retry=False, key=None):
    key = key or revision(session, row, asset, package)
    with connection() as db:
        now = time.time()
        db.execute("BEGIN IMMEDIATE")
        if retry:
            changed = db.execute("""UPDATE unity_jobs_v2 SET status='pending', result=NULL, updated=?
                WHERE key=? AND status='failed'""", (now, key)).rowcount
            if changed:
                db.execute("DELETE FROM job_attempts WHERE key=?", (key,))
        item = db.execute("SELECT * FROM unity_jobs_v2 WHERE key=?", (key,)).fetchone()
        if item is None:
            legacy = db.execute("SELECT result FROM jobs WHERE key=? AND status='completed'", (key,)).fetchone()
            if legacy:
                result = json.loads(legacy["result"])
                if result.get("generator_version") == VERSION:
                    db.execute("INSERT INTO unity_jobs_v2 VALUES (?, ?, 'completed', ?, ?, NULL, NULL)",
                               (key, str(row.id), legacy["result"], now))
                    return result
            if retry:
                return {"status": "unsupported", "message": "No Unity capture is available to retry."}
            queued = db.execute("SELECT count(*) FROM unity_jobs_v2 WHERE status IN ('pending','processing')").fetchone()[0]
            if queued >= 256:
                return {"status": "failed", "message": "The Unity preview queue is full."}
            db.execute("INSERT INTO unity_jobs_v2 VALUES (?, ?, 'pending', NULL, ?, NULL, NULL)",
                       (key, str(row.id), now))
            return {"status": "pending"}
        payload = json.loads(item["result"]) if item["result"] else None
        if (
            asset is not None
            and asset.extension.lower() == ".prefab"
            and item["status"] == "unsupported"
            and payload
            and payload.get("message") == METADATA_REJECTION
            and payload.get("staging_revision", 0) < STAGING_REVISION
            and db.execute("SELECT count(*) FROM unity_jobs_v2 WHERE status IN ('pending','processing')").fetchone()[0] < 256
        ):
            db.execute("UPDATE unity_jobs_v2 SET status='pending', result=NULL, updated=? WHERE key=?", (now, key))
            db.execute("DELETE FROM job_attempts WHERE key=?", (key,))
            return {"status": "pending"}
        if item["status"] == "processing" and item["lease"] < now:
            return {"status": "pending"}
        return payload or {"status": item["status"]}


def claim():
    owner = uuid4().hex
    now = time.time()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""UPDATE unity_jobs_v2 SET status='failed', result=?, owner=NULL, lease=NULL, updated=?
            WHERE status='processing' AND lease<? AND key IN
            (SELECT key FROM job_attempts WHERE attempts>=2)""",
            (json.dumps({"status": "failed", "message": "The rendering worker abandoned this preview twice."}), now, now))
        db.execute("""UPDATE unity_jobs_v2 SET status='pending', result=NULL, owner=NULL, lease=NULL
            WHERE status='processing' AND lease<?""", (now,))
        jobs = db.execute("""SELECT key, logical_id FROM unity_jobs_v2 WHERE status='pending'
            ORDER BY updated LIMIT ?""", (min(8, settings.UNITY_PREVIEW_BATCH_SIZE),)).fetchall()
        db.executemany("""UPDATE unity_jobs_v2 SET status='processing', result=NULL, owner=?, lease=? WHERE key=?""",
                       [(owner, now + settings.UNITY_PREVIEW_TIMEOUT_SECONDS + 180, j["key"]) for j in jobs])
        db.executemany("""INSERT INTO job_attempts VALUES (?, 1)
            ON CONFLICT(key) DO UPDATE SET attempts=attempts+1""", [(j["key"],) for j in jobs])
    return owner, jobs


def finish(key, owner, result):
    if result["status"] == "unsupported":
        result = {**result, "staging_revision": STAGING_REVISION}
    with connection() as db:
        changed = db.execute("""UPDATE unity_jobs_v2 SET status=?, result=?, updated=?, owner=NULL, lease=NULL
            WHERE key=? AND owner=? AND status='processing'""",
                   (result["status"], json.dumps(result), time.time(), key, owner)).rowcount
        if changed and result["status"] == "pending":
            db.execute("UPDATE job_attempts SET attempts=MAX(0,attempts-1) WHERE key=?", (key,))


def heartbeat():
    with connection() as db:
        db.execute("INSERT OR REPLACE INTO preview_workers VALUES ('unity-builtin-2', ?)", (time.time(),))


def worker_online():
    with connection() as db:
        row = db.execute("SELECT seen FROM preview_workers WHERE name='unity-builtin-2'").fetchone()
    return row is not None and time.time() - row["seen"] < 35


def previous_static(session, row, asset, package):
    key = revision(session, row, asset, package, version="unity-builtin-1")
    with connection() as db:
        entry = db.execute("SELECT result FROM jobs WHERE key=? AND status='completed'", (key,)).fetchone()
    return json.loads(entry["result"]) if entry else None


def cached_unity(session, row, asset, package):
    key = revision(session, row, asset, package)
    with connection() as db:
        entry = db.execute("SELECT result FROM unity_jobs_v2 WHERE key=? AND status='completed'", (key,)).fetchone()
        if entry is None:
            entry = db.execute("SELECT result FROM jobs WHERE key=? AND status='completed'", (key,)).fetchone()
    result = json.loads(entry["result"]) if entry else None
    return result if result and result.get("generator_version") == VERSION else None

def reject(key, logical_id, message):
    result = json.dumps({"status": "unsupported", "provider": "unity", "message": message,
                         "staging_revision": STAGING_REVISION})
    with connection() as db:
        db.execute("""INSERT INTO unity_jobs_v2 VALUES (?, ?, 'unsupported', ?, ?, NULL, NULL)
            ON CONFLICT(key) DO UPDATE SET status='unsupported', result=excluded.result,
                updated=excluded.updated WHERE unity_jobs_v2.status='pending'""",
            (key, str(logical_id), result, time.time()))
