# Contributing to ARCA Library

Keep changes small, tested and specific to one workflow.

## Development setup

Follow [the backend instructions](backend/README.md) and [the frontend instructions](frontend/README.md).
Do not commit `.env` files, generated storage, test databases, build output or dependency directories.

## Before a pull request

Run the relevant backend suite, frontend tests, linting, type checking and production build.

```powershell
cd backend
python -W error -m unittest discover -s tests -v

cd ../frontend
npm test
npm run lint
npm run type-check
npm run build
```

Describe behavior changes, test coverage and any Unity preview or licensing limitations in the pull request.

## Security

Do not include credentials, private Unity projects, commercial asset packs or personal paths in issues or commits.
Report security concerns privately by following [SECURITY.md](SECURITY.md).
