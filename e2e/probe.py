"""Find the distributions imported in the given paths, without Creosote.

Run by e2e/run.py with a project's venv Python, so `importlib.metadata` sees
the venv's distributions and `ast` parses with the project's grammar. Each
import in `.py` and `.pyi` files is located the way Python's path finder would
locate it, without running any code, and credited to the distributions whose
RECORD lists the located file. Prints JSON: the installed distributions, the
files importing each distribution, and the files that failed to parse.
"""

import ast
import json
import os
import sys
from importlib.machinery import (
    BYTECODE_SUFFIXES,
    EXTENSION_SUFFIXES,
    SOURCE_SUFFIXES,
    ExtensionFileLoader,
    FileFinder,
    ModuleSpec,
    SourceFileLoader,
    SourcelessFileLoader,
)
from importlib.metadata import distributions
from pathlib import Path

SUFFIXES = (".py", ".pyi")
LOADERS = (
    (ExtensionFileLoader, EXTENSION_SUFFIXES),
    (SourceFileLoader, SOURCE_SUFFIXES),
    (SourcelessFileLoader, BYTECODE_SUFFIXES),
)


def imported_names(source: bytes) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module is not None
        ):
            # `from google import genai` imports the submodule google.genai
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def find_spec(name: str, search: list[str]) -> ModuleSpec | None:
    """Find name in the search dirs as Python's path finder does, but without
    importing its parents."""
    portions: list[str] = []
    for entry in search:
        if not os.path.isdir(entry):
            continue
        spec = FileFinder(entry, *LOADERS).find_spec(name)
        if spec is None:
            continue
        if spec.loader is not None:
            return spec
        portions.extend(spec.submodule_search_locations or [])
    if not portions:
        return None
    spec = ModuleSpec(name, None, is_package=True)
    spec.submodule_search_locations = portions
    return spec


def locate(name: str) -> list[str]:
    """Return the file of the deepest module found along name, or the
    directories of name if it is a namespace package."""
    parts = name.split(".")
    spec = None
    found_parts = 0
    search = sys.path
    for i in range(1, len(parts) + 1):
        found = find_spec(".".join(parts[:i]), search)
        if found is None:
            break
        spec, found_parts = found, i
        if found.submodule_search_locations is None:
            break
        search = list(found.submodule_search_locations)
    if spec is None:
        return []
    if spec.has_location and spec.origin is not None:
        return [spec.origin]
    # a missing module in a namespace package, e.g. google.protobuf
    if found_parts < len(parts):
        return []
    return list(spec.submodule_search_locations or [])


def key(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def scan(args: list[str]) -> tuple[dict[str, set[str]], list[str]]:
    """Return the files importing each name, and the files that failed to parse."""
    importers: dict[str, set[str]] = {}
    errors: list[str] = []
    for arg in args:
        root = Path(arg)
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in files:
            if path.suffix not in SUFFIXES or not path.is_file():
                continue
            try:
                names = imported_names(path.read_bytes())
            except (SyntaxError, ValueError):
                errors.append(str(path))
                continue
            for name in names:
                importers.setdefault(name, set()).add(str(path))
    return importers, errors


def file_owners() -> dict[str, set[str]]:
    """Return the distributions whose RECORD lists each file."""
    owners: dict[str, set[str]] = {}
    for dist in distributions():
        for file in dist.files or []:
            owners.setdefault(key(str(dist.locate_file(file))), set()).add(dist.name)
    return owners


def main() -> None:
    importers, errors = scan(sys.argv[1:])
    owners = file_owners()

    def owners_of(path: str) -> set[str]:
        if path in owners:
            return owners[path]
        # namespace package: every distribution with a file below it
        below = path + os.sep
        return {d for p, ds in owners.items() if p.startswith(below) for d in ds}

    imports: dict[str, set[str]] = {}
    for name, paths in importers.items():
        for located in locate(name):
            for dist in owners_of(key(located)):
                imports.setdefault(dist, set()).update(paths)
    json.dump(
        {
            "installed": sorted({d.name for d in distributions()}),
            "imports": {dist: sorted(files) for dist, files in imports.items()},
            "errors": errors,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
