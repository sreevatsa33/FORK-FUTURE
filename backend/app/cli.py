import argparse
import json
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlencode

import uvicorn

from .analyzer import analyze_repository
from .git_ops import GitOperationError, run_git, validate_repo
from .main import app
from .what_if import analyze_hypothesis


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be a number") from error
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def _write_json(data: dict, output: Path | None) -> None:
    serialized = json.dumps(data, indent=2) + "\n"
    if output is None:
        sys.stdout.write(serialized)
        return
    output.expanduser().write_text(serialized, encoding="utf-8")
    print(f"JSON report written to {output.expanduser()}", file=sys.stderr)


def _analyze(repo: Path) -> dict:
    report = analyze_repository(str(repo))
    report["head"] = run_git(repo, "rev-parse", "HEAD")
    report["branch"] = run_git(repo, "branch", "--show-current") or "detached"
    return report


def _serve(repo: Path, port: int, open_browser: bool) -> int:
    static_index = Path(__file__).with_name("_forkfuture_static") / "index.html"
    if not static_index.is_file():
        print(
            "The bundled web UI is missing. Build the frontend with "
            "`cd frontend && npm run build`, then reinstall the package.",
            file=sys.stderr,
        )
        return 1

    url = f"http://127.0.0.1:{port}/?{urlencode({'repo_path': str(repo)})}"
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info")
    )
    thread = threading.Thread(target=server.run, name="fork-future-server", daemon=True)
    thread.start()

    try:
        deadline = time.monotonic() + 15
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.05)

        if not server.started:
            server.should_exit = True
            thread.join(timeout=2)
            print(
                f"FORK//FUTURE failed to start on 127.0.0.1:{port}. "
                "Check whether the port is already in use.",
                file=sys.stderr,
            )
            return 1

        print(f"FORK//FUTURE is ready for {repo} at {url}")
        if open_browser and not webbrowser.open_new_tab(url):
            print("Open the URL above in your browser.", file=sys.stderr)
        thread.join()
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="fork-future",
        description="Explore local codebase architecture and alternate timelines.",
        epilog=(
            "Examples:\n"
            "  fork-future\n"
            "  fork-future serve --repo ~/code/my-project --port 8010\n"
            "  fork-future analyze --repo . --output architecture.json\n"
            "  fork-future what-if 'Move src/auth.py to src/services/auth.py' --repo ."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=("serve", "analyze", "what-if"),
        default="serve",
        help="launch the dashboard (default), analyze a repository, or map a hypothesis",
    )
    parser.add_argument(
        "hypothesis",
        nargs="?",
        help="what-if question (required for the what-if command)",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="local Git repository path (default: current directory)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write JSON output to this path instead of stdout",
    )
    parser.add_argument(
        "--port",
        type=_port,
        default=8000,
        help="localhost dashboard port (default: 8000)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="do not open a browser when launching the dashboard",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="FORK//FUTURE 2.0.0",
    )
    args = parser.parse_args()

    if args.command == "serve" and (args.hypothesis or args.output):
        parser.error("serve does not accept a hypothesis or JSON output path")
    if args.command == "analyze" and args.hypothesis:
        parser.error("analyze does not accept a hypothesis")
    if args.command == "what-if" and not args.hypothesis:
        parser.error("what-if requires a hypothesis in quotes")

    try:
        repo = validate_repo(str(args.repo))
        if args.command == "serve":
            return _serve(repo, args.port, not args.no_browser)
        if args.command == "analyze":
            _write_json(_analyze(repo), args.output)
        else:
            _write_json(analyze_hypothesis(str(repo), args.hypothesis), args.output)
    except (GitOperationError, OSError, ValueError) as error:
        parser.exit(2, f"{parser.prog}: error: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
