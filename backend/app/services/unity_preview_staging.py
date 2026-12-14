"""Fail-closed selection of project data for the Built-In static renderer."""

from dataclasses import dataclass
import re
from io import BytesIO

from PIL import Image
from pathlib import PurePosixPath

from sqlalchemy import select

from app.models import Asset
from app.services.discovery.membership import assembled_files
from app.services.fbx_preview import validate_fbx
from app.services.logical_preview import read, key_for
from app.services.sprite_preview import Unsupported
from app.storage.exceptions import StorageError

GUID = re.compile(r"\bguid:\s*([0-9a-fA-F]{32})\b")
HEADER = re.compile(r"^--- !u!(\d+) &-?\d+(?: stripped)?\s*$", re.M)
META_IMPORTER = {".fbx": "ModelImporter", ".mat": "NativeFormatImporter",
                 ".prefab": "PrefabImporter", ".png": "TextureImporter",
                 ".jpg": "TextureImporter", ".jpeg": "TextureImporter"}
NATIVE_PREFAB = {1, 4, 23, 33, 137, 198, 199, 212, 1001}
BUILTIN = {"0000000000000000e000000000000000", "0000000000000000f000000000000000",
           "00000000000000000000000000000000"}
MAX_FILES = 32
MAX_BYTES = 24 * 1024 * 1024


@dataclass
class Plan:
    entry: str
    files: dict[str, bytes]
    digest: str
    mode: str


def unity_path(value):
    segments = value.split("/")
    if (not segments or any(not re.fullmatch(r"[\w .@()+-]{1,120}", part)
                            or part in {".", ".."} or part.endswith((" ", "."))
                            or part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL",
                                *("COM" + str(i) for i in range(1, 10)),
                                *("LPT" + str(i) for i in range(1, 10))}
                            for part in segments)
        or any(part.casefold() in {"editor", "plugins", "streamingassets"} for part in segments[:-1])):
        raise Unsupported("A source path is unsafe for the scratch project.")
    relative = PurePosixPath(value)
    path = str(relative) if segments[0] == "Assets" else str(PurePosixPath("Assets") / relative)
    if len(path) > 180:
        raise Unsupported("The Unity path exceeds the staging limit.")
    return path


def stage_metadata(asset, raw):
    """Normalize only the reviewed legacy prefab sidecar shape."""
    if asset.extension.lower() != ".prefab":
        return raw
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    if not re.search(r"^NativeFormatImporter[ \t]*:", text, re.M):
        return raw

    # This compatibility path accepts just the flat legacy store-export schema.
    # Do not interpret YAML tags, aliases, nested overrides or external objects.
    root, body = {}, {}
    in_importer = False
    for line in text.split("\n"):
        if not line.strip():
            continue
        field = re.fullmatch(r"([A-Za-z][A-Za-z0-9]*):[ ]*(.*)", line)
        if field and not in_importer:
            key, value = field.groups()
            if key == "NativeFormatImporter" and not value:
                in_importer = True
                continue
            if key in root:
                raise Unsupported("Duplicate field in legacy prefab metadata.")
            root[key] = value
            continue
        field = re.fullmatch(r"  ([A-Za-z][A-Za-z0-9]*):[ ]*(.*)", line)
        if not in_importer or not field or field[1] in body:
            raise Unsupported("Malformed legacy prefab importer metadata.")
        body[field[1]] = field[2]
    if (
        not in_importer
        or set(root) - {"fileFormatVersion", "guid", "timeCreated", "licenseType"}
        or root.get("fileFormatVersion") != "2"
        or not re.fullmatch(r"[a-fA-F0-9]{32}", root.get("guid", ""))
        or root["guid"].lower() != asset.unity_guid
        or ("timeCreated" in root and not re.fullmatch(r"[0-9]{1,20}", root["timeCreated"]))
        or ("licenseType" in root and root["licenseType"] not in {"Store", "Pro", "Free"})
    ):
        raise Unsupported("Legacy prefab metadata has an unsupported version, field or GUID.")
    if (
        set(body) - {"externalObjects", "mainObjectFileID", "userData", "assetBundleName", "assetBundleVariant"}
        or body.get("mainObjectFileID") != "100100000"
        or body.get("externalObjects", "{}") != "{}"
        or any(body.get(key) for key in ("userData", "assetBundleName", "assetBundleVariant"))
    ):
        raise Unsupported("Legacy prefab metadata contains unsupported importer properties.")

    lines = [f"{key}: {value}" for key, value in root.items()]
    lines += ["PrefabImporter:", "  externalObjects: {}", "  userData:",
              "  assetBundleName:", "  assetBundleVariant:"]
    return ("\n".join(lines) + "\n").encode("utf-8")


def verified_data(asset, data, meta):
    ext = asset.extension.lower()
    importer = META_IMPORTER.get(ext)
    if not importer:
        raise Unsupported("The selected references require an unsupported asset or executable component.")
    text = stage_metadata(asset, meta).decode("utf-8-sig").replace("\r\n", "\n")
    guids = re.findall(r"^guid: ([0-9a-fA-F]{32})$", text, re.M)
    fields = re.findall(r"^([A-Za-z][A-Za-z0-9]*):", text, re.M)
    if len(guids) != 1 or guids[0].lower() != asset.unity_guid or set(fields) - {
        "fileFormatVersion", "guid", "timeCreated", "licenseType", importer,
    } or fields.count(importer) != 1 or len(re.findall(r"^---", text, re.M)):
        raise Unsupported("A source sidecar has an unfamiliar importer or GUID.")
    refs = set(GUID.findall(text)) - set(guids)
    if ext == ".fbx":
        validate_fbx(data)
        if b"RelativeFilename" in data or b"Video\x00" in data:
            raise Unsupported("External or embedded FBX media requires reviewed extraction.")
    elif ext in {".prefab", ".mat"}:
        source = data.decode("utf-8-sig")
        types = {int(t) for t in HEADER.findall(source)}
        if not source.startswith("%YAML") or len(HEADER.findall(source)) != len(re.findall(r"^---", source, re.M)):
            raise Unsupported("Unrecognized Unity serialization.")
        if ext == ".prefab" and (not types or types - NATIVE_PREFAB):
            raise Unsupported("The prefab contains components outside the static allowlist.")
        if ext == ".mat" and (types != {21} or not re.search(
            r"^  m_Shader: \{fileID: 46, guid: 0000000000000000f000000000000000, type: 0\}\s*$", source, re.M
        )):
            raise Unsupported("Only verified Built-In Standard materials are supported.")
        refs.update(GUID.findall(source))
    else:
        with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as image:
            if not 0 < image.width * image.height <= 16_000_000:
                raise Unsupported("A referenced texture exceeds the decode budget.")
            image.verify()
    return {value.lower() for value in refs} - BUILTIN


def build_plan(session, storage, asset, version):
    extension = asset.extension.lower()
    if extension not in {".fbx", ".mat", ".prefab"}:
        raise Unsupported("Scene reconstruction is deferred until static compatibility is verified.")
    _, edges, coverage = assembled_files(session, asset.id)
    if coverage["truncated"]:
        raise Unsupported("Discovery could not verify the full dependency closure.")
    by_source = {}
    for edge in edges:
        by_source.setdefault((edge["source_id"], edge["guid"]), set()).add((edge["status"], edge["target_id"]))
    files = {}
    staged_paths = set()
    visited = set()
    pending = [asset]
    byte_count = 0
    while pending:
        current = pending.pop()
        if current.id in visited:
            continue
        visited.add(current.id)
        if len(visited) > MAX_FILES or current.package_id != asset.package_id:
            raise Unsupported("The project subset exceeds the staging scope.")
        path = unity_path(current.original_path)
        if path.casefold() in staged_paths or PurePosixPath(path).suffix.lower() != current.extension.lower():
            raise Unsupported("Source paths collide or disagree with indexed formats.")
        data = read(storage, current, 8 * 1024 * 1024)
        meta = read(storage, current, 512 * 1024, meta=True)
        byte_count += len(data) + len(meta)
        if byte_count > MAX_BYTES:
            raise Unsupported("The source subset exceeds the staging budget.")
        refs = verified_data(current, data, meta)
        targets = session.scalars(select(Asset).where(Asset.package_id == asset.package_id,
                                                      Asset.unity_guid.in_(refs)).limit(MAX_FILES + 1)).all()
        for guid in sorted(refs):
            matches = [target for target in targets if target.unity_guid == guid]
            if len(matches) != 1:
                raise Unsupported("A required Unity GUID is missing or ambiguous.")
            target = matches[0]
            observed = by_source.get((current.id, guid), set())
            if observed and observed != {("resolved", target.id)}:
                raise Unsupported("A required reference is outside verified discovery coverage.")
            pending.append(target)
        files[path] = data
        files[path + ".meta"] = stage_metadata(current, meta)
        staged_paths.add(path.casefold())

    inputs = [value for path, data in sorted(files.items()) for value in (path.encode(), data)]
    entry = unity_path(asset.original_path)
    mode = {".mat": "material", ".fbx": "model", ".prefab": "prefab"}[extension]
    return Plan(entry, files, key_for(b"unity-builtin", version.encode(), entry.encode(), *inputs), mode)

def root_blocker(storage, asset):
    """Reject unsupported root formats before they consume a Unity queue slot."""
    extension = asset.extension.lower()
    if extension == ".unity":
        return "Scene capture requires a verified static dependency closure."
    if extension in {".prefab", ".mat"}:
        try:
            verified_data(asset, read(storage, asset, 8 * 1024 * 1024),
                          read(storage, asset, 512 * 1024, meta=True))
        except Unsupported as exc:
            return str(exc)
        except (OSError, UnicodeError, StorageError):
            return "The original Unity entry or its sidecar could not be verified."
    return None
