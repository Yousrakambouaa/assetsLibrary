"""Bounded Unity sidecar extraction; no asset content or dependency processing."""

from app.services.unity_metadata.extractor import extract_metadata, merge_metadata

__all__ = ["extract_metadata", "merge_metadata"]
