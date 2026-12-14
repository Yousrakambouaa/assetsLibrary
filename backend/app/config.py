
from pathlib import Path
from typing import Literal

from pydantic import PositiveInt, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

from app.core.paths import REPOSITORY_ROOT, repository_path


class Settings(BaseSettings):
    APP_NAME: str = "ARCA Library"
    APP_ENV: str = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]
    STORAGE_PROVIDER: str = "local"
    STORAGE_ROOT: Path = REPOSITORY_ROOT / "storage"
    SEVEN_ZIP_PATH: Path | None = None
    IMPORT_MAX_UPLOAD_BYTES: PositiveInt = 512 * 1024 * 1024
    IMPORT_MAX_EXTRACTED_BYTES: PositiveInt = 2 * 1024 * 1024 * 1024
    IMPORT_MAX_FILES: PositiveInt = 10_000
    IMPORT_TIMEOUT_SECONDS: PositiveInt = 900
    IMPORT_EXTRACTION_TIMEOUT_SECONDS: PositiveInt = 900
    UNITY_IMPORT_ALLOWED_ROOTS: list[Path] = []
    UNITY_PREVIEW_ENABLED: bool = False
    UNITY_PREVIEW_AUTOSTART: bool = True
    UNITY_PREVIEW_EXECUTABLE: Path | None = None
    UNITY_PREVIEW_WORKSPACE: Path = REPOSITORY_ROOT / "storage" / "unity-preview-worker"
    UNITY_PREVIEW_EDITOR_VERSION: str = "6000.3.24f1"
    UNITY_PREVIEW_BATCH_SIZE: PositiveInt = 4
    UNITY_PREVIEW_TIMEOUT_SECONDS: PositiveInt = 360
    UNITY_PREVIEW_MEMORY_MIB: PositiveInt = 4096
    PREVIEW_MAX_FILE_BYTES: PositiveInt = 32 * 1024 * 1024
    PREVIEW_MAX_MODEL_BYTES: PositiveInt = 8 * 1024 * 1024
    PREVIEW_MAX_TEXT_BYTES: PositiveInt = 256 * 1024
    PREVIEW_MAX_IMAGE_PIXELS: PositiveInt = 16_000_000
    PREVIEW_MAX_IMAGE_BYTES: PositiveInt = 12 * 1024 * 1024
    DEPENDENCY_MAX_ASSET_BYTES: PositiveInt = 16 * 1024 * 1024
    DEPENDENCY_MAX_REFERENCES_PER_ASSET: PositiveInt = 10_000
    DEPENDENCY_MAX_DEPTH: PositiveInt = 32
    DEPENDENCY_MAX_NODES: PositiveInt = 1000
    DEPENDENCY_MAX_EDGES: PositiveInt = 10_000

    @field_validator("UNITY_IMPORT_ALLOWED_ROOTS")
    @classmethod
    def resolve_unity_import_roots(cls, values: list[Path]) -> list[Path]:
        return [repository_path(value) for value in values]

    @field_validator("SEVEN_ZIP_PATH")
    @classmethod
    def resolve_seven_zip_path(cls, value: Path | None) -> Path | None:
        return repository_path(value) if value is not None else None

    @field_validator("STORAGE_ROOT", "UNITY_PREVIEW_WORKSPACE")
    @classmethod
    def resolve_storage_root(cls, value: Path) -> Path:
        return repository_path(value)

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8"
    )

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME
        )


settings = Settings()
