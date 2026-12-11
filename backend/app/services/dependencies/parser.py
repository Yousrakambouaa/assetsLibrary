"""Inspect bounded YAML node trees; never construct Python objects or run code."""

import re
from dataclasses import dataclass, field
from collections.abc import Callable

import yaml
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

GUID = re.compile(r"[0-9a-fA-F]{32}\Z")
ZERO_GUID = "0" * 32
BUILTIN_GUIDS = frozenset({"0000000000000000e000000000000000", "0000000000000000f000000000000000"})
TEXT_EXTENSIONS = frozenset({
    ".prefab", ".unity", ".mat", ".asset", ".anim", ".controller",
    ".overridecontroller", ".playable", ".mask", ".rendertexture",
    ".cubemap", ".flare", ".physicsmaterial", ".physicsmaterial2d",
    ".physicmaterial", ".terrainlayer", ".lighting", ".guiskin",
    ".spriteatlas", ".spriteatlasv2", ".shadervariants", ".fontsettings",
})
UNITY_DOCUMENT = re.compile(r"(?m)^--- !u!(\d+) &(-?\d+)(?: stripped)?[ \t]*$")


class ParseProblem(ValueError):
    def __init__(self, status: str, reason: str):
        self.status, self.reason = status, reason


@dataclass
class ReferenceScan:
    status: str
    reason: str | None = None
    guids: set[str] = field(default_factory=set)
    invalid_references: int = 0
    local_references: int = 0

    def coverage(self) -> dict:
        return {"status": self.status, "reason": self.reason,
                "reference_count": len(self.guids), "invalid_references": self.invalid_references,
                "local_references": self.local_references}


class ReferenceLoader(yaml.SafeLoader):
    def __init__(self, text: str, check: Callable[[], None]):
        super().__init__(text)
        self.check, self.depth, self.node_count = check, 0, 0

    def compose_node(self, parent, index):
        self.check()
        event = self.peek_event()
        if isinstance(event, AliasEvent):
            raise ParseProblem("unsupported", "yaml_aliases_not_supported")
        if getattr(event, "anchor", None) is not None and parent is not None:
            raise ParseProblem("unsupported", "nested_yaml_anchors_not_supported")
        tag = getattr(event, "tag", None)
        if tag is not None and not re.fullmatch(r"tag:unity3d.com,2011:\d+", tag):
            raise ParseProblem("unsupported", "explicit_yaml_tag_not_supported")
        self.depth += 1
        self.node_count += 1
        try:
            if self.depth > 64 or self.node_count > 100_000:
                raise ParseProblem("unsupported", "yaml_complexity_limit")
            node = super().compose_node(parent, index)
            if isinstance(node, ScalarNode) and len(node.value) > 256 * 1024:
                raise ParseProblem("unsupported", "yaml_scalar_limit")
            return node
        finally:
            self.depth -= 1


def parse_references(content: bytes, *, meta: bool, check: Callable[[], None], max_references: int) -> ReferenceScan:
    result = ReferenceScan("scanned")
    loader = None
    try:
        text = content.decode("utf-8-sig")
        if "\x00" in text:
            return ReferenceScan("unsupported", "binary_content")
        # Unity declares !u! once but reuses it across YAML documents. Expand
        # only standard Unity document headers, retaining their object anchors.
        text = UNITY_DOCUMENT.sub(r"--- !<tag:unity3d.com,2011:\1> &\2", text)
        loader = ReferenceLoader(text, check)
        documents = 0
        while loader.check_node():
            check()
            documents += 1
            if documents > 10_000:
                raise ParseProblem("unsupported", "yaml_document_limit")
            root = loader.get_node()
            if not isinstance(root, MappingNode):
                raise ParseProblem("malformed", "serialized_root_must_be_mapping")
            stack = [(root, True)]
            while stack:
                check()
                node, is_root = stack.pop()
                if isinstance(node, MappingNode):
                    values = {}
                    for key, value in node.value:
                        if not isinstance(key, ScalarNode):
                            raise ParseProblem("unsupported", "complex_yaml_keys")
                        if key.value in values:
                            raise ParseProblem("malformed", "duplicate_yaml_keys")
                        values[key.value] = value
                    if "guid" in values and not (meta and is_root):
                        value = values["guid"]
                        if not isinstance(value, ScalarNode) or not GUID.fullmatch(value.value):
                            result.invalid_references += 1
                        else:
                            guid = value.value.lower()
                            if guid == ZERO_GUID:
                                result.local_references += 1
                            else:
                                result.guids.add(guid)
                                if len(result.guids) > max_references:
                                    raise ParseProblem("unsupported", "reference_count_limit")
                    elif "fileID" in values and "guid" not in values:
                        result.local_references += 1
                    stack.extend((value, False) for value in values.values())
                elif isinstance(node, SequenceNode):
                    stack.extend((value, False) for value in node.value)
        if documents == 0:
            raise ParseProblem("malformed", "empty_serialized_content")
        if result.invalid_references:
            result.status, result.reason = "malformed", "invalid_guid_reference"
        return result
    except UnicodeError:
        return ReferenceScan("unsupported", "non_utf8_or_binary")
    except ParseProblem as exc:
        return ReferenceScan(exc.status, exc.reason)
    except yaml.YAMLError:
        return ReferenceScan("malformed", "invalid_unity_yaml")
    finally:
        if loader is not None:
            loader.dispose()
