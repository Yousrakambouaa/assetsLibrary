# Architecture

```mermaid
flowchart LR
    Browser[React frontend] --> API[FastAPI backend]
    API --> DB[(PostgreSQL)]
    API --> Storage[(Managed local storage)]
    API --> Imports[Import and indexing services]
    API --> Search[Search and duplicate services]
    API --> Dependencies[GUID dependency services]
    API --> Previews[Preview services]
    API --> Exports[Export planning and writers]
    Previews --> Unity[Optional Unity Editor worker]
```

The frontend uses React, TypeScript and Vite. The backend uses FastAPI, SQLAlchemy and Alembic.
Import workers publish package and project records, fingerprint physical files and extract Unity metadata and GUID references.
The database stores logical assets, provenance, categories and relationship records.
Managed storage contains archives, package files, thumbnails, exports and temporary Unity preview workspaces.
