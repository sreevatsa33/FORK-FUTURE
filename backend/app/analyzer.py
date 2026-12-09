import os
import re
import threading
from pathlib import Path
from tree_sitter_language_pack import Pack
from .config import MAX_FILES, MAX_FILE_BYTES, IGNORED_DIRS

LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}

IMPORT_PATTERNS = {
    "python": [
        re.compile(r"^\s*from\s+([.\w]+)\s+import\b", re.MULTILINE),
        re.compile(r"^\s*import\s+([\w.]+)", re.MULTILINE),
    ],
    "javascript": [
        re.compile(r"""(?:import|export)\s+(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""),
        re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
    ],
    "typescript": [
        re.compile(r"""(?:import|export)\s+(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""),
        re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
    ],
    "tsx": [
        re.compile(r"""(?:import|export)\s+(?:[\s\S]*?\s+from\s+)?["']([^"']+)["']"""),
        re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
    ],
}

EXTENSIONS = [".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"]
_thread_state = threading.local()


def get_language_parser(language):
    if not hasattr(_thread_state, "pack"):
        _thread_state.pack = Pack.new()
        _thread_state.parsers = {}

    if language not in _thread_state.parsers:
        _thread_state.parsers[language] = _thread_state.pack.parser(language)

    return _thread_state.parsers[language]


def discover_files(root):
    files = []
    truncated = False

    for current, directories, filenames in os.walk(root):
        directories[:] = sorted(
            directory for directory in directories
            if directory not in IGNORED_DIRS
        )

        for filename in sorted(filenames):
            path = Path(current) / filename

            if path.suffix.lower() not in LANGUAGES:
                continue

            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue

            files.append(path)

            if len(files) >= MAX_FILES:
                truncated = True
                return files, truncated

    return files, truncated


def extract_imports(content, language):
    patterns = IMPORT_PATTERNS.get(language, [])
    imports = []

    for pattern in patterns:
        imports.extend(pattern.findall(content))

    return list(dict.fromkeys(imports))


def parse_file(path, root):
    language = LANGUAGES[path.suffix.lower()]
    relative_path = path.relative_to(root).as_posix()

    try:
        raw = path.read_bytes()
        content = raw.decode("utf-8", errors="replace")
        lines = len(content.splitlines())

        try:
            parser = get_language_parser(language)
            tree = parser.parse(raw)
            syntax_valid = not tree.root_node.has_error
        except Exception:
            syntax_valid = False

        imports = extract_imports(content, language)

        return {
            "id": relative_path,
            "label": path.name,
            "path": relative_path,
            "language": language,
            "lines": lines,
            "size": len(raw),
            "imports": imports,
            "syntax_valid": syntax_valid,
        }
    except OSError:
        return None


def resolve_import(import_name, source_path, root, language):
    candidates = []

    if language == "python":
        if import_name.startswith("."):
            level = len(import_name) - len(import_name.lstrip("."))
            module = import_name[level:]
            base = source_path.parent

            for _ in range(max(0, level - 1)):
                base = base.parent

            candidates.append(base / module.replace(".", "/"))
        else:
            candidates.append(root / import_name.replace(".", "/"))
    elif import_name.startswith("."):
        candidates.append(source_path.parent / import_name)

    for candidate in candidates:
        possible = [candidate]

        if candidate.suffix:
            possible.extend([
                candidate.parent / f"{candidate.stem}{extension}"
                for extension in EXTENSIONS
            ])
        else:
            possible.extend(
                candidate.with_suffix(extension)
                for extension in EXTENSIONS
            )
            possible.extend(
                candidate / f"index{extension}"
                for extension in EXTENSIONS
            )
            possible.append(candidate / "__init__.py")

        for option in possible:
            try:
                relative = option.resolve().relative_to(root.resolve()).as_posix()
            except (ValueError, OSError):
                continue

            if option.is_file():
                return relative

    return None


def count_components(node_ids, edges):
    parent = {node_id: node_id for node_id in node_ids}

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(first, second):
        root_first = find(first)
        root_second = find(second)

        if root_first != root_second:
            parent[root_second] = root_first

    for edge in edges:
        union(edge["source"], edge["target"])

    return len({find(node_id) for node_id in node_ids})


def analyze_repository(repo_path):
    root = Path(repo_path).expanduser().resolve()

    if not root.is_dir():
        raise ValueError(f"Repository path is not a directory: {root}")

    paths, truncated = discover_files(root)
    records = []

    for path in paths:
        record = parse_file(path, root)

        if record:
            records.append(record)

    node_ids = {record["id"] for record in records}
    nodes_by_id = {record["id"]: record for record in records}

    edges = []
    external_imports = 0
    fan_in = {node_id: 0 for node_id in node_ids}
    fan_out = {node_id: 0 for node_id in node_ids}
    seen_edges = set()

    for record in records:
        source = record["id"]
        source_path = root / source
        language = record["language"]

        for import_name in record["imports"]:
            target = resolve_import(
                import_name,
                source_path,
                root,
                language,
            )

            if target is None or target not in node_ids:
                external_imports += 1
                continue

            edge_key = (source, target, import_name)

            if edge_key in seen_edges:
                continue

            seen_edges.add(edge_key)

            edges.append({
                "source": source,
                "target": target,
                "import_name": import_name,
            })

            fan_out[source] += 1
            fan_in[target] += 1

    nodes = []

    for node_id, record in nodes_by_id.items():
        nodes.append({
            "id": node_id,
            "label": record["label"],
            "language": record["language"],
            "lines": record["lines"],
            "fan_in": fan_in[node_id],
            "fan_out": fan_out[node_id],
            "imports": record["imports"],
        })

    nodes.sort(key=lambda item: item["id"])
    edges.sort(key=lambda item: (item["source"], item["target"], item["import_name"]))

    language_counts = {}

    for record in records:
        language = record["language"]
        language_counts[language] = language_counts.get(language, 0) + 1

    unique_relationships = {
        (edge["source"], edge["target"])
        for edge in edges
    }

    file_count = len(nodes)
    dependency_count = len(edges)
    total_lines = sum(record["lines"] for record in records)

    possible_dependencies = file_count * (file_count - 1)
    dependency_density = (
        len(unique_relationships) / possible_dependencies
        if possible_dependencies > 0
        else 0.0
    )

    top_fan_out = sorted(
        [
            {"id": node_id, "fan_out": count}
            for node_id, count in fan_out.items()
        ],
        key=lambda item: (-item["fan_out"], item["id"]),
    )[:5]

    return {
        "root": str(root),
        "nodes": nodes,
        "edges": edges,
        "metrics": {
            "files": file_count,
            "internaßl_dependencies": dependency_count,
            "external_imports": external_imports,
            "weakly_connected_components": count_components(node_ids, edges),
            "dependency_density": dependency_density,
            "total_lines": total_lines,
            "languages": language_counts,
            "top_fan_out": top_fan_out,
        },
        "truncated": truncated,
    }
