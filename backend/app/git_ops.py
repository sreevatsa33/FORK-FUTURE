import json
import re
import subprocess
import uuid
from pathlib import Path
from .config import DATA_DIR, WORKTREE_DIR, SCENARIO_DIR, REPOSITORY_DIR

class GitOperationError(Exception):
    pass

def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        raise GitOperationError(result.stderr.strip() or "Git command failed")
    return result.stdout.strip()

def validate_repo(repo_path: str) -> Path:
    repo = Path(repo_path).expanduser().resolve()
    if not repo.exists() or not repo.is_dir():
        raise GitOperationError("Repository path does not exist or is not a directory")
    run_git(repo, "rev-parse", "--show-toplevel")
    root = Path(run_git(repo, "rev-parse", "--show-toplevel")).resolve()
    return root

def create_scenario(repo_path: str, title: str, decision: str, base_ref: str | None = None) -> dict:
    repo = validate_repo(repo_path)
    commit = run_git(repo, "rev-parse", base_ref or "HEAD")
    scenario_id = uuid.uuid4().hex[:12]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:36] or "experiment"
    worktree = WORKTREE_DIR / f"{slug}-{scenario_id}"
    WORKTREE_DIR.mkdir(parents=True, exist_ok=True)
    SCENARIO_DIR.mkdir(parents=True, exist_ok=True)
    run_git(repo, "worktree", "add", "--detach", str(worktree), commit)
    record = {
        "id": scenario_id,
        "title": title,
        "decision": decision,
        "repository": str(repo),
        "base_commit": commit,
        "worktree": str(worktree),
        "status": "isolated-worktree-created",
        "note": "No architectural transformation has been applied. This is an isolated experimental copy.",
    }
    (SCENARIO_DIR / f"{scenario_id}.json").write_text(json.dumps(record, indent=2))
    return record

def load_scenario(scenario_id: str) -> dict:
    if not re.fullmatch(r"[a-f0-9]{12}", scenario_id):
        raise GitOperationError("Invalid scenario ID")
    path = SCENARIO_DIR / f"{scenario_id}.json"
    if not path.exists():
        raise GitOperationError("Scenario not found")
    return json.loads(path.read_text())


def list_scenarios(repository: str | None = None) -> list[dict]:
    SCENARIO_DIR.mkdir(parents=True, exist_ok=True)
    records = []

    for path in sorted(SCENARIO_DIR.glob("*.json"), reverse=True):
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue

        if repository is None or record.get("repository") == str(Path(repository).resolve()):
            records.append(record)

    return records


def import_github_repository(repo_url: str, ref: str | None = None) -> dict:
    url = repo_url.strip()
    if not re.match(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?(?:/)?$", url):
        raise GitOperationError("Only public https://github.com/owner/repository URLs are supported")
    if url.endswith("/"):
        url = url[:-1]
    if not url.endswith(".git"):
        url += ".git"

    name = re.sub(r"\.git$", "", url.rsplit("/", 1)[-1])
    owner = url.rsplit("/", 2)[-2]
    REPOSITORY_DIR.mkdir(parents=True, exist_ok=True)
    target = REPOSITORY_DIR / f"{owner}-{name}"

    if target.exists():
        run_git(target, "fetch", "--prune", "origin")
        run_git(target, "checkout", "--force", ref or "origin/HEAD")
    else:
        command = ["git", "clone", "--depth", "1"]
        if ref:
            command.extend(["--branch", ref])
        command.extend([url, str(target)])
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        if result.returncode != 0:
            raise GitOperationError(result.stderr.strip() or "Repository import failed")

    root = validate_repo(str(target))
    return {
        "repository": str(root),
        "source": url,
        "name": f"{owner}/{name}",
        "branch": run_git(root, "branch", "--show-current") or "detached",
        "head": run_git(root, "rev-parse", "HEAD"),
    }
