"""Extensible, deterministic extension rules; no content or GUID inspection."""

from dataclasses import dataclass
from pathlib import PurePosixPath
import re


@dataclass(frozen=True)
class CategoryDefinition:
    slug: str
    name: str
    extensions: tuple[str, ...]


DEFAULT_CATEGORIES = (
    CategoryDefinition("scripts", "Scripts", (".cs", ".js", ".boo", ".py", ".lua", ".ts", ".cpp", ".c", ".h", ".hpp")),
    CategoryDefinition("3d-models", "3D Models", (".fbx", ".obj", ".blend", ".dae", ".3ds", ".max", ".ma", ".mb", ".gltf", ".glb", ".stl", ".ply")),
    CategoryDefinition("textures-images", "Textures and Images", (".png", ".jpg", ".jpeg", ".tga", ".psd", ".psb", ".bmp", ".gif", ".tif", ".tiff", ".exr", ".hdr", ".dds", ".webp", ".svg", ".ico")),
    CategoryDefinition("audio", "Audio", (".wav", ".mp3", ".ogg", ".aif", ".aiff", ".flac", ".xm", ".mod", ".it", ".s3m")),
    CategoryDefinition("animations", "Animations", (".anim", ".controller", ".overridecontroller", ".mask", ".vmd", ".bvh")),
    CategoryDefinition("materials", "Materials", (".mat", ".physicmaterial", ".physicsmaterial2d")),
    CategoryDefinition("prefabs", "Prefabs", (".prefab",)),
    CategoryDefinition("scenes", "Scenes", (".unity",)),
    CategoryDefinition("shaders", "Shaders", (".shader", ".shadergraph", ".shadersubgraph", ".compute", ".cginc", ".hlsl", ".glsl")),
    CategoryDefinition("fonts", "Fonts", (".ttf", ".otf", ".woff", ".woff2", ".fnt")),
    CategoryDefinition("unity-data", "Unity Data", (".asset", ".unity3d", ".bundle", ".playable", ".rendertexture", ".cubemap", ".lighting", ".terrainlayer", ".spriteatlas", ".spriteatlasv2", ".guiskin", ".flare", ".preset")),
    CategoryDefinition("ui", "UI", (".uxml", ".uss", ".uiml")),
    CategoryDefinition("documentation", "Documentation", (".txt", ".md", ".markdown", ".rst", ".pdf", ".html", ".htm", ".rtf", ".doc", ".docx")),
    CategoryDefinition("configuration", "Configuration", (".json", ".yaml", ".yml", ".xml", ".ini", ".cfg", ".conf", ".toml", ".asmdef", ".asmref", ".rsp", ".editorconfig")),
    CategoryDefinition("other", "Other", ()),
)


class ClassificationRegistry:
    def __init__(self, definitions=DEFAULT_CATEGORIES):
        self.categories: dict[str, CategoryDefinition] = {}
        self.extensions: dict[str, str] = {}
        for definition in definitions:
            self.register(definition)
        if "other" not in self.categories:
            raise ValueError("The registry requires an 'other' fallback category.")

    def register(self, definition: CategoryDefinition) -> None:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", definition.slug) or len(definition.slug) > 255:
            raise ValueError("Category slugs must use stable lowercase words separated by hyphens.")
        if not definition.name.strip() or len(definition.name) > 255:
            raise ValueError("Category names must contain between 1 and 255 characters.")
        if definition.slug in self.categories:
            raise ValueError("Category slugs must be unique.")
        extensions = tuple(extension.lower() for extension in definition.extensions)
        if any(not extension.startswith(".") or extension == ".meta" for extension in extensions):
            raise ValueError("Extensions must start with a dot; .meta is reserved for sidecars.")
        if len(set(extensions)) != len(extensions) or any(extension in self.extensions for extension in extensions):
            raise ValueError("Extension classification rules cannot overlap.")
        self.categories[definition.slug] = definition
        self.extensions.update({extension: definition.slug for extension in extensions})

    def classify(self, filename: str) -> tuple[str, str]:
        name = PurePosixPath(filename).name
        extension = PurePosixPath(name).suffix.lower()
        if not extension and name.startswith("."):
            extension = name.lower() if name.lower() in self.extensions else ""
        return self.extensions.get(extension, "other"), extension


registry = ClassificationRegistry()
