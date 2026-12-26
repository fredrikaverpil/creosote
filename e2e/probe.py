"""Find imports and their distributions without Creosote, for e2e/run.py.

Runs with a project's venv Python, so the stdlib `importlib.metadata` sees the
venv's distributions and `ast` parses with the project's grammar. Prints JSON:
the distributions providing each top-level import name, the top-level names
imported in the given paths (`.py` and `.pyi` files, notebook code cells), and the
files that failed to parse.
"""

import ast
import json
import sys
import textwrap
from importlib.metadata import packages_distributions
from pathlib import Path

SUFFIXES = (".py", ".pyi", ".ipynb")


def top_level_imports(source: str | bytes) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def notebook_sources(path: Path) -> list[str]:
    notebook = json.loads(path.read_text("utf-8-sig"))
    cells = notebook.get("cells") or [
        cell for sheet in notebook.get("worksheets", []) for cell in sheet["cells"]
    ]
    sources: list[str] = []
    for cell in cells:
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", cell.get("input", ""))
        lines = "".join(source).split("\n")
        if lines and lines[0].startswith("%%"):
            lines = lines[1:]
        code = textwrap.dedent("\n".join(lines)).split("\n")
        # IPython magics, shell commands and help: not Python.
        sources.append(
            "\n".join(
                "pass" if line.lstrip().startswith(("%", "!", "?")) else line
                for line in code
            )
        )
    return sources


def main() -> None:
    imports: dict[str, set[str]] = {}
    errors: list[str] = []
    for arg in sys.argv[1:]:
        root = Path(arg)
        files = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in files:
            if path.suffix not in SUFFIXES or not path.is_file():
                continue
            try:
                if path.suffix == ".ipynb":
                    sources: list[str | bytes] = [*notebook_sources(path)]
                else:
                    sources = [path.read_bytes()]
                names = set().union(*map(top_level_imports, sources))
            except (SyntaxError, ValueError):
                errors.append(str(path))
                continue
            for name in names:
                imports.setdefault(name, set()).add(str(path))
    json.dump(
        {
            "distributions": packages_distributions(),
            "imports": {name: sorted(files) for name, files in imports.items()},
            "errors": errors,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
