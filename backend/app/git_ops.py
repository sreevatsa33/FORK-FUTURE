import json
import re
import subprocess
import uuid
from pathlib import Path
from .config import DATA_DIR, WORKTREE_DIR, SCENARIO_DIR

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
