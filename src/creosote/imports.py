import ast
from collections import deque
from collections.abc import Generator
from pathlib import Path

from loguru import logger

from creosote.django_settings import parse_django_settings
from creosote.models import ImportInfo, ParsedCode, UnparsableSource
from creosote.notebooks import cell_as_python, is_cell_magic, read_notebook_cells


def iter_statements(root: ast.AST) -> Generator[ast.AST, None, None]:
    """Yield root and every statement nested in it, in ast.walk order.

    Skips expressions, as they never contain statements.
    """
    todo = deque([root])
    while todo:
        node = todo.popleft()
        yield node
        todo.extend(
            child
            for child in ast.iter_child_nodes(node)
            if isinstance(child, (ast.stmt, ast.excepthandler, ast.match_case))
        )


def parse_file(path: Path) -> ParsedCode:
    """Parse a source file or notebook for imports.

    A source that cannot be parsed is skipped with a warning, and listed as
    unparsable; a notebook cell with a cell magic, whose body may not be Python,
    only warns.

    Credit:
        https://stackoverflow.com/a/9049549/2448495
    """
    cell_magics: set[str] = set()
    if path.suffix == ".ipynb":
        cells = read_notebook_cells(path)
        sources = {name: cell_as_python(cell) for name, cell in cells.items()}
        cell_magics = {name for name, cell in cells.items() if is_cell_magic(cell)}
    else:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            sources = {str(path): fh.read()}

    parsed = ParsedCode()
    for name, source in sources.items():
        try:
            root = ast.parse(source, path)
        except SyntaxError as e:
            logger.warning(f"Syntax error, cannot AST-parse {name}: {e}")
            if name not in cell_magics:
                parsed.unparsable.append(UnparsableSource(name, e.msg, e.lineno))
            continue

        for node in iter_statements(root):
            if isinstance(node, ast.Import):
                module: tuple[str, ...] = ()
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                module = (
                    tuple(node.module.split(".")) if node.module is not None else ()
                )
            else:
                continue  # not an import, or a relative one (a local module)

            parsed.imports.extend(
                ImportInfo(
                    module=module,
                    name=tuple(n.name.split(".")),
                    alias=n.asname,
                )
                for n in node.names
            )
    return parsed


def get_first_party_module_names(root: Path) -> set[str]:
    """Return the names of the project's own top-level modules in root.

    Root is a project folder, such as the folder of the deps file. Its
    modules are the *.py files and the regular packages (folders with an
    __init__.py) directly in it. Run from root, they come first on
    sys.path, so they shadow installed modules of the same name. A folder
    without __init__.py is a namespace package and shadows nothing: a
    regular package found later on sys.path wins.
    """
    modules = {p.stem for p in root.glob("*.py") if p.is_file()}
    packages = {p.parent.name for p in root.glob("*/__init__.py") if p.is_file()}
    return modules | packages


def drop_first_party_imports(imports: list[ImportInfo], root: Path) -> list[ImportInfo]:
    """Return the imports without those of the project's own modules in root.

    An import is first-party when its top-level name is a module or regular
    package in root (see get_first_party_module_names). E.g. with
    root/yaml.py, `import yaml` loads that file, not PyYAML, so it cannot
    count as a use of a dependency. The dropped imports are logged at debug
    level.
    """
    first_party_names = get_first_party_module_names(root)
    first_party_imports = [
        i for i in imports if (i.module or i.name)[0] in first_party_names
    ]
    if first_party_imports:
        logger.debug(f"Imports of local modules in {root}, matching no dependency:")
        for imp in first_party_imports:
            logger.debug(f"- {imp}")
    return [i for i in imports if (i.module or i.name)[0] not in first_party_names]


def parse_code(paths: list[Path], django_settings: Path | None = None) -> ParsedCode:
    """Parse the source code and the Django settings file for imports.

    See parse_file and parse_django_settings.
    """
    resolved_paths: list[Path] = []
    parsed = ParsedCode()

    for path in paths:
        if path.is_dir():
            for pattern in ("**/*.py", "**/*.pyi", "**/*.ipynb"):
                resolved_paths.extend(
                    sorted(p for p in path.glob(pattern) if p.is_file())
                )
        else:
            resolved_paths.append(path.resolve())

    for resolved_path in resolved_paths:
        logger.debug(f"Parsing {resolved_path}")
        parsed.extend(parse_file(resolved_path))
    if django_settings is not None:
        parsed.extend(parse_django_settings(django_settings))

    parsed.imports = list(dict.fromkeys(parsed.imports))

    logger.debug("Imports found in code:")
    for imp in parsed.imports:
        logger.debug(f"- {imp}")

    return parsed
