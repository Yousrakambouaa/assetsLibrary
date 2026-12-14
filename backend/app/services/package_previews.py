"""Background discovery and preview preparation for indexed packages."""

import json
import logging
import time
from threading import Event, Thread
from uuid import UUID, uuid4

from sqlalchemy import case, func, select

from app.config import settings
from app.database import SessionLocal
from app.models import Asset, AssetDiscovery, Package
from app.services.discovery.service import PRESENTED, discover, present
from app.services.logical_preview import VERSION, provide
from app.services.native_preview_cache import native_key, read_native, reserve_native, save_native
from app.services.sprite_preview import Unsupported
from app.services.unity_preview_queue import ELIGIBLE, connection, reject, revision, status, worker_online
from app.storage.factory import get_storage_provider
from app.services.unity_preview_staging import root_blocker

logger = logging.getLogger(__name__)
CHUNK = 16
ACTIVE = ("discover", "prepare", "enqueue")


def schedule(package_id, *, refresh_discovery=False):
    package = str(package_id)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute("SELECT phase FROM package_previews WHERE id=?", (package,)).fetchone()
        if refresh_discovery or not current or current["phase"] not in ACTIVE:
            db.execute("DELETE FROM package_preview_members WHERE package=?", (package,))
            db.execute("INSERT OR REPLACE INTO package_previews VALUES (?, ?, 0, 0, ?, NULL, NULL)",
                       (package, "discover" if refresh_discovery else "prepare", time.time()))
    return progress(package_id)


def schedule_after_index(package_id):
    # Preview failures must never roll back or delete a successful import.
    try:
        schedule(package_id, refresh_discovery=True)
    except Exception:
        logger.exception("Could not schedule preview preparation for %s", package_id)


def progress(package_id):
    with connection() as db:
        package = db.execute("SELECT * FROM package_previews WHERE id=?", (str(package_id),)).fetchone()
        if not package:
            return {"status": "idle", "prepared": 0, "total": 0, "unity": {}}
        counts = db.execute("""SELECT COALESCE(j.status, 'waiting'), COUNT(*) FROM package_preview_members m
            LEFT JOIN unity_jobs_v2 j ON j.key=m.unity_key WHERE m.package=? AND m.unity_key IS NOT NULL
            GROUP BY COALESCE(j.status, 'waiting')""", (str(package_id),)).fetchall()
    statuses = dict(counts)
    active = any(statuses.get(state, 0) for state in ("pending", "processing", "waiting"))
    phase = package["phase"]
    public_state = "processing" if phase in ACTIVE or (phase == "completed" and active) else phase
    if phase in {"enqueue", "completed"} and active and not worker_online():
        public_state = "paused"
    return {"status": public_state,
            "phase": phase, "prepared": package["prepared"], "total": package["total"], "unity": statuses}


def claim_package():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = db.execute("""SELECT * FROM package_previews WHERE phase IN ('discover','prepare','enqueue')
            AND (lease IS NULL OR lease<?) ORDER BY updated LIMIT 1""", (now,)).fetchone()
        if row:
            token = uuid4().hex
            db.execute("UPDATE package_previews SET owner=?, lease=? WHERE id=?", (token, now + (900 if row["phase"] == "discover" else 75), row["id"]))
            return row, token
    return None


def tick():
    claim = claim_package()
    if not claim:
        return False
    job, token = claim
    phase, prepared, total = job["phase"], job["prepared"], job["total"]
    members = []
    waiting = False
    try:
        with SessionLocal() as db:
            package_id = UUID(job["id"])
            package = db.get(Package, package_id)
            if not package or package.import_status != "completed":
                raise Unsupported("The indexed package is unavailable.")
            storage = get_storage_provider()
            role = func.coalesce(AssetDiscovery.manual_override["role"].as_string(), AssetDiscovery.role)
            available = select(AssetDiscovery.id).where(AssetDiscovery.package_id == package_id, role.in_(PRESENTED))
            if phase == "discover" or (phase == "prepare" and not db.scalar(available.limit(1))):
                discover(db, package_id, storage)
                db.commit()
                phase = "prepare"
            if phase == "prepare":
                total = db.scalar(select(func.count()).select_from(available.subquery()))
                latest = db.scalar(select(func.max(Asset.updated_at)).where(Asset.package_id == package_id))
                rows = db.execute(select(AssetDiscovery, Asset).join(Asset, Asset.id == AssetDiscovery.entry_id)
                                  .where(AssetDiscovery.id.in_(available))
                                  .order_by(case((role == "primary", 0), else_=1), AssetDiscovery.id)
                                  .offset(prepared).limit(CHUNK)).all()
                completed = 0
                for row, asset in rows:
                    kind = present(row)["kind"]
                    key = native_key(VERSION, row.id, (asset.updated_at, asset.sha256, package.updated_at, kind))
                    result = read_native(key)
                    if result is None:
                        owner = reserve_native(key)
                        if owner is None:
                            waiting = True
                            break
                        try:
                            result = provide(db, storage, asset, kind)
                        except Unsupported as exc:
                            result = {"status": "unsupported", "message": str(exc)}
                        except Exception:
                            logger.exception("Native preparation failed for %s", row.id)
                            result = {"status": "failed", "message": "Native preview preparation failed."}
                        save_native(key, result, owner)
                    completed += 1
                    if settings.UNITY_PREVIEW_ENABLED and asset.extension.lower() in ELIGIBLE and (
                        result["status"] in {"unsupported", "failed"} or result.get("kind") == "geometry"
                    ):
                        unity_key = revision(db, row, asset, package, latest)
                        blocker = root_blocker(storage, asset)
                        if blocker:
                            reject(unity_key, row.id, blocker)
                        members.append((job["id"], str(row.id), unity_key))
                prepared += completed
                phase = "enqueue" if prepared >= total else "prepare"
            elif phase == "enqueue":
                with connection() as queue:
                    selected = queue.execute("""SELECT m.logical_id, m.unity_key FROM package_preview_members m
                        LEFT JOIN unity_jobs_v2 j ON j.key=m.unity_key WHERE m.package=? AND j.key IS NULL
                        ORDER BY m.rowid LIMIT ?""", (job["id"], CHUNK)).fetchall()
                for item in selected:
                    row = db.get(AssetDiscovery, UUID(item["logical_id"]))
                    if not row:
                        raise Unsupported("Discovery changed during preparation. Prepare the package again.")
                    asset = db.get(Asset, row.entry_id)
                    result = status(db, row, asset, package, key=item["unity_key"])
                    if result["status"] == "failed" and result.get("message") == "The Unity preview queue is full.":
                        waiting = True
                        break
                if not selected:
                    phase = "completed"
    except Exception:
        logger.exception("Package preview preparation failed for %s", job["id"])
        phase = "failed"
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        changed = db.execute("""UPDATE package_previews SET phase=?, prepared=?, total=?, updated=?,
            owner=NULL, lease=NULL WHERE id=? AND owner=?""",
            (phase, prepared, total, time.time(), job["id"], token)).rowcount
        if changed:
            db.executemany("INSERT OR REPLACE INTO package_preview_members VALUES (?, ?, ?)", members)
    return not waiting


def start_preparation():
    stop = Event()

    def loop():
        while not stop.is_set():
            try:
                active = tick()
            except Exception:
                logger.exception("Preview preparation queue unavailable")
                active = False
            stop.wait(0.1 if active else 2)

    thread = Thread(target=loop, name="package-preview-preparer", daemon=True)
    thread.start()
    return stop, thread
