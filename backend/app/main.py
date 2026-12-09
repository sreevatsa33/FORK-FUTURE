
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .schemas import AnalyzeRequest, ScenarioRequest, CompareRequest, MoveModuleRequest, ImportRepositoryRequest, WhatIfRequest
from .analyzer import analyze_repository
from .transformations import move_module
from .git_ops import validate_repo, create_scenario, load_scenario, list_scenarios, import_github_repository, run_git, GitOperationError
from .what_if import analyze_hypothesis

app = FastAPI(title="FORK//FUTURE API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "2.0.0"}


@app.post("/api/repositories/import")
def import_repository(request: ImportRepositoryRequest):
    try:
        return import_github_repository(request.url, request.ref)
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/scenarios")
def scenarios_list(repo_path: str | None = None):
    try:
        if repo_path:
            validate_repo(repo_path)
        return {"scenarios": list_scenarios(repo_path)}
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/analyze")
def analyze(request: AnalyzeRequest):
    try:
        root = validate_repo(request.repo_path)
        result = analyze_repository(str(root))
        result["head"] = run_git(root, "rev-parse", "HEAD")
        result["branch"] = run_git(root, "branch", "--show-current") or "detached"
        return result
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/what-if")
def what_if(request: WhatIfRequest):
    try:
        root = validate_repo(request.repo_path)
        return analyze_hypothesis(str(root), request.hypothesis)
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/scenarios")
def scenarios(request: ScenarioRequest):
    try:
        return create_scenario(
            request.repo_path,
            request.title,
            request.decision,
            request.base_ref,
        )
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/compare")
def compare(request: CompareRequest):
    try:
        root = validate_repo(request.repo_path)
        scenario = load_scenario(request.scenario_id)

        if str(root) != scenario["repository"]:
            raise GitOperationError("Scenario belongs to a different repository")

        baseline = analyze_repository(str(root))
        alternate = analyze_repository(scenario["worktree"])

        baseline_paths = {item["id"] for item in baseline["nodes"]}
        alternate_paths = {item["id"] for item in alternate["nodes"]}
        baseline_edges = {(item["source"], item["target"]) for item in baseline["edges"]}
        alternate_edges = {(item["source"], item["target"]) for item in alternate["edges"]}
        changed_paths = sorted(
            (baseline_paths | alternate_paths)
            - (baseline_paths & alternate_paths)
        )
        changed_paths.extend(
            source for source, _ in sorted(alternate_edges - baseline_edges)
        )
        changed_paths.extend(
            source for source, _ in sorted(baseline_edges - alternate_edges)
        )
        impacted = sorted(set(changed_paths))
        test_files = sorted(
            node["id"]
            for node in alternate["nodes"]
            if "test" in node["id"].lower()
            or "spec" in node["id"].lower()
        )

        return {
            "scenario": scenario,
            "baseline": baseline["metrics"],
            "alternate": alternate["metrics"],
            "baseline_graph": {
                "nodes": baseline["nodes"],
                "edges": baseline["edges"],
            },
            "alternate_graph": {
                "nodes": alternate["nodes"],
                "edges": alternate["edges"],
            },
            "files_added": sorted(alternate_paths - baseline_paths),
            "files_removed": sorted(baseline_paths - alternate_paths),
            "dependencies_added": [list(edge) for edge in sorted(alternate_edges - baseline_edges)],
            "dependencies_removed": [list(edge) for edge in sorted(baseline_edges - alternate_edges)],
            "impact": {
                "changed_files": impacted,
                "likely_affected_tests": test_files,
                "test_discovery": "Test files are identified from paths containing test or spec; test execution is not performed.",
            },
            "interpretation": "Comparison of the original repository and the current scenario worktree.",
        }
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/scenarios/{scenario_id}/transform/move/preview")
def preview_move(scenario_id: str, request: MoveModuleRequest):
    try:
        root = validate_repo(request.repo_path)
        scenario = load_scenario(scenario_id)

        if str(root) != scenario["repository"]:
            raise GitOperationError("Scenario belongs to a different repository")

        return move_module(
            scenario["worktree"],
            request.source_path,
            request.destination_path,
            dry_run=True,
        )
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/scenarios/{scenario_id}/transform/move")
def transform_move(scenario_id: str, request: MoveModuleRequest):
    try:
        root = validate_repo(request.repo_path)
        scenario = load_scenario(scenario_id)

        if str(root) != scenario["repository"]:
            raise GitOperationError("Scenario belongs to a different repository")

        result = move_module(
            scenario["worktree"],
            request.source_path,
            request.destination_path,
        )

        scenario["status"] = "transformation-applied"
        scenario["last_transformation"] = result
        scenario["note"] = (
            f"Moved {result['moved_from']} to {result['moved_to']}; "
            f"updated imports in {result['imports_updated']} file(s)."
        )
        from .config import SCENARIO_DIR
        import json

        (SCENARIO_DIR / f"{scenario_id}.json").write_text(
            json.dumps(scenario, indent=2)
        )

        return {
            "scenario": scenario,
            "result": result,
        }
    except (GitOperationError, OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


static_dir = Path(__file__).with_name("_forkfuture_static")
if (static_dir / "index.html").is_file():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
