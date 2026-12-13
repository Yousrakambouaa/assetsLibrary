"""Small, bounded recognizer for Unity serialized records, never a Unity runtime."""

import re
from collections import Counter
from dataclasses import dataclass, field

from app.services.dependencies.parser import ZERO_GUID

SCAN_BYTES = 2 * 1024 * 1024
STRUCTURED = {".prefab", ".unity", ".asset", ".mat", ".anim", ".controller",
              ".overridecontroller", ".physicsmaterial2d", ".physicmaterial", ".physicsmaterial"}
COMPONENTS = {
    "GameObject", "Transform", "RectTransform", "MeshRenderer", "MeshFilter",
    "SkinnedMeshRenderer", "SpriteRenderer", "Animator", "Animation", "ParticleSystem",
    "ParticleSystemRenderer", "TrailRenderer", "VisualEffect", "MonoBehaviour", "PrefabInstance",
    "Rigidbody", "Rigidbody2D", "CharacterController", "BoxCollider", "BoxCollider2D",
    "CapsuleCollider", "SphereCollider", "MeshCollider", "PolygonCollider2D",
    "CircleCollider2D", "Canvas", "CanvasRenderer", "Tilemap", "TilemapRenderer", "Terrain",
    "Material", "PhysicsMaterial2D", "PhysicMaterial", "PhysicsMaterial", "AnimationClip",
    "AnimatorController", "AnimatorOverrideController", "RenderSettings", "LightmapSettings",
}
# Match the document type label plus its header. Unity object aliases and explicit
# tag payloads outside this shape are ignored, not loaded or constructed.
DOCUMENT = re.compile(
    r"(?m)^--- !u!(\d+) &(-?\d+)(?: stripped)?[ \t]*\r?\n([A-Za-z][A-Za-z0-9]*):[ \t]*\r?$"
)
FIELD = re.compile(r"(?m)^  (m_Name|m_GameObject|m_Father|m_Script|m_SourcePrefab|m_EditorClassIdentifier|m_TagString):[ \t]*(.*)$")
GUID = re.compile(r"\bguid:[ \t]*([a-fA-F0-9]{32})\b")
FILE_ID = re.compile(r"\bfileID:[ \t]*(-?\d+)")


@dataclass
class Structure:
    status: str = "not_applicable"
    components: Counter = field(default_factory=Counter)
    owned_components: Counter = field(default_factory=Counter)
    root_components: Counter = field(default_factory=Counter)
    root_names: list[str] = field(default_factory=list)
    script_guids: set[str] = field(default_factory=set)
    prefab_guids: set[str] = field(default_factory=set)
    reference_guids: set[str] = field(default_factory=set)
    references_bounded: bool = False
    data_definitions: int = 0
    component_scripts: set[str] = field(default_factory=set)
    data_scripts: set[str] = field(default_factory=set)
    definition_name: str = ""


def inspect_serialized(data: bytes, *, prefix: bool = False) -> Structure:
    try:
        value = data.decode("utf-8-sig", errors="ignore" if prefix else "strict")
    except UnicodeError:
        return Structure("unsupported")
    if "\x00" in value:
        return Structure("unsupported")
    if not value.startswith(("%YAML", "--- !u!")):
        return Structure("malformed")
    matches = list(DOCUMENT.finditer(value))
    if not matches:
        return Structure("bounded" if prefix else "malformed")
    result = Structure("bounded" if prefix or len(matches) > 8000 else "recognized")
    flow = re.compile(r"\{[ \t]*fileID:[ \t]*-?\d+,[ \t\r\n]+guid:[ \t]*([a-fA-F0-9]{32})\b")
    for match in flow.finditer(value):
        guid = match[1].lower()
        if guid == ZERO_GUID or guid in result.reference_guids:
            continue
        if len(result.reference_guids) == 1500:
            result.references_bounded = True
            break
        result.reference_guids.add(guid)
    names, roots, ownership = {}, set(), []
    for index, match in enumerate(matches[:8000]):
        # Omit a final document only if a byte cap interrupted it.
        if prefix and index == len(matches) - 1:
            break
        stop = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        body = value[match.end():stop]
        label = match[3]
        if label not in COMPONENTS:
            continue
        result.components[label] += 1
        fields = dict(FIELD.findall(body))
        name = fields.get("m_Name", "").strip().strip("\"'")[:255]
        if label == "GameObject":
            names[match[2]] = name
            continue
        owner = FILE_ID.search(fields.get("m_GameObject", ""))
        owner_id = owner[1] if owner else None
        if owner_id and owner_id != "0":
            ownership.append((label, owner_id))
        if label in {"Transform", "RectTransform"} and owner_id:
            parent = FILE_ID.search(fields.get("m_Father", ""))
            if parent and parent[1] == "0":
                roots.add(owner_id)
        if label == "MonoBehaviour":
            guid = GUID.search(fields.get("m_Script", ""))
            if guid and owner_id:
                result.script_guids.add(guid[1].lower())
                if owner_id == "0":
                    result.data_definitions += 1
                    result.data_scripts.add(guid[1].lower())
                else:
                    result.component_scripts.add(guid[1].lower())
        if label == "PrefabInstance":
            guid = GUID.search(fields.get("m_SourcePrefab", ""))
            if guid:
                result.prefab_guids.add(guid[1].lower())
        if name and label in {"MonoBehaviour", "Material", "PhysicsMaterial2D", "PhysicMaterial", "PhysicsMaterial", "AnimationClip", "AnimatorController"}:
            if not result.definition_name:
                result.definition_name = name

    result.owned_components.update(label for label, owner in ownership if owner in names)
    result.root_components.update(label for label, owner in ownership if owner in roots and owner in names)
    result.root_names = sorted({names[id] for id in roots if names.get(id)})[:12]
    return result
