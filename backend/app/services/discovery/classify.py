"""Classify on format, serialized structure and indexed relationships."""

import re
from pathlib import PurePosixPath

from app.services.asset_preview import AUDIO, FONTS, IMAGES, matches_signature
from app.services.discovery.structure import Structure

PRIMARY = "primary"
INDEPENDENT = "independent"
SUPPORTING = "supporting"
INTERNAL = "internal"
DOCUMENTATION = "documentation"
UNCERTAIN = "uncertain"

RENDERERS = {"MeshRenderer", "SkinnedMeshRenderer", "SpriteRenderer", "TilemapRenderer"}
PHYSICS = {"Rigidbody", "Rigidbody2D", "CharacterController", "BoxCollider", "BoxCollider2D",
           "CapsuleCollider", "MeshCollider", "PolygonCollider2D", "CircleCollider2D", "SphereCollider"}
CONFIG = {".asmdef", ".asmref", ".inputactions", ".overridecontroller", ".lighting", ".rendertexture"}
DOCS = re.compile(r"^(readme|license|licence|copying|notice|changelog)(?:[._ -]|$)", re.I)
TEXTURE_INPUT = re.compile(r"normal|mask|occlusion|roughness|metallic|height|emissive|lightmap", re.I)


def readable_name(name, extension):
    stem = name[:-len(extension)] if extension and name.lower().endswith(extension.lower()) else name
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", stem)
    return re.sub(r"[_\-\s]+", " ", words).strip()[:255] or name


def inspectable_signature(extension, prefix):
    return extension in IMAGES or extension in AUDIO or extension in FONTS or extension in {".fbx", ".obj"}


def classify(asset, structure: Structure, prefix: bytes, incoming: int, target_names: list[str], inherited=None):
    ext = asset.extension.lower()
    path = PurePosixPath(asset.original_path.lower())
    context = set(path.parts[:-1])
    metadata = asset.asset_metadata.get("unity_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    importer = metadata.get("importer_type")
    properties = metadata.get("importer_properties")
    properties = properties if isinstance(properties, dict) else {}
    components = set(structure.components)
    owned = set(structure.owned_components)
    effective = owned or components if structure.components["GameObject"] else set()
    signature = inspectable_signature(ext, prefix) and matches_signature(ext, prefix)
    name = readable_name(asset.name, ext)
    doc = bool(DOCS.search(asset.name) or context & {"documentation", "docs", "licenses"})
    roles = (UNCERTAIN, "unclassified", "low", "Insufficient evidence for an independent entry")

    if doc and ext in {".md", ".txt", ".pdf", ".html", ""} and prefix:
        roles = (DOCUMENTATION, "license" if re.match(r"^(licen[cs]e|copying|notice)", asset.name, re.I) else "documentation",
                 "medium", "Identifiable documentation or legal filename with a stored document")
    elif ext in CONFIG:
        roles = (INTERNAL, "configuration", "medium" if prefix else "low", "Unity configuration or auxiliary serialized format")
    elif ext in {".prefab", ".unity"} and structure.status in {"recognized", "bounded"}:
        roles = (SUPPORTING if incoming else UNCERTAIN, "prefab_fragment" if ext == ".prefab" else "scene_fragment",
                 "low", "Serialized objects found without sufficient standalone entry evidence")
        if ext == ".unity" and components & {"RenderSettings", "LightmapSettings"} and (
            structure.components["GameObject"] >= 5 or structure.components["PrefabInstance"] >= 3
        ):
            roles = (PRIMARY, "environment", "high", "Scene settings with multiple scene objects or prefab instances")
        elif ext == ".prefab":
            rooted = bool(structure.root_names)
            root_components = set(structure.root_components)
            rendered = bool(owned & RENDERERS)
            character_context = context & {"playablecharacters", "characters", "enemies", "npcs"}
            equipment_context = context & {"weapons", "equipment", "armors"}
            vfx_context = context & {"vfx", "particles", "effects"}
            nested = bool(structure.prefab_guids)
            effects = {"ParticleSystem", "VisualEffect", "TrailRenderer"}
            if rooted and character_context and (rendered or (nested and "CharacterController" in root_components)) and (
                effective & {"Animator", "SkinnedMeshRenderer", "CharacterController"} or structure.component_scripts
            ):
                roles = (PRIMARY, "character", "medium", "Rooted rendered prefab with character context and animation, rig or component evidence")
            elif rooted and equipment_context and structure.component_scripts and (
                rendered or owned & PHYSICS or structure.components["PrefabInstance"] or owned & {"ParticleSystem"}
            ):
                roles = (PRIMARY, "equipment", "medium", "Rooted equipment prefab with behaviour and rendered, nested or physical components")
            elif rooted and owned & effects and not (rendered and root_components & PHYSICS) and (
                root_components & effects or ((vfx_context or not rendered) and not nested and not owned & PHYSICS
                                             and not owned & {"Canvas", "CanvasRenderer"})
            ):
                roles = (PRIMARY, "vfx", "high", "Owned particle, trail or visual-effect component in an effect assembly")
            elif inherited and inherited[0] in {PRIMARY, INDEPENDENT}:
                roles = (PRIMARY, inherited[1], "medium", "Prefab instance links to a structurally classified source prefab")
            elif rooted and ("Canvas" in root_components or (
                "RectTransform" in root_components and "CanvasRenderer" in owned
                and structure.owned_components["MonoBehaviour"] >= 2
                and (context & {"ui", "hud", "menus", "interface"} or structure.components["GameObject"] >= 4)
            )):
                roles = (PRIMARY, "ui", "medium", "Rooted canvas or interactive UI hierarchy with owned renderers")
            elif rooted and (rendered or (nested and root_components & PHYSICS)) and (
                owned & PHYSICS or structure.component_scripts or context & {"props", "environment", "level", "items", "interactables"}
            ):
                roles = (PRIMARY, "prop", "medium", "Rooted rendered prefab with physics, behaviour or prop context")
    elif components & {"Material", "PhysicsMaterial2D", "PhysicMaterial", "PhysicsMaterial"}:
        physics = bool(components & {"PhysicsMaterial2D", "PhysicMaterial", "PhysicsMaterial"})
        roles = (INDEPENDENT, "physics_material" if physics else "material", "high", "Recognized Unity material object record")
    elif "AnimationClip" in components:
        roles = (INDEPENDENT, "animation", "high", "Serialized AnimationClip record")
    elif components & {"AnimatorController", "AnimatorOverrideController"}:
        roles = (SUPPORTING if incoming else UNCERTAIN, "animation_controller", "medium", "Serialized animator controller")
    elif ext == ".asset" and structure.data_definitions and target_names:
        roles = (PRIMARY, "gameplay_data", "medium", "Unattached serialized MonoBehaviour data with a linked MonoScript definition")
    elif signature and ext in AUDIO and importer == "AudioImporter":
        roles = (INDEPENDENT, "audio", "high", "Audio container signature and Unity AudioImporter metadata")
    elif signature and ext in FONTS:
        roles = (INDEPENDENT, "font", "medium", "Font container signature")
    elif signature and ext in IMAGES and (
        importer == "TextureImporter" or metadata.get("status") == "missing"
    ):
        sprite = str(properties.get("spriteMode", "")) in {"1", "2", "3"} or str(properties.get("textureType", "")) == "8"
        technical = bool(TEXTURE_INPUT.search(path.stem))
        standalone = not technical and (sprite or not incoming or bool(context & {"tiles", "tilemaps"}))
        roles = (INDEPENDENT if standalone else SUPPORTING, "sprite" if sprite else "texture", "medium",
                 ("Raster signature with TextureImporter metadata; " if importer == "TextureImporter"
                  else "Valid raster signature without a Unity sidecar; ")
                 + ("sprite/standalone use evidence" if standalone else "referenced or technical texture input"))
    elif signature and ext in {".fbx", ".obj"} and importer == "ModelImporter":
        roles = (INDEPENDENT, "model", "medium", "Model container/geometry signature and Unity ModelImporter metadata")
    elif incoming:
        roles = (SUPPORTING, "script" if ext == ".cs" else "resource", "medium",
                 "Referenced by an indexed asset without independent use evidence")
    elif ext == ".cs" and importer == "MonoImporter":
        roles = (UNCERTAIN, "script", "low", "Imported MonoScript without independently reusable entry evidence")

    role, kind, confidence, reason = roles
    if structure.definition_name and kind in {"material", "physics_material", "animation", "gameplay_data"}:
        name = readable_name(structure.definition_name, "")
    return role, kind, confidence, reason, name
