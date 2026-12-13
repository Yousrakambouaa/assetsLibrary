"""Import this package to register all ARCA Library tables with Base.metadata."""

from app.models.asset import Asset
from app.models.category import Category
from app.models.collection import Collection, CollectionAsset
from app.models.dependency import Dependency
from app.models.discovery import AssetDiscovery
from app.models.integration import IntegrationItem, IntegrationJob
from app.models.package import Package
from app.models.project import Project
from app.models.tag import AssetTag, Tag
from app.models.validation import Validation

__all__ = [
    "Asset",
    "AssetTag",
    "AssetDiscovery",
    "Category",
    "Collection",
    "CollectionAsset",
    "Dependency",
    "IntegrationItem",
    "IntegrationJob",
    "Package",
    "Project",
    "Tag",
    "Validation",
]
