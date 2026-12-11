"""Compose bounded YAML nodes without invoking YAML object constructors."""

import math
import re
from collections.abc import Callable

import yaml
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

MAX_META_BYTES = 2 * 1024 * 1024
MAX_DEPTH = 32
MAX_NODES = 20_000
MAX_SCALAR_CHARS = 128 * 1024
YAML_PREFIX = "tag:yaml.org,2002:"


class MalformedMetadata(ValueError):
    def __init__(self, reason: str):
        self.reason = reason


class UnsupportedMetadata(ValueError):
    def __init__(self, reason: str):
        self.reason = reason


class BoundedLoader(yaml.SafeLoader):
    def __init__(self, text: str, check_deadline: Callable[[], None]):
        super().__init__(text)
        self.depth = 0
        self.nodes_seen = 0
        self.check_deadline = check_deadline

    def compose_node(self, parent, index):
        self.check_deadline()
        event = self.peek_event()
        if isinstance(event, AliasEvent) or getattr(event, "anchor", None) is not None:
            raise UnsupportedMetadata("yaml_references_not_supported")
        if getattr(event, "tag", None) is not None:
            raise UnsupportedMetadata("explicit_yaml_tags_not_supported")
        self.nodes_seen += 1
        self.depth += 1
        try:
            if self.depth > MAX_DEPTH or self.nodes_seen > MAX_NODES:
                raise UnsupportedMetadata("yaml_complexity_limit")
            node = super().compose_node(parent, index)
            if isinstance(node, ScalarNode) and len(node.value) > MAX_SCALAR_CHARS:
                raise UnsupportedMetadata("yaml_scalar_limit")
            if isinstance(node, ScalarNode) and any(
                char == "\x00" or 0xD800 <= ord(char) <= 0xDFFF for char in node.value
            ):
                raise MalformedMetadata("invalid_unicode_scalar")
            return node
        finally:
            self.depth -= 1


def _scalar(node: ScalarNode):
    value = node.value
    kind = node.tag.removeprefix(YAML_PREFIX)
    if kind == "str" or kind == "timestamp":
        return value  # Dates remain JSON strings; never construct Python dates.
    if kind == "null":
        return None
    if kind == "bool":
        return value.lower() in ("true", "yes", "on")
    if kind == "int":
        # Plain decimal only: avoid YAML 1.1 octal/base-60 surprises and huge ints.
        compact = value.replace("_", "")
        if len(compact) <= 19 and re.fullmatch(r"[-+]?\d+", compact):
            number = int(compact, 10)
            if -(2**63) <= number < 2**63:
                return number
        return value
    if kind == "float":
        if len(value) > 100:
            raise UnsupportedMetadata("yaml_numeric_limit")
        try:
            number = float(value.replace("_", ""))
        except ValueError:
            raise UnsupportedMetadata("yaml_numeric_format_not_supported") from None
        if not math.isfinite(number):
            raise UnsupportedMetadata("nonfinite_numbers_not_supported")
        return number
    raise UnsupportedMetadata("yaml_value_type_not_supported")


def _mapping(node: MappingNode) -> dict[str, object]:
    result = {}
    for key, value in node.value:
        if not isinstance(key, ScalarNode):
            raise UnsupportedMetadata("complex_yaml_keys_not_supported")
        if key.tag == YAML_PREFIX + "merge":
            raise UnsupportedMetadata("yaml_merges_not_supported")
        name = key.value
        if name in result:
            raise MalformedMetadata("duplicate_yaml_keys")
        result[name] = _value(value)
    return result


def _value(node):
    if isinstance(node, ScalarNode):
        return _scalar(node)
    if isinstance(node, MappingNode):
        return _mapping(node)
    if isinstance(node, SequenceNode):
        return [_value(child) for child in node.value]
    raise UnsupportedMetadata("yaml_node_type_not_supported")


def parse_metadata(content: bytes, check_deadline: Callable[[], None]) -> dict[str, object]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeError:
        raise MalformedMetadata("invalid_utf8") from None
    if "\x00" in text:
        raise MalformedMetadata("nul_in_metadata")
    loader = None
    try:
        loader = BoundedLoader(text, check_deadline)
        root = loader.get_single_node()
        if not isinstance(root, MappingNode):
            raise MalformedMetadata("metadata_root_must_be_mapping")
        # Identity fields are read from raw scalar nodes. A 32-digit numeric GUID
        # must never be converted to an integer and lose its leading zeroes.
        result = {}
        for key, value in root.value:
            if not isinstance(key, ScalarNode):
                raise UnsupportedMetadata("complex_yaml_keys_not_supported")
            if key.tag == YAML_PREFIX + "merge":
                raise UnsupportedMetadata("yaml_merges_not_supported")
            name = key.value
            if name in result:
                raise MalformedMetadata("duplicate_yaml_keys")
            if name in ("guid", "fileFormatVersion"):
                if not isinstance(value, ScalarNode):
                    raise MalformedMetadata("identity_fields_must_be_scalars")
                result[name] = value.value
            else:
                result[name] = _value(value)
        check_deadline()
        return result
    except yaml.YAMLError:
        raise MalformedMetadata("invalid_yaml") from None
    finally:
        if loader is not None:
            loader.dispose()
