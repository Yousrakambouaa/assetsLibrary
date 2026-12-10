"""Read Unity metadata without running Unity, resolving GUIDs or installing packages."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import BinaryIO, ContextManager

from app.services.importer.exceptions import ArchiveImportError, ImportLimitError

SOURCE_DIRECTORIES = {"Assets", "Packages", "ProjectSettings"}
METADATA_MAX_BYTES = 2 * 1024 * 1024


@dataclass
class UnityProjectInfo:
    name: str
    unity_version: str
    installed_packages: list[dict[str, str]]
    render_pipeline: str | None


def is_source_path(key: str) -> bool:
    head = key.split("/", 1)[0]
    return head in SOURCE_DIRECTORIES or key in {f"{name}.meta" for name in SOURCE_DIRECTORIES}


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _invalid_json_constant(value):
    raise ValueError("Invalid JSON constant")


def _product_name(text: str) -> str | None:
    matches = re.findall(r"(?m)^[ \t]*productName:[ \t]*([^\r\n]*)$", text)
    if len(matches) != 1:
        return None
    value = matches[0].strip()
    try:
        if value.startswith('"'):
            value = json.loads(value)
        elif value.startswith("'"):
            if not value.endswith("'"):
                return None
            value = value[1:-1].replace("''", "'")
        else:
            value = value.split(" #", 1)[0].strip()
            if value.startswith(("|", ">", "!", "&", "*", "{", "[")):
                return None
    except ValueError:
        return None
    return value if isinstance(value, str) and value.strip() else None


def _render_pipeline(graphics: str, quality: str) -> str | None:
    # Package declarations alone never establish which pipeline is active.
    defaults = re.findall(
        r"(?m)^\s*m_CustomRenderPipeline:\s*\{fileID:\s*(-?\d+)[^}\r\n]*\}\s*$", graphics
    )
    if len(defaults) != 1:
        return None
    if int(defaults[0]) != 0:
        return "scriptable"
    overrides = re.findall(
        r"(?m)^\s*customRenderPipeline:\s*\{fileID:\s*(-?\d+)[^}\r\n]*\}\s*$", quality
    )
    if len(re.findall(r"(?m)^[ \t]*customRenderPipeline:", quality)) != len(overrides):
        return None
    if any(int(value) != 0 for value in overrides):
        return None  # Different quality levels may select different pipelines.
    return "builtin"


def extract_metadata(
    files: set[str], directories: set[str],
    open_file: Callable[[str], ContextManager[BinaryIO]], fallback_name: str,
) -> UnityProjectInfo:
    if "Assets" not in directories or "ProjectSettings/ProjectVersion.txt" not in files:
        raise ArchiveImportError("A Unity source project requires Assets and ProjectSettings/ProjectVersion.txt.")

    def read_text(key: str) -> str:
        if key not in files:
            return ""
        with open_file(key) as source:
            content = source.read(METADATA_MAX_BYTES + 1)
        if len(content) > METADATA_MAX_BYTES:
            raise ImportLimitError("Unity metadata exceeds the 2 MiB per-file limit.")
        try:
            return content.decode("utf-8-sig")
        except UnicodeError:
            raise ArchiveImportError("Unity metadata must contain valid UTF-8 text.") from None

    versions = re.findall(
        r"(?m)^m_EditorVersion:\s*(\d+\.\d+\.\d+[abfp]\d+[A-Za-z0-9._-]*)\s*$",
        read_text("ProjectSettings/ProjectVersion.txt"),
    )
    if len(versions) != 1 or len(versions[0]) > 50:
        raise ArchiveImportError("ProjectVersion.txt does not declare a valid Unity editor version.")
    version = versions[0]
    manifest_key = "Packages/manifest.json"
    if (int(version.split(".", 1)[0]) >= 2018 or "Packages" in directories) and manifest_key not in files:
        raise ArchiveImportError("This Unity project requires Packages/manifest.json.")
    declarations = []
    if manifest_key in files:
        try:
            manifest = json.loads(
                read_text(manifest_key), object_pairs_hook=_json_object,
                parse_constant=_invalid_json_constant,
            )
            if not isinstance(manifest, dict):
                raise ValueError
            dependencies = manifest.get("dependencies", {})
            if not isinstance(dependencies, dict) or len(dependencies) > 10_000:
                raise ValueError
            for name, value in dependencies.items():
                if not name.strip() or not isinstance(value, str) or not value.strip():
                    raise ValueError
                declarations.append({"name": name, "version": value})
        except (ValueError, TypeError, RecursionError):
            raise ArchiveImportError("Packages/manifest.json contains invalid package declarations.") from None
    name = _product_name(read_text("ProjectSettings/ProjectSettings.asset")) or fallback_name
    if not name or len(name) > 255 or any(ord(c) < 32 for c in name):
        raise ArchiveImportError("Unity project name is empty, too long or contains control characters.")
    return UnityProjectInfo(
        name, version, declarations,
        _render_pipeline(read_text("ProjectSettings/GraphicsSettings.asset"), read_text("ProjectSettings/QualitySettings.asset")),
    )
