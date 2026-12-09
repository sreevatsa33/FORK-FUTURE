from pathlib import Path
import os

DATA_DIR = Path(os.getenv("FORK_FUTURE_HOME", Path.home() / ".forkfuture")).expanduser()
WORKTREE_DIR = DATA_DIR / "worktrees"
SCENARIO_DIR = DATA_DIR / "scenarios"
REPOSITORY_DIR = DATA_DIR / "repositories"
MAX_FILES = int(os.getenv("FORK_FUTURE_MAX_FILES", "12000"))
MAX_FILE_BYTES = int(os.getenv("FORK_FUTURE_MAX_FILE_BYTES", "1000000"))
IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build",
    ".next", ".nuxt", ".venv", "venv", "__pycache__", ".mypy_cache",
    ".pytest_cache", "coverage", "target", "Pods", ".idea", ".vscode",
    "_forkfuture_static",
}
