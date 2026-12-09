# FORK//FUTURE

Explore alternate histories of a codebase.

FORK//FUTURE 2.0 reconstructs a repository's source-file dependency graph, imports public GitHub repositories locally, creates isolated Git worktrees, previews controlled transformations, and compares alternate snapshots.

## What 2.0 does

- Analyzes local Git repositories.
- Discovers Python, JavaScript, TypeScript, Go, Rust, Java, Kotlin, C/C++, Ruby, PHP, C#, Swift, Scala and Bash source files.
- Uses Tree-sitter grammars for syntax parsing and language-aware import patterns for dependency extraction.
- Builds a directed internal dependency graph.
- Reports source counts, lines, dependency density, connected components and fan-in/fan-out.
- Creates a detached Git worktree for an alternate scenario.
- Compares baseline and alternate snapshots and exports JSON.
- Imports public GitHub repositories over HTTPS.
- Maps what-if hypotheses to local file/import evidence and reverse dependency impact.
- Previews and applies module moves with import rewrites.
- Lists scenario timelines and reports likely impacted test files.
- Provides a responsive workspace with architecture search, language filters, file-level dependency inspection and fullscreen graph comparisons.
- Installs as a local-first Python CLI with a browser dashboard and machine-readable analysis commands.

The scenario worktree is initially an unchanged copy. Local what-if analysis reports matching paths/imports and likely dependent files; it does not predict behavior or invent code changes. A move can be proposed when the hypothesis names an exact source and destination path. Transformations are limited to controlled module moves. Dependency resolution is best-effort and language-specific; unresolved imports remain external/unresolved rather than being guessed at internal edges.

## Run from a package

The package requires Python 3.11+ and Git. It does not require Node.js on the user's machine.

Install [pipx](https://pipx.pypa.io/stable/installation/) using your OS package manager. On macOS, for example:

```bash
brew install pipx
pipx ensurepath
```

Then install FORK//FUTURE from GitHub:

```bash
pipx install "git+https://github.com/sreevatsa33/FORK-FUTURE.git"
cd /path/to/your/git-repository
fork-future
```

The dashboard opens on `127.0.0.1:8000` and starts with the current repository selected. Stop it with `Ctrl+C`. To choose another repository or port:

```bash
fork-future serve --repo /path/to/repository --port 8010
```

For terminal and automation workflows, `analyze` and `what-if` emit JSON to stdout or a file:

```bash
fork-future analyze --repo . --output architecture.json
fork-future what-if "Move src/auth.py to src/services/auth.py" --repo . --output impact.json
```

The Python package is prepared for installation from GitHub; it has not been published to PyPI yet. Node.js 20+ is only needed to develop or rebuild the frontend.

## Local development

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

In another terminal, from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### 3. Analyze a repository

Enter an absolute local Git repository path in the application, for example `/Users/you/projects/my-app`.

The backend needs filesystem access to that path. The frontend does not upload repository contents to a server.

## Docker development

The Docker backend sees the repository mounted at `/workspace`. Set `HOST_REPO_PATH` to the absolute path on your host, then enter `/workspace` in the app. The mount is writable because Git worktree metadata is stored in the original repository.

```bash
HOST_REPO_PATH=/absolute/path/to/repo docker compose up --build
```

The Docker setup is for local development, not a public multi-tenant deployment. Do not expose this API to the internet: it accepts local filesystem paths and invokes Git. A hosted deployment needs authenticated repository ingestion, isolated workers, strict path controls, resource limits and a separate execution sandbox.

## API

- `GET /api/health`
- `POST /api/analyze` with `{ "repo_path": "/absolute/path/to/repo" }`
- `POST /api/what-if` with `{ "repo_path": "...", "hypothesis": "What if we moved src/auth.py to src/services/auth.py?" }`
- `POST /api/repositories/import` with `{ "url": "https://github.com/owner/repository", "ref": null }`
- `GET /api/scenarios?repo_path=...`
- `POST /api/scenarios` with `{ "repo_path": "...", "title": "...", "decision": "..." }`
- `POST /api/compare` with `{ "repo_path": "...", "scenario_id": "..." }`
- `POST /api/scenarios/{scenario_id}/transform/move/preview`
- `POST /api/scenarios/{scenario_id}/transform/move`

Interactive API docs: http://localhost:8000/docs

## Data locations

Scenario metadata and worktrees are stored under `~/.forkfuture/` by default. Override with `FORK_FUTURE_HOME`.

To remove a scenario worktree, use Git from the original repository:

```bash
git -C /path/to/repository worktree remove /path/to/worktree
```

Then remove its scenario JSON record from `~/.forkfuture/scenarios/`.

## Security notes

- Only analyze repositories you trust.
- The current analyzer reads source files but does not execute repository code.
- Creating a scenario uses `git worktree add --detach` and does not change the original working tree.
- The Docker Compose example mounts the selected host repository into the local development container. Treat the container as trusted because the Git worktree operation needs repository metadata write access.
- Do not expose the development API publicly. Hosted mode requires a hardened worker architecture before launch.
- See [SECURITY.md](./SECURITY.md) for private vulnerability reporting.

## 2.0 scope

- Local-only repository ingestion and scenario storage.
- Controlled move-module transformations with explicit patch previews.
- Scenario history and counterfactual comparison.
- Local evidence-based hypothesis mapping and test/dependency impact discovery. Test suites are not executed automatically.
- No runtime behavior prediction or automatic architecture rewrite.

## Community

New contributors can start with [CONTRIBUTING.md](./CONTRIBUTING.md). Please follow the [Code of Conduct](./CODE_OF_CONDUCT.md) in project spaces.

## License

MIT. See [LICENSE](./LICENSE).
