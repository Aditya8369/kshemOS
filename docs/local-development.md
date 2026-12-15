# Local Development & Testing Guide

This guide covers setting up, running, and testing **KshemOS** locally across the frontend, backend, and browser extension.

## Prerequisites

- **Node.js** 20+ and **npm** 10+
- **Python** 3.11+

## Frontend Setup & Testing

Install workspace dependencies from the repository root:

```bash
npm --workspace=frontend ci
```

Run the frontend unit test suite (uses Node's built-in test runner):

```bash
npm test
```

Run the Vite development server, production build, or linter:

```bash
npm run dev
npm run build
npm run lint
```

### Frontend Environment Variables

- `VITE_API_URL`: Base URL for the FastAPI backend (for example, `http://localhost:8000`). All frontend stores and components derive their API base from `VITE_API_URL` rather than hardcoding `localhost`.

## Backend Setup & Testing

Create a virtual environment and install backend dependencies:

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt -r requirements-dev.txt
```

Run the backend test suite:

```bash
pytest -q
```

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --port 8000
```

## Troubleshooting

- **`ModuleNotFoundError: No module named 'email_validator'`**: Ensure `pydantic[email]` (included in `backend/requirements.txt`) is installed in your active Python virtual environment.
- **`'vite' or 'oxlint' is not recognized`**: Run `npm --workspace=frontend ci` so local devDependencies are installed in `frontend/node_modules`.
