import re
from pathlib import Path

from .analyzer import analyze_repository

STOP_WORDS = {
    "what", "if", "we", "i", "you", "could", "would", "should", "might",
    "happen", "impact", "affect", "affected", "codebase", "code", "architecture",
    "move", "moved", "module", "into", "dedicated", "replace",
    "replacing", "with", "split", "create", "new", "separate", "this", "current",
    "from", "to", "all", "which", "files", "likely", "changes", "explore",
    "identify", "and", "on", "for", "the", "be", "are", "can", "it", "their",
    "our", "an", "a", "of", "in", "your", "system", "application",
}
GENERIC_PATH_TOKENS = {
    "src", "app", "apps", "backend", "frontend", "lib", "libs",
    "package", "packages", "test", "tests",
}

ALIASES = {
    "auth": {"auth", "authentication", "authorization"},
    "authentication": {"auth", "authentication", "authorization"},
    "authorization": {"auth", "authentication", "authorization"},
    "database": {"database", "databases", "db", "datastore", "persistence"},
    "postgres": {"postgres", "postgresql", "psycopg", "psycopg2"},
    "postgresql": {"postgres", "postgresql", "psycopg", "psycopg2"},
    "mongodb": {"mongodb", "mongo", "pymongo", "mongoose"},
    "mongo": {"mongodb", "mongo", "pymongo", "mongoose"},
    "payment": {"payment", "payments", "billing", "invoice"},
    "payments": {"payment", "payments", "billing", "invoice"},
}

SUPPORTED_EXTENSIONS = {"py", "js", "jsx", "mjs", "cjs", "ts", "tsx"}
MOVE_PATTERN = re.compile(
    r"""\bmov(?:e|ed|ing)\s+(?P<source_quote>["'`]?)(?P<source>(?:[\w.-]+/)*[\w.-]+\.(?:py|js|jsx|mjs|cjs|ts|tsx))(?P=source_quote)"""
    r"""\s+to\s+(?P<destination_quote>["'`]?)(?P<destination>(?:[\w.-]+/)*[\w.-]+\.(?:py|js|jsx|mjs|cjs|ts|tsx))(?P=destination_quote)""",
    re.IGNORECASE,
)


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def _search_terms(hypothesis: str) -> set[str]:
    return {
        token for token in _tokens(hypothesis)
        if len(token) > 2
        and token not in STOP_WORDS
        and token not in GENERIC_PATH_TOKENS
    }


def _expanded_terms(terms: set[str]) -> set[str]:
    expanded = set(terms)
    for term in terms:
        expanded.update(ALIASES.get(term, set()))
    return expanded


def analyze_hypothesis(repo_path: str, hypothesis: str) -> dict:
    root = Path(repo_path).expanduser().resolve()
    analysis = analyze_repository(str(root))
    move = MOVE_PATTERN.search(hypothesis)
    search_text = move.group("source") if move else hypothesis
    terms = _search_terms(search_text)
    expanded_terms = _expanded_terms(terms)
    matches = []

    for node in analysis["nodes"]:
        evidence = _tokens(node["id"])
        evidence.update(_tokens(node["label"]))
        for import_name in node["imports"]:
            evidence.update(_tokens(import_name))
        matched = sorted(evidence & expanded_terms)
        if matched:
            matches.append({
                "path": node["id"],
                "matched_terms": matched,
                "fan_in": node["fan_in"],
                "fan_out": node["fan_out"],
            })

    matches.sort(key=lambda item: (-len(item["matched_terms"]), item["path"]))
    matched_paths = {item["path"] for item in matches}
    reverse_dependencies: dict[str, set[str]] = {}
    for edge in analysis["edges"]:
        reverse_dependencies.setdefault(edge["target"], set()).add(edge["source"])

    affected_paths = set(matched_paths)
    queue = list(matched_paths)
    while queue:
        current = queue.pop()
        for dependent in reverse_dependencies.get(current, set()):
            if dependent not in affected_paths:
                affected_paths.add(dependent)
                queue.append(dependent)

    tests = sorted(
        path for path in affected_paths
        if "test" in path.lower() or "spec" in path.lower()
    )
    proposed_transformation = None
    if move:
        source = move.group("source")
        destination = move.group("destination")
        source_path = Path(source)
        destination_path = Path(destination)
        source_file = root / source_path
        resolved_destination = (root / destination_path).resolve()
        try:
            resolved_destination.relative_to(root)
            resolved_source = source_file.resolve()
            resolved_source.relative_to(root)
            safe_paths = True
        except ValueError:
            safe_paths = False
        if (
            source in {node["id"] for node in analysis["nodes"]}
            and not source_path.is_absolute()
            and ".." not in source_path.parts
            and source_file.is_file()
            and not source_file.is_symlink()
            and safe_paths
            and not destination_path.is_absolute()
            and ".." not in destination_path.parts
            and destination_path.suffix.lower().lstrip(".") in SUPPORTED_EXTENSIONS
            and source_path.suffix.lower() == destination_path.suffix.lower()
            and not (root / destination_path).exists()
        ):
            proposed_transformation = {
                "type": "move_module",
                "source_path": source,
                "destination_path": destination,
            }

    return {
        "hypothesis": hypothesis,
        "repository": str(root),
        "evidence": matches,
        "affected_files": sorted(affected_paths),
        "likely_affected_tests": tests,
        "proposed_transformation": proposed_transformation,
        "analysis_scope": (
            "Matches repository-relative source paths and imported module names, "
            "then follows reverse internal dependencies. This is evidence-based "
            "impact discovery, not a prediction of code changes."
        ),
        "limitations": [
            "No code is changed by this analysis.",
            "Only explicit file moves with source and destination paths can be prepared for transformation.",
            "Repository behavior and runtime effects are not inferred.",
        ],
    }
