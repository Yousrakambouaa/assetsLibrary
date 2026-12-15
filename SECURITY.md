# Security Policy

Report suspected vulnerabilities privately to the repository maintainers.
Include a minimal reproduction, affected component and impact. Do not publish credentials or exploit details before a fix is available.

## Sensitive data

ARCA is designed for local and studio-controlled environments. It does not include public multi-user authentication or tenant isolation.
Do not expose PostgreSQL, local import roots, preview workers or managed storage to untrusted networks without adding authentication, authorization and deployment controls.

Do not commit `.env` files or private credentials. Use the provided `.env.example` files as configuration templates.
