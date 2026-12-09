# Contributing to FORK//FUTURE

Thanks for helping improve FORK//FUTURE. Bug reports, documentation fixes, usability feedback, and focused code changes are welcome.

## Before you start

- Use the issue forms for bugs and feature ideas. For larger changes, open an issue first so the scope can be discussed.
- Keep pull requests focused and explain the problem and the behavior you changed.
- Never include private repository source, credentials, tokens, or personal data in issues, logs, screenshots, or commits.

## Development setup

Requirements: Python 3.11+, Git, and Node.js 20+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m pip install build
```

In one terminal, start the API:

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

In another terminal, start the frontend:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and analyze a local Git repository.

## Project principles

- Keep repository analysis local. Do not add source uploads, telemetry, or external analysis services without an explicit project decision.
- Describe what-if results as evidence and measured changes, not predictions of runtime behavior.
- Keep transformations isolated, reviewable, and previewable before application.
- When frontend source changes, run `npm run build` in `frontend`. The generated package UI in `backend/app/_forkfuture_static/` is part of the installable distribution and should be included when it changes.

## Checks before a pull request

Run the relevant checks for your change:

```bash
cd frontend
npm ci
npm run build
cd ..
python -m build --sdist --wheel
git diff --check
```

For package smoke checks, install the built wheel in a clean virtual environment and run:

```bash
fork-future --version
fork-future analyze --repo .
fork-future what-if "Move backend/app/analyzer.py to backend/app/services/analyzer.py" --repo .
```

The GitHub Actions workflow builds the frontend and package, then exercises the CLI on Python 3.11, 3.12, and 3.13. If a check cannot run in your environment, say so in the pull request rather than marking it as passed.

## Pull requests

Include a short summary, the reason for the change, and the checks you ran. Update documentation when behavior or setup changes. Keep generated frontend assets in sync with frontend source, and do not commit local build directories, virtual environments, secrets, or repository fixtures.

Contributions are distributed under the project license in [LICENSE](./LICENSE).
