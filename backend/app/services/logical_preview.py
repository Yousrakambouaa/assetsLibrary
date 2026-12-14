"""Engine-independent providers and bounded logical preview jobs."""

import hashlib
import json
import logging
import re
import wave
from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Lock
from time import monotonic

from sqlalchemy import select

from app.api.v1.endpoints.previews import inspect
from app.database import SessionLocal
from app.models import Asset, AssetDiscovery
from app.services.asset_preview import format_for
from app.services.geometry_thumbnail import geometry_thumbnail
from app.services.sprite_preview import REFERENCE, Unsupported, sprite_images, sprite_sequence
from app.storage.exceptions import StorageError, StorageFileExistsError
from app.services.native_preview_cache import native_key, read_native, reserve_native, save_native

VERSION = "independent-2"
PREFIX = "derived/logical-previews/"
logger = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="logical-preview")
jobs = OrderedDict()
lock = Lock()


def read(storage, asset, limit, *, meta=False):
    key = asset.meta_storage_key if meta else asset.storage_key
    if not key or not key.startswith(f"packages/{asset.package_id}/") or key.endswith(".meta") != meta:
        raise Unsupported("Original source or sidecar is unavailable.")
    with storage.open(key) as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise Unsupported("The source exceeds preview limits.")
    return data


def key_for(*inputs):
    hash_ = hashlib.sha256()
    for data in (VERSION.encode(), *inputs):
        hash_.update(len(data).to_bytes(8, "big"))
        hash_.update(data)
    return hash_.hexdigest()


def persist(storage, key, data):
    try:
        storage.save(key, BytesIO(data))
    except StorageFileExistsError:
        pass


def cached(storage, key, generate):
    root = PREFIX + key + "/"
    if storage.exists(root + "manifest.json"):
        with storage.open(root + "manifest.json") as stream:
            return json.load(stream)
    manifest, images = generate()
    if sum(map(len, images)) > 4 * 1024 * 1024:
        raise Unsupported("The generated frames exceed the artifact budget.")
    paths = []
    extension = "webp" if manifest.pop("artifact_format", None) == "webp" else "png"
    for position, data in enumerate(images):
        filename = f"{position}.{extension}"
        persist(storage, root + filename, data)
        paths.append(f"/logical-preview-artifacts/{key}/{filename}")
    if paths:
        manifest["image"] = paths[manifest.pop("poster_index", 0)]
    if manifest.get("frames"):
        for frame in manifest["frames"]:
            frame["image"] = paths[frame.pop("index")]
    result = {"status": "completed", **manifest}
    persist(storage, root + "manifest.json", json.dumps(result).encode())
    return result


def find_refs(session, asset, guids):
    resolved = {}
    rows = session.scalars(select(Asset).where(
        Asset.package_id == asset.package_id, Asset.unity_guid.in_(guids)
    ).limit(100)).all()
    for row in rows:
        if row.unity_guid in resolved:
            raise Unsupported("An asset reference has multiple matches.")
        resolved[row.unity_guid] = row
    return resolved


def sprite_provider(session, storage, asset):
    source = read(storage, asset, 1024 * 1024)
    text = unity_text(source)
    frames, duration, loop = sprite_sequence(text, asset.extension.lower() == ".anim")
    sheets = defaultdict(set)
    for _, fid, guid in frames:
        sheets[guid].add(fid)
    if len(sheets) > 4 or sum(map(len, sheets.values())) > 32:
        raise Unsupported("The sprite animation exceeds the preview frame budget.")
    targets = find_refs(session, asset, list(sheets))
    dependencies = {}
    for guid in sorted(sheets):
        if guid not in targets:
            raise Unsupported("A referenced sprite sheet is unavailable.")
        target = targets[guid]
        dependencies[guid] = (
            read(storage, target, 8 * 1024 * 1024),
            read(storage, target, 512 * 1024, meta=True),
        )

    def generate():
        indexes = {}
        images = []
        for guid, (data, meta) in dependencies.items():
            decoded = sprite_images(data, meta.decode("utf-8-sig").replace("\r\n", "\n"), sorted(sheets[guid]))
            for fid, image in decoded.items():
                indexes[(fid, guid)] = len(images)
                images.append(image)
        poster = indexes[(frames[0][1], frames[0][2])]
        if not duration:
            return {"kind": "sprite", "pixelated": True}, [images[poster]]
        # The first rendered frame is always the poster regardless of ID sort order.
        order = [poster, *(i for i in range(len(images)) if i != poster)]
        new_index = {old: new for new, old in enumerate(order)}
        return {
            "kind": "animation", "pixelated": True, "duration": duration, "loop": loop,
            "frames": [{"time": t, "index": new_index[indexes[(fid, guid)]]} for t, fid, guid in frames],
        }, [images[i] for i in order]

    fingerprint = [data for guid, pair in dependencies.items() for data in (guid.encode(), *pair)]
    return cached(storage, key_for(b"sprite", source, *fingerprint), generate)


def unity_text(source):
    text = source.decode("utf-8-sig").replace("\r\n", "\n")
    if not text.startswith("%YAML"):
        raise Unsupported("Recognized Unity text serialization is required.")
    return text


def scalar(text, field):
    match = re.search(r"^  " + field + r":[ \t]*([^\r\n]{1,140})$", text, re.M)
    return match[1].strip() if match else ""


def summary_provider(session, storage, asset, kind):
    source = read(storage, asset, 512 * 1024)
    text = unity_text(source)
    properties = {}
    linked = []
    if kind == "physics_material":
        for label, fields in {
            "Friction": ("friction",), "Static friction": ("staticFriction",),
            "Dynamic friction": ("dynamicFriction",), "Bounciness": ("bounciness",),
        }.items():
            for field in fields:
                value = scalar(text, field)
                if re.fullmatch(r"\d+(?:\.\d+)?", value):
                    properties[label] = value
        description = "Controls sliding resistance and rebound on colliders."
    else:
        if scalar(text, "ItemName"):
            properties["Item"] = scalar(text, "ItemName")
            for label, field in (("Usable", "Usable"), ("Equippable", "Equippable"), ("Quantity", "Quantity")):
                value = scalar(text, field)
                if value in {"0", "1"} and label != "Quantity":
                    properties[label] = "Yes" if value == "1" else "No"
                elif label == "Quantity" and value.isdecimal():
                    properties[label] = value
        titles = re.findall(r"^    Title: ([^\r\n]{1,100})$", text, re.M)
        if titles:
            properties["Achievements"] = str(len(titles))
            properties["Examples"] = ", ".join(titles[:2])
        link = re.search(r"^  (?:Prefab|ItemPrefab): " + REFERENCE + r"\s*$", text, re.M)
        if link:
            guid = link[2].lower()
            target = find_refs(session, asset, [guid]).get(guid)
            if target and target.extension.lower() == ".prefab":
                linked.append({"id": str(target.id), "name": target.name.removesuffix(target.extension)})
        description = "Gameplay settings from the imported asset."
    if not properties:
        raise Unsupported("No recognized preview properties were verified.")
    return {
        "kind": "summary", "status": "completed", "properties": properties,
        "description": description, "links": linked,
    }


def provide(session, storage, asset, kind):
    extension = asset.extension.lower()
    if extension in {".prefab", ".anim"}:
        return sprite_provider(session, storage, asset)
    if kind in {"physics_material", "gameplay_data"}:
        return summary_provider(session, storage, asset, kind)
    if extension in {".fbx", ".obj"}:
        source = read(storage, asset, 4 * 1024 * 1024)
        return cached(storage, key_for(b"geometry", extension.encode(), source), lambda: (
            {"kind": "geometry", "description": "Geometry only"}, [geometry_thumbnail(source, extension)],
        ))
    fmt = format_for(extension)
    if not fmt or fmt.kind not in {"image", "font", "audio"}:
        raise Unsupported("No visual preview is available for this asset type.")
    result = inspect(asset, storage)
    if result["status"] not in {"available", "limited"}:
        return {"status": "failed", "message": result["message"]}
    manifest = {"status": "completed", "kind": fmt.kind, "asset_id": str(asset.id)}
    if extension == ".wav":
        try:
            with storage.open(asset.storage_key) as stream, wave.open(stream, "rb") as audio:
                manifest["duration"] = round(audio.getnframes() / audio.getframerate(), 3)
        except (wave.Error, EOFError, ZeroDivisionError):
            pass
    return manifest


def run(key, storage, logical_id, kind, fingerprint):
    try:
        owner = reserve_native(fingerprint)
    except Exception:
        logger.exception("Native preview reservation failed for %s", logical_id)
        with lock:
            jobs[key] = (monotonic(), {"status": "failed", "message": "Native preview queue unavailable."})
        return
    if not owner:
        with lock:
            jobs.pop(key, None)
        return
    with lock:
        jobs[key] = (monotonic(), {"status": "processing"})
    asset = None
    try:
        with SessionLocal() as session:
            entry = session.get(AssetDiscovery, logical_id)
            asset = session.get(Asset, entry.entry_id) if entry else None
            if asset is None:
                raise Unsupported("The indexed asset is unavailable.")
            result = provide(session, storage, asset, kind)
    except Unsupported as exc:
        result = {"status": "unsupported", "message": str(exc)}
    except Exception:
        logger.exception("Logical preview failed for %s", logical_id)
        result = {"status": "failed", "message": "The preview source could not be decoded."}
    if result["status"] == "unsupported" and asset is not None:
        try:
            from app.services.unity_preview_staging import root_blocker
            blocker = root_blocker(storage, asset)
            if blocker:
                result["unity_blocker"] = blocker
        except (ValueError, StorageError):
            pass
    try:
        save_native(fingerprint, result, owner)
    except Exception:
        logger.exception("Unable to persist native preview %s", logical_id)
    with lock:
        jobs[key] = (monotonic(), result)


def request_preview(storage, logical_id, revision, kind):
    fingerprint = native_key(VERSION, logical_id, (*revision, kind))
    try:
        prepared = read_native(fingerprint)
        if prepared is not None:
            return prepared
    except Exception:
        logger.exception("Unable to read native preview cache")
    key = (storage, logical_id, revision, kind)
    with lock:
        now = monotonic()
        existing = jobs.get(key)
        if existing:
            if existing[1]["status"] in {"pending", "processing"} and now - existing[0] >= 18:
                return {"status": "failed", "message": "Native preview preparation exceeded its response budget."}
            return existing[1]
        active = sum(result["status"] in {"pending", "processing"} for _, result in jobs.values())
        if active >= 32:
            return {"status": "failed", "message": "Native previews are temporarily busy."}
        for old, (created, result) in list(jobs.items()):
            if now - created >= 30 and result["status"] not in {"pending", "processing"}:
                jobs.pop(old)
        if len(jobs) >= 512:
            oldest = next((old for old, (_, result) in jobs.items()
                           if result["status"] not in {"pending", "processing"}), None)
            if oldest is not None:
                jobs.pop(oldest)
        result = {"status": "pending"}
        jobs[key] = (now, result)
        executor.submit(run, key, storage, logical_id, kind, fingerprint)
        return result
