import os
import re
from functools import lru_cache
from pathlib import Path
from collections import defaultdict

import networkx as nx
from tree_sitter_language_pack import Pack

from .config import IGNORED_DIRS, MAX_FILES, MAX_FILE_BYTES

PACK = Pack.new()

LANGUAGES = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rb": "ruby",
    ".php": "php",
    ".cs": "c_sharp",
    ".swift": "swift",
    ".scala": "scala",
    ".sh": "bash"
}

IMPORT_PATTERNS = {
    "python": [
        r"^\s*from\s+([\w.]+)\s+import\b",
        r"^\s*import\s+([\w.]+)"
    ],
    "javascript": [
        r"\bimport\s+(?:[\w*{},\s]+\s+from\s+)?['\"]([^'\"]+)['\"]",
        r"\bexport\s+[\w*{},\s]+\s+from\s+['\"]([^'\"]+)['\"]",
        r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"
    ],
    "typescript": [
        r"\bimport\s+(?:type\s+)?(?:[\w*{},\s]+\s+from\s+)?['\"]([^'\"]+)['\"]",
        r"\bexport\s+[\w*{},\s]+\s+from\s+['\"]([^'\"]+)['\"]",
        r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"
    ],
    "tsx": [
        r"\bimport\s+(?:type\s+)?(?:[\w*{},\s]+\s+from\s+)?['\"]([^'\"]+)['\"]",
        r"\bexport\s+[\w*{},\s]+\s+from\s+['\"]([^'\"]+)['\"]",
        r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"
    ],
    "go": [
        r'\bimport\s+(?:\w+\s+)?"([^"]+)"'
    ],
    "rust": [
        r"\buse\s+([\w:]+)",
        r"\bmod\s+(\w+)\s*;"
    ],
    "java": [
        r"^\s*import\s+(?:static\s+)?([\w.]+)"
    ],
    "kotlin": [
        r"^\s*import\s+([\w.]+)"
    ],
    "c": [
        r'^\s*#include\s*[<"]([^>"]+)[>"]'
    ],
    "cpp": [
        r'^\s*#include\s*[<"]([^>"]+)[>"]'
    ],
    "ruby": [
        r"\brequire\s*['\"]([^'\"]+)['\"]"
    ],
    "php": [
        r"\b(?:require|include)(?:_once)?\s*\(?\s*['\"]([^'\"]+)['\"]"
    ],
    "c_sharp": [
        r"^\s*using\s+([\w.]+)\s*;"
    ],
    "swift": [
        r"^\s*import\s+([\w.]+)"
    ],
    "scala": [
        r"^\s*import\s+([\w.]+)"
    ],
    "bash": [
        r"^\s*source\s+['\"]?([^'\"\s]+)"
    ]
}


@lru_cache(maxsize=None)
def get_language_parser(language: str):
    return PACK.parser(language)


def discover_files(root: Path) -> list[Path]:
    found = []

    for current, dirs, files in os.walk(root):
        dirs[:] = [directory for directory in dirs if directory not in IGNORED_DIRS]

        for name in files:
            path = Path(current) / name

            if path.suffix.lower() not in LANGUAGES:
                continue

            try:
                if path.stat().st_size <= MAX_FILE_BYTES:
                    found.append(path)
            except OSError:
                continue

            if len(found) >= MAX_FILES:
                return found

    return found


def parse_file(path: Path, root: Path) -> dict:
    relative = path.relative_to(root).as_posix()
    language = LANGUAGES[path.suffix.lower()]

    try:
        source = path.read_bytes()
        text = source.decode("utf-8", errors="replace")
    except OSError:
        return {
            "path": relative,
            "language": language,
            "imports": [],
            "lines": 0,
            "parse_ok": False
        }

    parse_ok = False

    try:
        parser = get_language_parser(language)
        tree = parser.parse(source)
        parse_ok = tree is not None and not tree.root_node.has_error
    except Exception:
        parse_ok = False

    imports = []
    patterns = IMPORT_PATTERNS.get(language, [])

    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.MULTILINE):
            value = next((group for group in match.groups() if group), None)

            if value and value not in imports:
                imports.append(value)

    return {
        "path": relative,
        "language": language,
        "imports": imports,
        "lines": len(text.splitlines()),
        "parse_ok": parse_ok
    }


def resolve_import(source_file: str, imported: str, language: str, known: set[str]) -> str | None:
    if language in {"javascript", "typescript", "tsx"} and imported.startswith("."):
        base = Path(source_file).parent / imported

        candidates = [base.as_posix()]
        candidates.extend(
            base.as_posix() + extension
            for extension in [".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"]
        )
        candidates.extend(
            (base / ("index" + extension)).as_posix()
            for extension in [".js", ".jsx", ".ts", ".tsx", ".mjs"]
        )

        return next((candidate for candidate in candidates if candidate in known), None)

    if language == "python" and not imported.startswith("."):
        dotted = imported.replace(".", "/")
        candidates = [
            dotted + ".py",
            dotted + "/__init__.py"
        ]

        source_parent = Path(source_file).parent
        candidates.extend(
            (source_parent / item).as_posix()
            for item in list(candidates)
        )

        return next((candidate for candidate in candidates if candidate in known), None)

    if language == "go":
        tail = imported.rstrip("/").split("/")[-1]
        return next(
            (item for item in known if Path(item).parent.name == tail),
            None
        )

    if language == "rust":
        module = imported.split("::")[0]

        candidates = [
            f"{module}.rs",
            f"{module}/mod.rs",
            (Path(source_file).parent / f"{module}.rs").as_posix()
        ]

        return next((candidate for candidate in candidates if candidate in known), None)

    return None


def analyze_repository(repo_path: str) -> dict:
    root = Path(repo_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Repository directory does not exist: {root}")

    files = discover_files(root)
    records = [parse_file(path, root) for path in files]
    known = {record["path"] for record in records}

    graph = nx.DiGraph()

    for record in records:
        graph.add_node(
            record["path"],
            language=record["language"],
            lines=record["lines"],
            parse_ok=record["parse_ok"]
        )

    external = defaultdict(int)

    for record in records:
        for imported in record["imports"]:
            target = resolve_import(
                record["path"],
                imported,
                record["language"],
                known
            )

            if target and target != record["path"]:
                graph.add_edge(
                    record["path"],
                    target,
                    import_name=imported
                )
            elif not imported.startswith((".", "/")):
                external[imported] += 1

    nodes = []

    for path, data in graph.nodes(data=True):
        nodes.append({
            "id": path,
            "label": Path(path).name,
            **data,
            "fan_in": graph.in_degree(path),
            "fan_out": graph.out_degree(path)
        })

    edges = [
        {
            "source": source,
            "target": target,
            **data
        }
        for source, target, data in graph.edges(data=True)
    ]

    language_counts = defaultdict(int)

    for record in records:
        language_counts[record["language"]] += 1

    component_count = (
        nx.number_weakly_connected_components(graph)
        if graph.number_of_nodes()
        else 0
    )

    possible_edges = graph.number_of_nodes() * max(graph.number_of_nodes() - 1, 1)

    metrics = {
        "files": graph.number_of_nodes(),
        "internal_dependencies": graph.number_of_edges(),
        "external_imports": sum(external.values()),
        "weakly_connected_components": component_count,
        "dependency_density": round(
            graph.number_of_edges() / possible_edges,
            5
        ) if possible_edges else 0,
        "total_lines": sum(record["lines"] for record in records),
        "languages": dict(
            sorted(
                language_counts.items(),
                key=lambda item: (-item[1], item[0])
            )
        ),
        "top_fan_out": sorted(
            nodes,
            key=lambda item: item["fan_out"],
            reverse=True
        )[:10],
        "top_external_imports": sorted(
            [
                {"name": name, "count": count}
                for name, count in external.items()
            ],
            key=lambda item: item["count"],
            reverse=True
        )[:20]
    }

    return {
        "root": str(root),
        "nodes": nodes,
        "edges": edges,
        "metrics": metrics,
        "files": records,
        "truncated": len(files) >= MAX_FILES
    }
