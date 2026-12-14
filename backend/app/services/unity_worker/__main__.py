"""Run explicitly with python -m app.services.unity_worker [--once]."""

import argparse
from functools import lru_cache
from collections import defaultdict
from contextlib import contextmanager
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from uuid import UUID

from PIL import Image, ImageChops

from app.config import settings
from app.database import SessionLocal
from app.models import Asset, AssetDiscovery, Package
from app.services.logical_preview import cached, PREFIX
from app.services.sprite_preview import Unsupported
from app.services.unity_preview_queue import VERSION, claim, finish, heartbeat, revision
from app.services.unity_preview_staging import build_plan, GUID
from app.storage.factory import get_storage_provider
from app.services.unity_worker.windows_job import WindowsJob

logger = logging.getLogger(__name__)


def validated_png(path, *, allow_empty=False):
    with path.open("rb") as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("Rendered image exceeds the output budget.")
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        if image.size != (512, 512):
            raise ValueError("Unexpected render dimensions.")
        rgb = image.convert("RGB")
        diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, rgb.getpixel((0, 0))))
        if not allow_empty and foreground_mask(diff, 0).histogram()[255] < 60:
            raise ValueError("Unity produced an empty frame.")
        red, green, blue = rgb.split()
        magenta = ImageChops.multiply(
            ImageChops.multiply(red.point(lambda value: 255 if value > 170 else 0),
                                green.point(lambda value: 255 if value < 15 else 0)),
            blue.point(lambda value: 255 if value > 170 else 0),
        )
        if magenta.histogram()[255] > 500:
            raise ValueError("Unity produced an error-shader frame.")
    return data


MOTION_TIMES = (0.10, 0.22, 0.35, 0.49, 0.64, 0.81)


def foreground_mask(diff, threshold):
    red, green, blue = diff.split()
    brightest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return brightest.point(lambda value: 255 if value > threshold else 0)


def visible_pixels(data):
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        rgb = image.convert("RGB")
    corner = rgb.getpixel((0, 0))
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, corner))
    return foreground_mask(diff, 16).histogram()[255]


def chromatic_pixels(data):
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        red, green, blue = image.convert("RGB").split()
    high = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    low = ImageChops.darker(ImageChops.darker(red, green), blue)
    chroma = ImageChops.subtract(high, low).point(lambda value: 255 if value >= 30 else 0)
    bright = high.point(lambda value: 255 if value >= 88 else 0)
    return ImageChops.multiply(chroma, bright).histogram()[255]


def frame_motion(images):
    """Reframe the rendered sequence with one crop so playback does not zoom per frame."""
    renders, boxes = [], []
    for data in images:
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            rgb = image.convert("RGB")
        corner = rgb.getpixel((0, 0))
        diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, corner))
        mask = foreground_mask(diff, 16)
        if mask.getbbox():
            boxes.append(mask.getbbox())
        renders.append((rgb, corner))
    if not boxes:
        return images
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[2] for b in boxes), max(b[3] for b in boxes)
    edge = min(512, max(128, round(max(right-left, bottom-top) * 1.13)))
    if edge >= 460:
        return images
    x = min(512-edge, max(0, (left + right - edge) // 2))
    y = min(512-edge, max(0, (top + bottom - edge) // 2))
    result = []
    for rgb, _ in renders:
        output = BytesIO()
        rgb.crop((x, y, x + edge, y + edge)).resize((512, 512), Image.Resampling.LANCZOS).save(output, "PNG")
        result.append(output.getvalue())
    return result


def sparse_motion_display(images, poster_index):
    """Increase display contrast for sparse emitters and frame their still separately."""
    @lru_cache(maxsize=65536)
    def expose(pixel, background):
        delta = tuple(value - base for value, base in zip(pixel, background))
        gain = 2.1
        for base, change in zip(background, delta):
            if change > 0:
                gain = min(gain, (255 - base) / change)
            elif change < 0:
                gain = min(gain, base / -change)
        return tuple(round(base + gain * change) for base, change in zip(background, delta))

    adjusted = []
    for data in images:
        with Image.open(BytesIO(data)) as source:
            rgb = source.convert("RGB")
        background = rgb.getpixel((0, 0))
        rgb.putdata([expose(pixel, background) for pixel in rgb.get_flattened_data()])
        adjusted.append(rgb)

    poster = adjusted[poster_index]
    diff = ImageChops.difference(poster, Image.new("RGB", poster.size, poster.getpixel((0, 0))))
    box = foreground_mask(diff, 35).getbbox()
    if box:
        left, top, right, bottom = box
        edge = min(512, max(224, round(max(right-left, bottom-top) * 1.3)))
        x = min(512-edge, max(0, (left + right - edge) // 2))
        y = min(512-edge, max(0, (top + bottom - edge) // 2))
        poster = poster.crop((x, y, x + edge, y + edge)).resize((512, 512), Image.Resampling.LANCZOS)
    return adjusted, poster


def make_artifacts(scratch, index, plan):
    frames = []
    motion = scratch / f"{index}.motion"
    if motion.exists():
        count, looping, truncated = map(int, motion.read_text(encoding="utf-8").split())
        if not 2 <= count <= 96 or looping not in (0, 1) or truncated not in (0, 1):
            raise ValueError("Invalid Unity motion metadata.")
        samples = [i / 24 for i in range(count)]
    else:
        samples, looping, truncated = MOTION_TIMES, 0, 0
    for i, t in enumerate(samples):
        try:
            frames.append((t, validated_png(scratch / f"{index}-{i}.png", allow_empty=motion.exists())))
        except (ValueError, OSError):
            if motion.exists():
                raise
            continue
    details = {
        "kind": "image", "provider": "unity", "generator_version": VERSION,
        "completeness": {"model": "geometry", "material": "material", "prefab": "visual-only"}[plan.mode],
        "description": "Unity preview", "pipeline": "built-in",
    }
    if len(frames) >= (2 if motion.exists() else 3):
        first = frames[0][0]
        images = frame_motion([data for _, data in frames])
        visibility = list(map(visible_pixels, images))
        poster_index = max(
            range(len(images)), key=lambda i: visibility[i] + 3 * chromatic_pixels(images[i])
        )
        if visibility[poster_index] < 60:
            raise ValueError("Unity produced no visible particles across the capture.")
        if motion.exists():
            if max(visibility) < 700:
                motion_images, poster = sparse_motion_display(images, poster_index)
                poster_index = len(motion_images)
                motion_images.append(poster)
            else:
                motion_images = [Image.open(BytesIO(data)) for data in images]
            compressed = []
            for frame in motion_images:
                with frame:
                    output = BytesIO()
                    frame.save(output, "WEBP", quality=80, method=2)
                    compressed.append(output.getvalue())
            images = compressed
            details["artifact_format"] = "webp"
        details.update(kind="animation", poster_index=poster_index,
                       duration=round(count / 24 if motion.exists() else frames[-1][0] - first + 0.15, 3),
                       loop=False, pixelated=False,
                       completeness="partial-motion" if truncated or looping or not motion.exists() else "visual-only",
                       frames=[{"time": round(t - first, 3), "index": offset}
                               for offset, (t, _) in enumerate(frames)])
        return details, images
    return details, [validated_png(scratch / f"{index}.png")]


def run_editor(project, manifest, log, stop=None):
    exe = settings.UNITY_PREVIEW_EXECUTABLE
    cmd = [str(exe), "-batchmode", "-quit", "-force-d3d11", "-noUpm",
           "-job-worker-count", "2", "-projectPath", str(project), "-executeMethod",
           "ArcaStaticPreview.Run", "-arcaManifest", str(manifest), "-logFile", str(log)]
    # Unity needs the authorized user's profile for licensing, but not ARCA configuration.
    names = {"path", "systemroot", "windir", "temp", "tmp", "userprofile", "appdata",
             "localappdata", "programdata", "programfiles", "comspec", "username", "userdomain",
             "homedrive", "homepath", "systemdrive", "public", "programw6432"}
    env = {name: value for name, value in os.environ.items() if name.lower() in names}
    start = time.monotonic()
    proc = None
    try:
        with WindowsJob(settings.UNITY_PREVIEW_MEMORY_MIB * 1024 * 1024) as job:
            proc = subprocess.Popen(cmd, cwd=project, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            job.attach(proc.pid)
            last_heartbeat = start
            while proc.poll() is None:
                if stop is not None and stop.is_set():
                    raise InterruptedError("Unity worker is shutting down.")
                if time.monotonic() - last_heartbeat > 10:
                    heartbeat()
                    last_heartbeat = time.monotonic()
                over_log = log.exists() and log.stat().st_size > 16 * 1024 * 1024
                if time.monotonic() - start > settings.UNITY_PREVIEW_TIMEOUT_SECONDS or over_log:
                    raise TimeoutError("Unity exceeded the batch time or log budget.")
                time.sleep(0.5)
            return proc.returncode, round(time.monotonic() - start, 3)
    finally:
        if proc and proc.poll() is None:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


@contextmanager
def scratch_directory(root):
    scratch = Path(tempfile.mkdtemp(prefix="batch-", dir=root))
    try:
        yield scratch
    finally:
        if scratch.resolve().parent == root and scratch.name.startswith("batch-"):
            for attempt in range(5):
                try:
                    shutil.rmtree(scratch)
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    if attempt == 4:
                        logger.warning("Unity scratch cleanup deferred for %s.", scratch.name)
                    else:
                        time.sleep(1)


def captures(storage, owner, planned, *, benchmark_warm=False, stop=None):
    root = settings.UNITY_PREVIEW_WORKSPACE.resolve()
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    log_path = logs / (owner + ".log")
    with scratch_directory(root) as scratch:
        project = scratch / "Project"
        (project / "ProjectSettings").mkdir(parents=True)
        (project / "ProjectSettings" / "ProjectVersion.txt").write_text(
            f"m_EditorVersion: {settings.UNITY_PREVIEW_EDITOR_VERSION}\n", encoding="ascii")
        (project / "Assets" / "Editor").mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name("ArcaStaticPreview.cs"),
                        project / "Assets" / "Editor" / "ArcaStaticPreview.cs")
        tasks = []
        for i, (_, plan) in enumerate(planned):
            for path, data in plan.files.items():
                dest = project / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            tasks.append({"asset": plan.entry, "mode": plan.mode, "output": str(scratch / f"{i}.png")})
        manifest = scratch / "batch.json"
        manifest.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")
        code, elapsed = run_editor(project, manifest, log_path, stop)
        logger.info("Unity batch %s exited %s in %.3fs", owner, code, elapsed)
        log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        version_ok = f"ARCA_BATCH version={settings.UNITY_PREVIEW_EDITOR_VERSION} " in log
        for i, (key, plan) in enumerate(planned):
            try:
                if code != 0 or not version_ok or not re.search(rf"ARCA_CAPTURE index={i} elapsed_ms=\d+", log):
                    raise ValueError("Unity did not complete this capture.")
                details, images = make_artifacts(scratch, i, plan)
                result = cached(storage, plan.digest, lambda: (details, images))
            except (ValueError, OSError) as exc:
                result = {"status": "failed", "message": str(exc), "provider": "unity"}
            finish(key, owner, result)
        if benchmark_warm and code == 0 and version_ok:
            warm_log = logs / (owner + "-warm.log")
            warm_code, warm_elapsed = run_editor(project, manifest, warm_log)
            logger.info("Unity warm batch %s exited %s in %.3fs", owner, warm_code, warm_elapsed)


def work(stop=None):
    heartbeat()
    owner, jobs = claim()
    storage = get_storage_provider()
    groups = defaultdict(list)
    with SessionLocal() as db:
        for job in jobs:
            key = job["key"]
            try:
                row = db.get(AssetDiscovery, UUID(job["logical_id"]))
                if not row:
                    raise Unsupported("This logical asset is unavailable.")
                asset = db.get(Asset, row.entry_id)
                package = db.get(Package, row.package_id)
                if key != revision(db, row, asset, package):
                    raise Unsupported("The indexed asset changed. Request the current preview.")
                generator = VERSION + settings.UNITY_PREVIEW_EDITOR_VERSION
                if asset.extension.lower() == ".prefab":
                    generator += "-motion24-hdr3"
                plan = build_plan(db, storage, asset, generator)
                if storage.exists(PREFIX + plan.digest + "/manifest.json"):
                    with storage.open(PREFIX + plan.digest + "/manifest.json") as stream:
                        finish(key, owner, json.load(stream))
                else:
                    groups[asset.package_id].append((key, plan))
            except Unsupported as exc:
                finish(key, owner, {"status": "unsupported", "message": str(exc), "provider": "unity"})
            except Exception:
                logger.exception("Unity staging failed for %s", key)
                finish(key, owner, {"status": "failed", "message": "Unity staging failed.", "provider": "unity"})

    # One editor per claim. Defer other packages to avoid GUID collisions.
    for index, group in enumerate(groups.values()):
        if index:
            for key, _ in group:
                finish(key, owner, {"status": "pending"})
            continue
        paths = {}
        guid_paths = {}
        compatible = []
        for key, plan in group:
            sidecars = {GUID.search(data.decode("utf-8-sig"))[1].lower(): path
                        for path, data in plan.files.items() if path.endswith(".meta")}
            if (any(path.casefold() in paths and paths[path.casefold()] != (path, data) for path, data in plan.files.items())
                or any(guid in guid_paths and guid_paths[guid] != path for guid, path in sidecars.items())):
                finish(key, owner, {"status": "pending"})
                continue
            paths.update((path.casefold(), (path, data)) for path, data in plan.files.items())
            guid_paths.update(sidecars)
            compatible.append((key, plan))
        try:
            captures(storage, owner, compatible, stop=stop)
        except InterruptedError:
            for key, _ in compatible:
                finish(key, owner, {"status": "pending"})
        except Exception:
            logger.exception("Unity batch failed. Log ID %s", owner)
            for key, _ in compatible:
                finish(key, owner, {"status": "failed", "message": "Unity batch could not complete.",
                                    "provider": "unity"})
    return bool(jobs)


def configured():
    return bool(os.name == "nt" and settings.UNITY_PREVIEW_ENABLED
                and settings.UNITY_PREVIEW_EXECUTABLE and settings.UNITY_PREVIEW_EXECUTABLE.is_file())


def consume(stop, *, once=False):
    import msvcrt

    root = settings.UNITY_PREVIEW_WORKSPACE.resolve()
    from app.services.unity_preview_queue import connection
    with connection():
        pass
    with (root / (VERSION + ".worker.lock")).open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            logger.info("A Unity preview worker already owns this workspace.")
            return
        while not stop.is_set():
            try:
                active = work(stop)
            except Exception:
                logger.exception("Unity preview queue unavailable")
                active = False
            if once:
                return
            if not active:
                stop.wait(2)


def start_managed():
    from threading import Event, Thread

    if not settings.UNITY_PREVIEW_AUTOSTART or not configured():
        return None
    stop = Event()
    thread = Thread(target=consume, args=(stop,), name="unity-preview-worker", daemon=True)
    thread.start()
    return stop, thread


def main():
    from threading import Event

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if not configured():
        parser.error("Enable the Unity provider and configure a Windows Editor executable.")
    consume(Event(), once=args.once)


if __name__ == "__main__":
    main()
