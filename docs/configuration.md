# Configuration

## Backend

Copy `backend/.env.example` to `backend/.env` and replace placeholder database credentials.
Never commit `.env`.

Required database settings:

- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`

Important optional settings:

- `CORS_ORIGINS`
- `STORAGE_PROVIDER`
- `STORAGE_ROOT`
- `IMPORT_MAX_UPLOAD_BYTES`
- `IMPORT_MAX_EXTRACTED_BYTES`
- `IMPORT_MAX_FILES`
- `IMPORT_TIMEOUT_SECONDS`
- `IMPORT_EXTRACTION_TIMEOUT_SECONDS`
- `UNITY_IMPORT_ALLOWED_ROOTS`
- `SEVEN_ZIP_PATH`
- `UNITY_PREVIEW_ENABLED`
- `UNITY_PREVIEW_EXECUTABLE`
- `UNITY_PREVIEW_WORKSPACE`
- `UNITY_PREVIEW_EDITOR_VERSION`
- `UNITY_PREVIEW_BATCH_SIZE`
- `UNITY_PREVIEW_TIMEOUT_SECONDS`

## Frontend

Copy `frontend/.env.example` to `frontend/.env.local`.
`VITE_API_BASE_URL` is the only public frontend setting and must point to the versioned backend API.
