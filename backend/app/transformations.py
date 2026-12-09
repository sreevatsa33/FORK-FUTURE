
import os
import re
import shutil
import difflib
from pathlib import Path
from .config import IGNORED_DIRS

EXTENSIONS = {".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}

JS_IMPORT = re.compile(
    r"""(?P<prefix>\b(?:from\s*|import\s*|require\s*\(\s*))(?P<quote>["'])(?P<specifier>[^"']+)(?P=quote)"""
)

PY_FROM_IMPORT = re.compile(
    r"(?m)^(?P<prefix>\s*from\s+)(?P<module>[.\w]+)(?P<suffix>\s+import\b)"
)

PY_IMPORT = re.compile(
    r"(?m)^(?P<prefix>\s*import\s+)(?P<module>[\w.]+)(?P<suffix>\s*(?:#.*)?$)"
)


def safe_path(root, value):
    relative = Path(value)

    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Paths must be relative to the scenario repository")

    resolved = (root / relative).resolve()

    try:
        resolved.relative_to(root.resolve())
    except ValueError as error:
        raise ValueError("Path escapes the scenario repository") from error

    return resolved


def js_target(root, importer, specifier):
    if not specifier.startswith("."):
        return None

    candidate = (importer.parent / specifier).resolve()

    possibilities = [candidate]

    if not candidate.suffix:
        possibilities.extend(candidate.with_suffix(ext) for ext in EXTENSIONS)
        possibilities.extend(candidate / f"index{ext}" for ext in EXTENSIONS)

    for option in possibilities:
        try:
            option.resolve().relative_to(root.resolve())
        except ValueError:
            continue

        if option.is_file():
            return option.resolve()

    return None


def relative_js_import(importer, target, original):
    value = os.path.relpath(target, importer.parent).replace(os.sep, "/")

    if not value.startswith("."):
        value = "./" + value

    if not Path(original).suffix and Path(value).suffix:
        value = value[:-len(Path(value).suffix)]

    return value


def module_name(root, path):
    relative = path.relative_to(root)

    if relative.name == "__init__.py":
        relative = relative.parent
    else:
        relative = relative.with_suffix("")

    return ".".join(relative.parts)


def move_module(worktree, source_path, destination_path, dry_run=False):
    root = Path(worktree).resolve()

    if not root.is_dir():
        raise ValueError("Scenario worktree does not exist")

    source = safe_path(root, source_path)
    destination = safe_path(root, destination_path)

    if not source.is_file():
        raise ValueError("Source must be an existing file")

    if source.suffix.lower() not in EXTENSIONS:
        raise ValueError("Unsupported source file extension")

    if destination.exists():
        raise ValueError("Destination already exists")

    if source == destination:
        raise ValueError("Source and destination are identical")

    destination.parent.mkdir(parents=True, exist_ok=True)

    old_module = module_name(root, source) if source.suffix == ".py" else None
    new_module = module_name(root, destination) if destination.suffix == ".py" else None

    files = []

    for current, directories, filenames in os.walk(root):
        directories[:] = [
            directory for directory in directories
            if directory not in IGNORED_DIRS
        ]

        for filename in filenames:
            path = Path(current) / filename

            if path.suffix.lower() in EXTENSIONS and path.is_file() and not path.is_symlink():
                files.append(path.resolve())

    changes = {}
    updated_files = []
    warnings = []

    for path in files:
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue

        updated = content
        importer_after = destination if path == source else path

        if path.suffix.lower() in {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}:
            def replace_js(match):
                target = js_target(root, path, match.group("specifier"))

                if target != source:
                    return match.group(0)

                return (
                    match.group("prefix")
                    + match.group("quote")
                    + relative_js_import(importer_after, destination, match.group("specifier"))
                    + match.group("quote")
                )

            updated = JS_IMPORT.sub(replace_js, updated)

        elif path.suffix.lower() == ".py" and old_module and new_module:
            updated = PY_FROM_IMPORT.sub(
                lambda match: (
                    match.group("prefix")
                    + new_module
                    + match.group("suffix")
                    if match.group("module") == old_module
                    else match.group(0)
                ),
                updated,
            )

            updated = PY_IMPORT.sub(
                lambda match: (
                    match.group("prefix")
                    + new_module
                    + match.group("suffix")
                    if match.group("module") == old_module
                    else match.group(0)
                ),
                updated,
            )

        if updated != content:
            changes[path] = updated
            updated_files.append(path.relative_to(root).as_posix())

    if dry_run:
        patches = []
        source_relative = source.relative_to(root).as_posix()
        destination_relative = destination.relative_to(root).as_posix()
        source_content = source.read_text(encoding="utf-8")
        patches.append({
            "path": destination_relative,
            "change": "added",
            "diff": "\n".join(difflib.unified_diff(
                [],
                source_content.splitlines(),
                fromfile="/dev/null",
                tofile=f"b/{destination_relative}",
                lineterm="",
            )),
        })
        patches.append({
            "path": source_relative,
            "change": "removed",
            "diff": "\n".join(difflib.unified_diff(
                source_content.splitlines(),
                [],
                fromfile=f"a/{source_relative}",
                tofile="/dev/null",
                lineterm="",
            )),
        })

        for original_path, updated_content in changes.items():
            if original_path == source:
                continue
            original_content = original_path.read_text(encoding="utf-8")
            relative = original_path.relative_to(root).as_posix()
            patches.append({
                "path": relative,
                "change": "modified",
                "diff": "\n".join(difflib.unified_diff(
                    original_content.splitlines(),
                    updated_content.splitlines(),
                    fromfile=f"a/{relative}",
                    tofile=f"b/{relative}",
                    lineterm="",
                )),
            })

        return {
            "transformation": "move_module",
            "moved_from": source_relative,
            "moved_to": destination_relative,
            "imports_updated": len(updated_files),
            "updated_files": sorted(
                path for path in updated_files
                if path != source_relative
            ),
            "warnings": warnings,
            "dry_run": True,
            "patches": sorted(patches, key=lambda item: item["path"]),
        }

    shutil.move(str(source), str(destination))

    for original_path, updated_content in changes.items():
        target_path = destination if original_path == source else original_path
        target_path.write_text(updated_content, encoding="utf-8")

    if old_module:
        warnings.append(
            "Relative Python imports, package-level imports and dynamic imports "
            "may need manual review."
        )

    return {
        "transformation": "move_module",
        "moved_from": source.relative_to(root).as_posix(),
        "moved_to": destination.relative_to(root).as_posix(),
        "imports_updated": len(updated_files),
        "updated_files": sorted(
            path for path in updated_files
            if path != source.relative_to(root).as_posix()
        ),
        "warnings": warnings,
    }
