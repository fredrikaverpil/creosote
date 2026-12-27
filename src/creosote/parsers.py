import ast
import json
import re
import textwrap
import tomllib
from collections import deque
from collections.abc import Generator, Mapping
from pathlib import Path
from typing import TypeGuard, cast

from loguru import logger
from packaging.dependency_groups import CyclicDependencyGroup, DependencyGroupResolver
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from pip_requirements_parser import (  # pyright: ignore[reportMissingTypeStubs]
    RequirementsFile,
)
from typing_extensions import override

from creosote.models import DepName, ImportInfo, ParsedCode, UnparsableSource

GroupName = str
PackageName = str
PEP621Type1 = list[PackageName]
PEP621Type2 = dict[GroupName, list[PackageName]]
PEP621Types = PEP621Type1 | PEP621Type2
PEP735Type1 = dict[GroupName, list[PackageName]]
PEP735Type2 = dict[GroupName, list[dict[str, PackageName] | str]]
PEP735Type3 = list[dict[str, PackageName] | str]
PEP735Types = PEP735Type1 | PEP735Type2 | PEP735Type3
PoetryType1 = dict[PackageName, str]
PoetryType2 = dict[PackageName, dict[str, str]]
PoetryType3 = dict[PackageName, str | dict[str, str]]
PoetryType4 = dict[PackageName, list[dict[str, str]]]
PoetryTypes = PoetryType1 | PoetryType2 | PoetryType3 | PoetryType4
PipfileType1 = dict[PackageName, str]
PipfileType2 = dict[PackageName, dict[str, str]]
PipfileType3 = dict[PackageName, str | dict[str, str]]
PipfileTypes = PipfileType1 | PipfileType2 | PipfileType3
# Keys of a Poetry dependency table that make it conditional
POETRY_MARKER_KEYS = frozenset({"markers", "python", "platform"})
# Keys of a Pipfile dependency table that make it conditional: `markers` and
# the PEP 508 marker variables
PIPFILE_MARKER_KEYS = frozenset(
    {
        "markers",
        "implementation_name",
        "implementation_version",
        "os_name",
        "platform_machine",
        "platform_python_implementation",
        "platform_release",
        "platform_system",
        "platform_version",
        "python_full_version",
        "python_version",
        "sys_platform",
    }
)
AllSupportedTypes = (
    PEP621Type1
    | PEP621Type2
    | PEP735Type1
    | PEP735Type2
    | PEP735Type3
    | PoetryType1
    | PoetryType2
    | PoetryType3
    | PoetryType4
    | PipfileType1
    | PipfileType2
    | PipfileType3
)


TOML_SECTION_PREFIXES = (
    "project.",
    "tool.pdm",
    "dependency-groups",
    "tool.poetry",
    "packages",
    "dev-packages",
)
# Start of a line of IPython syntax: a magic (`%cmd`, `%%cmd`) or shell command
# (`!cmd`), maybe assigned (`x = !cmd`), or help (`?obj`, `obj?`, `obj??`); not
# the `%` and `!=` operators of a continued expression
IPYTHON_LINE = re.compile(
    r"""
    ^\s*(?:
        (?:[A-Za-z_][\w.]*\s*=\s*)?(?:%%?[A-Za-z]|!(?!=))
      | \?
      | [A-Za-z_][\w.]*\?\??\s*$
    )
    """,
    re.VERBOSE,
)


def is_toml_deps_file(deps_file: str) -> bool:
    return deps_file.endswith((".toml", "Pipfile"))


def is_requirements_deps_file(deps_file: str) -> bool:
    return deps_file.endswith((".txt", ".in"))


def is_supported_section(section: str) -> bool:
    return section.startswith(TOML_SECTION_PREFIXES)


# errors in a group's includes, which make the group unusable
DEPENDENCY_GROUP_INCLUDE_ERRORS = (LookupError, CyclicDependencyGroup)


def find_dependency_group_error(deps_file: str, section: str) -> str | None:
    """Return why the includes of a dependency-groups.<name> section don't resolve.

    Only the named group and the groups it includes are checked.
    """
    group = section.removeprefix("dependency-groups.")
    if group == section:
        return None
    with open(deps_file, "rb") as infile:
        groups = tomllib.load(infile).get("dependency-groups")
    if not is_dict_of_objects(groups) or group not in groups:
        return None
    try:
        _ = DependencyGroupResolver(cast(PEP735Type2, groups)).resolve(group)
    except ExceptionGroup as e:
        if errors := e.subgroup(DEPENDENCY_GROUP_INCLUDE_ERRORS):
            return f"invalid include in {section}: {errors.exceptions[0]}"
    return None


def get_pep735_dep_strings(
    dependency_groups: Mapping[str, object], group: GroupName
) -> list[str]:
    """Return the dependency strings of a PEP 735 group and the groups it includes.

    Entries that are neither a string nor an include, and groups that are
    missing or not a list, are skipped.
    """
    groups = {canonicalize_name(name): v for name, v in dependency_groups.items()}
    visited: set[str] = set()

    def walk(name: str) -> list[str]:
        name = canonicalize_name(name)
        items = groups.get(name)
        if name in visited or not isinstance(items, list):
            return []
        visited.add(name)
        dep_strings: list[str] = []
        for item in cast(list[object], items):
            if isinstance(item, str):
                dep_strings.append(item)
            elif is_dict_of_objects(item) and item.keys() == {"include-group"}:
                include = item["include-group"]
                if isinstance(include, str):
                    dep_strings.extend(walk(include))
        return dep_strings

    return walk(group)


def is_list_type(var: AllSupportedTypes) -> TypeGuard[PEP621Type1]:
    return isinstance(var, list)


def is_dict_of_lists(
    var: AllSupportedTypes,
) -> TypeGuard[PEP621Type2 | PEP735Type1 | PEP735Type2 | PoetryType4]:
    return isinstance(var, dict) and all(isinstance(v, list) for v in var.values())


def is_pep621_dict_of_lists(
    var: AllSupportedTypes,
) -> TypeGuard[PEP621Type2]:
    """Type guard specifically for PEP621Type2."""
    return (
        isinstance(var, dict)
        and all(isinstance(v, list) for v in var.values())
        and all(all(isinstance(item, str) for item in v) for v in var.values())
    )


def is_dict_of_objects(value: object) -> TypeGuard[dict[str, object]]:
    """Return whether value is a TOML table or JSON object, typed for key lookups."""
    return isinstance(value, dict)


def get_dotted(table: dict[str, object], dotted_key: str) -> object:
    """Return the value at a dotted key, such as "project.dependencies".

    Raises KeyError if any part of the key is missing.
    """
    value: object = table
    for key in dotted_key.split("."):
        if not is_dict_of_objects(value) or key not in value:
            raise KeyError(dotted_key)
        value = value[key]
    return value


class DependencyReader:
    """Read dependencies from various dependency file formats."""

    def __init__(
        self,
        deps_file: str,
        sections: list[str],
        exclude_deps: list[DepName],
    ) -> None:
        always_excluded_deps = [DepName("python")]  # occurs in Poetry setup

        self.deps_file: str = deps_file
        self.sections: list[str] = sections
        self.exclude_deps: list[DepName] = exclude_deps + always_excluded_deps
        self._all_dep_names: list[str] | None = None
        # (name, has a marker) per declaration
        self._declarations: list[tuple[str, bool]] = []

    def read(self) -> list[str]:
        """Read dependency names from the spec file, with exclusions applied."""
        logger.debug(f"Parsing {self.deps_file} for dependencies...")

        excluded = set(self.exclude_deps)
        dep_names = [d for d in self.read_all() if DepName(d) not in excluded]

        found = ", ".join(dep_names)
        logger.info(f"Found dependencies in {self.deps_file}: {found}")

        return dep_names

    def read_all(self) -> list[str]:
        """Read dependency names from the spec file, without exclusions applied.

        The file is parsed on the first call only. Each dependency appears
        once, in order, as first spelled.
        """
        if self._all_dep_names is None:
            unique = dict.fromkeys(DepName(d) for d in self._parse())
            self._all_dep_names = [d.given for d in unique]
        return self._all_dep_names

    def read_marked(self) -> list[str]:
        """Read names of dependencies declared only with an environment marker."""
        _ = self.read_all()
        unmarked = {
            DepName(n) for n, has_marker in self._declarations if not has_marker
        }
        marked = dict.fromkeys(DepName(n) for n, _ in self._declarations)
        return [d.given for d in marked if d not in unmarked]

    def _parse(self) -> list[str]:
        if is_toml_deps_file(self.deps_file):
            return self.read_toml(self.deps_file, self.sections)
        elif is_requirements_deps_file(self.deps_file):
            return self.read_requirements(self.deps_file)
        else:
            raise NotImplementedError(
                f"Dependency specs file {self.deps_file} is not supported."
            )

    def get_deps_from_pep621_toml(
        self, section_contents: PEP621Types
    ) -> list[PackageName]:
        """Get dependency names from toml file using the PEP621 spec.

        The dependency strings are expected to follow PEP508.
        """

        dep_strings: list[str] = []
        if is_list_type(section_contents):
            for dep_string in section_contents:
                dep_strings.append(dep_string)
        elif is_pep621_dict_of_lists(section_contents):
            for _, dep_string_list in section_contents.items():
                for dep_string in dep_string_list:
                    dep_strings.append(dep_string)
        else:
            raise TypeError("Unexpected dependency format, list expected.")

        return self.get_deps_from_dep_strings(dep_strings)

    def get_deps_from_pep735_toml(
        self, section_contents: PEP735Types
    ) -> list[PackageName]:
        """Get dependency names from toml file using the PEP735 spec.

        The dependency strings are expected to follow PEP508.
        """

        dep_strings: list[str] = []
        if is_list_type(section_contents):
            for item in section_contents:
                if type(item) is not str:
                    logger.debug(f"Skipping non-string entry: {item}")
                    continue
                dep_strings.append(item)
        elif is_dict_of_lists(section_contents):
            for _, dep_string_list in section_contents.items():
                for dep_string in dep_string_list:
                    if type(dep_string) is not str:
                        logger.debug(f"Skipping non-string entry: {dep_string}")
                        continue
                    dep_strings.append(dep_string)
        else:
            raise TypeError("Unexpected dependency format, list expected.")

        return self.get_deps_from_dep_strings(dep_strings)

    def get_deps_from_pep735_group(
        self, dependency_groups: PEP735Type2, group: GroupName
    ) -> list[PackageName]:
        """Get dependency names from a PEP 735 group and the groups it includes.

        Errors in includes are raised; find_dependency_group_error reports
        them. Other invalid entries and groups are skipped, with a warning.
        """
        try:
            requirements = DependencyGroupResolver(dependency_groups).resolve(group)
        except ExceptionGroup as e:
            if e.subgroup(DEPENDENCY_GROUP_INCLUDE_ERRORS):
                raise
            for error in e.exceptions:
                # get_deps_from_dep_strings warns of these
                if not isinstance(error, InvalidRequirement):
                    logger.warning(f"Ignoring invalid dependency-groups data: {error}")
            dep_strings = get_pep735_dep_strings(dependency_groups, group)
        else:
            dep_strings = [str(r) for r in requirements]
        return self.get_deps_from_dep_strings(dep_strings)

    def get_deps_from_dep_strings(self, dep_strings: list[str]) -> list[PackageName]:
        """Get dependency names from PEP 508 dependency strings."""
        section_deps: list[PackageName] = []
        for dep_string in dep_strings:
            requirement = self.parse_dep_string(dep_string)
            if requirement:
                section_deps.append(requirement.name)
                self._declarations.append(
                    (requirement.name, requirement.marker is not None)
                )
            else:
                logger.warning(f"Could not parse dependency string: {dep_string}")

        return section_deps

    def assert_is_dict(self, obj: object) -> None:
        if not isinstance(obj, dict):
            raise TypeError("Unexpected dependency format, dict expected.")

    def get_deps_from_toml_section_keys(
        self,
        section_contents: PoetryTypes | PipfileTypes,
        marker_keys: frozenset[str],
    ) -> list[PackageName]:
        """Get dependency names from toml section's dict keys."""
        self.assert_is_dict(section_contents)
        for name, spec in section_contents.items():
            self._declarations.append((name, self.has_marker_key(spec, marker_keys)))
        return list(section_contents.keys())

    @staticmethod
    def has_marker_key(
        spec: str | dict[str, str] | list[dict[str, str]], marker_keys: frozenset[str]
    ) -> bool:
        """Return whether every table of a dependency has a marker key."""
        specs = spec if isinstance(spec, list) else [spec]
        return bool(specs) and all(
            isinstance(s, dict) and not marker_keys.isdisjoint(s) for s in specs
        )

    def read_toml(self, deps_file: str, sections: list[str]) -> list[str]:
        """Read dependency names from toml spec file."""
        with open(deps_file, "rb") as infile:
            contents = tomllib.load(infile)

        dep_names: list[str] = []

        for section in sections:
            try:
                section_contents = cast(
                    AllSupportedTypes, get_dotted(contents, section)
                )
            except KeyError:
                logger.warning(f"Ignoring non-existing section: {section}")
                continue

            logger.debug(f"{sections}: {section_contents}")

            section_dep_names: list[str] = []
            if section.startswith("project."):
                logger.debug(f"Detected PEP-621 toml section in {deps_file}")
                section_dep_names = self.get_deps_from_pep621_toml(
                    cast(PEP621Types, section_contents)
                )
            elif section.startswith("tool.pdm"):
                logger.debug(f"Detected PDM toml section in {deps_file}")
                section_dep_names = self.get_deps_from_pep621_toml(
                    cast(PEP621Types, section_contents)
                )
            elif section.startswith("dependency-groups."):
                logger.debug(f"Detected PEP-735 toml section in {deps_file}")
                section_dep_names = self.get_deps_from_pep735_group(
                    cast(PEP735Type2, contents["dependency-groups"]),
                    section.removeprefix("dependency-groups."),
                )
            elif section.startswith("dependency-groups"):
                logger.debug(f"Detected PEP-735 toml section in {deps_file}")
                section_dep_names = self.get_deps_from_pep735_toml(
                    cast(PEP735Types, section_contents)
                )
            elif section.startswith("tool.poetry"):
                logger.debug(f"Detected Poetry toml section in {deps_file}")
                section_dep_names = self.get_deps_from_toml_section_keys(
                    cast(PoetryTypes, section_contents), POETRY_MARKER_KEYS
                )
            elif section.startswith("packages") or section.startswith("dev-packages"):
                logger.debug(f"Detected pipenv/Pipfile toml section in {deps_file}")
                section_dep_names = self.get_deps_from_toml_section_keys(
                    cast(PipfileType1, section_contents), PIPFILE_MARKER_KEYS
                )
            else:
                raise TypeError("Unsupported dependency format.")

            if not section_dep_names:
                logger.warning(f"No dependencies found in section {section}")
            else:
                dep_names.extend(section_dep_names)

        return sorted(dep_names)

    def read_requirements(self, deps_file: str) -> list[str]:
        """Read dependency names from requirements.txt-format file."""
        dep_from_req = RequirementsFile.from_file(deps_file).requirements
        self._declarations.extend(
            (dep.name, dep.marker is not None)
            for dep in dep_from_req
            if dep.name is not None
        )
        return sorted([dep.name for dep in dep_from_req if dep.name is not None])

    @staticmethod
    def parse_dep_string(dep: str) -> Requirement | None:
        """Return the requirement of a PEP 508 dependency string, or None if invalid."""
        try:
            return Requirement(dep)
        except InvalidRequirement:
            return None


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


def parse_file(path: str) -> ParsedCode:
    """Parse a source file or notebook for imports.

    A source that cannot be parsed is skipped with a warning, and listed as
    unparsable; a notebook cell with a cell magic, whose body may not be Python,
    only warns.

    Credit:
        https://stackoverflow.com/a/9049549/2448495
    """
    cell_magics: set[str] = set()
    if Path(path).suffix == ".ipynb":
        cells = read_notebook_cells(path)
        sources = {name: cell_as_python(cell) for name, cell in cells.items()}
        cell_magics = {name for name, cell in cells.items() if is_cell_magic(cell)}
    else:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            sources = {path: fh.read()}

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
                module = tuple(node.module.split(".")) if node.module else ()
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


def as_list(value: object) -> list[object]:
    """Return value if it is a list, else an empty list."""
    return cast(list[object], value) if isinstance(value, list) else []


def read_notebook_cells(path: str) -> dict[str, str]:
    """Return the sources of the code cells of a Jupyter notebook.

    Keys are `<path> (cell <n>)`, counting all cells from 1. Returns an empty
    dict, with a warning, if the file cannot be read as a notebook.
    """
    try:
        with open(path, encoding="utf-8-sig") as f:
            notebook = cast(object, json.load(f))
    except ValueError as e:
        logger.warning(f"Cannot read notebook {path}: {e}")
        return {}
    if not is_dict_of_objects(notebook):
        logger.warning(f"Cannot read notebook {path}: not a JSON object")
        return {}

    # nbformat 3 nests cells in worksheets
    worksheets = [
        ws for ws in as_list(notebook.get("worksheets")) if is_dict_of_objects(ws)
    ]
    cells = as_list(notebook.get("cells")) + [
        cell for ws in worksheets for cell in as_list(ws.get("cells"))
    ]

    sources: dict[str, str] = {}
    for number, cell in enumerate(cells, start=1):
        if not is_dict_of_objects(cell) or cell.get("cell_type") != "code":
            continue
        # nbformat 3 keeps code in `input`
        source = cell.get("source", cell.get("input"))
        if not isinstance(source, str):  # a list of lines
            source = "".join(line for line in as_list(source) if isinstance(line, str))
        sources[f"{path} (cell {number})"] = source
    return sources


def is_cell_magic(source: str) -> bool:
    """Return whether a notebook cell starts with a cell magic, like `%%bash`."""
    first_line = source.replace("\r", "\n").split("\n", 1)[0]
    return first_line.lstrip().startswith("%%")


def cell_as_python(source: str) -> str:
    """Return the source of a notebook cell as Python.

    The cell is dedented, as IPython does. Lines of IPython syntax become `pass`
    statements, and their `\\` continuation lines comments.
    """
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if is_cell_magic(source):
        lines[0] = ""  # the rest of the cell is its body
    lines = textwrap.dedent("\n".join(lines)).split("\n")

    continued = False
    for i, line in enumerate(lines):
        if continued:
            lines[i] = f"# {line}"
        elif IPYTHON_LINE.match(line):
            code = line.lstrip()
            lines[i] = f"{line[: len(line) - len(code)]}pass  # {code}"
        else:
            continue
        continued = line.endswith("\\")
    return "\n".join(lines)


def get_local_module_names(root: Path) -> set[str]:
    """Return the names of the top-level modules and regular packages in root.

    They come first on sys.path, so they shadow installed ones. A directory
    without __init__.py does not: a regular package found later wins.
    """
    modules = {p.stem for p in root.glob("*.py") if p.is_file()}
    packages = {p.parent.name for p in root.glob("*/__init__.py") if p.is_file()}
    return modules | packages


def parse_code(
    paths: list[str], django_settings: str | Path | None = None
) -> ParsedCode:
    """Parse the source code and the Django settings file for imports.

    See parse_file and parse_django_settings.
    """
    resolved_paths: list[Path] = []
    parsed = ParsedCode()

    for path in paths:
        if Path(path).is_dir():
            for pattern in ("**/*.py", "**/*.pyi", "**/*.ipynb"):
                resolved_paths.extend(
                    sorted(p for p in Path(path).glob(pattern) if p.is_file())
                )
        else:
            resolved_paths.append(Path(path).resolve())

    for resolved_path in resolved_paths:
        logger.debug(f"Parsing {resolved_path}")
        parsed.extend(parse_file(path=str(resolved_path)))
    if django_settings:
        parsed.extend(parse_django_settings(django_settings))

    parsed.imports = list(dict.fromkeys(parsed.imports))

    logger.debug("Imports found in code:")
    for imp in parsed.imports:
        logger.debug(f"- {imp}")

    return parsed


def get_marked_deps_which_are_not_installed(
    marked_deps: list[str], dist_infos: dict[str, list[tuple[DepName, Path]]]
) -> list[str]:
    """Return dependencies declared with a marker, installed in none of the venvs.

    Their marker likely doesn't hold, and their import names are unknown.
    """
    if not marked_deps:
        return []
    installed = {name for infos in dist_infos.values() for name, _ in infos}
    not_installed = [d for d in marked_deps if DepName(d) not in installed]
    for dep in not_installed:
        logger.info(f"Skipping {dep}: declared with a marker, not installed")
    return not_installed


def get_excluded_deps_which_are_not_installed(
    excluded_deps: list[DepName],
    dist_infos: dict[str, list[tuple[DepName, Path]]],
    *,
    warn: bool = True,
) -> list[str]:
    if not excluded_deps:
        return []

    venvs = list(dist_infos)
    installed_per_venv = [{name for name, _ in infos} for infos in dist_infos.values()]
    # name as given -> venvs lacking it
    lacking_venvs: dict[str, list[str]] = {}
    for excluded_dep in excluded_deps:
        lacking = [
            venv
            for venv, installed in zip(venvs, installed_per_venv, strict=True)
            if excluded_dep not in installed
        ]
        if lacking:
            lacking_venvs[excluded_dep.given] = lacking

    if lacking_venvs:
        log = logger.warning if warn else logger.debug
        if len(venvs) == 1:
            log(
                f"Excluded dependencies not found in virtual environment '{venvs[0]}': "
                + ", ".join(lacking_venvs)
            )
        else:
            log(
                "Excluded dependencies not found in virtual environment:"
                + "".join(
                    f"\n  {name} ({', '.join(lacking)})"
                    for name, lacking in lacking_venvs.items()
                )
            )
    return list(lacking_venvs)


def _resolve_expression(node: ast.expr, variables: dict[str, list[str]]) -> list[str]:
    """Resolve an AST expression to a list of module names.

    Handles string constants, lists, tuples, variable references, and
    binary addition operations.

    The recursion is structural on the AST of binary operations, which is
    guaranteed to terminate as it only descends into the expression tree.

    Variable lookups use the pre-populated `variables` dict, which prevents
    infinite loops for circular references (e.g., `A = B; B = A`), as the
    variable's value is returned directly instead of re-triggering resolution.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value.split(".")[0]]

    if isinstance(node, (ast.List, ast.Tuple)):
        result: list[str] = []
        for element in node.elts:
            result.extend(_resolve_expression(element, variables))
        return result

    if isinstance(node, ast.Name) and node.id in variables:
        return variables[node.id]

    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _resolve_expression(node.left, variables)
        right = _resolve_expression(node.right, variables)
        return left + right

    return []


_DJANGO_TARGET_NAMES = ("INSTALLED_APPS", "MIDDLEWARE")


class DjangoSettingsVisitor(ast.NodeVisitor):
    """Single-pass visitor to collect assignments and resolve INSTALLED_APPS/MIDDLEWARE.

    Collects all assignments in one pass, then resolves INSTALLED_APPS/MIDDLEWARE
    references after the traversal. This allows resolving forward references where
    INSTALLED_APPS uses a variable defined later in the file.
    """

    def __init__(self) -> None:
        self.variable_assignments: dict[str, list[str]] = {}
        self.target_nodes: list[ast.expr] = []
        self.variable_mutations: list[tuple[str, ast.expr]] = []

    def _is_target_setting(self, name: str) -> bool:
        """Check if a variable name is a Django setting we're tracking."""
        return name in _DJANGO_TARGET_NAMES

    @override
    def visit_Assign(self, node: ast.Assign) -> None:
        """Collect all assignments - both variables and INSTALLED_APPS/MIDDLEWARE."""
        # Track literal list/tuple assignments to variables
        if isinstance(node.value, (ast.List, ast.Tuple)):
            modules = _resolve_expression(node.value, {})
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.variable_assignments[target.id] = modules

        # Track INSTALLED_APPS/MIDDLEWARE assignments for later resolution
        for target in node.targets:
            if (
                isinstance(target, ast.Name)
                and self._is_target_setting(target.id)
                and isinstance(node.value, (ast.List, ast.Tuple, ast.BinOp, ast.Name))
            ):
                self.target_nodes.append(node.value)

    @override
    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Collect augmented assignments (+=) to target settings and variables."""
        if isinstance(node.target, ast.Name):
            if self._is_target_setting(node.target.id):
                self.target_nodes.append(node.value)
            else:
                # Track mutations to regular variables for later resolution
                self.variable_mutations.append((node.target.id, node.value))

    @override
    def visit_Expr(self, node: ast.Expr) -> None:
        """Collect .append/.extend calls to INSTALLED_APPS/MIDDLEWARE and variables."""
        if isinstance(node.value, ast.Call):
            call = node.value
            if (
                isinstance(call.func, ast.Attribute)
                and isinstance(call.func.value, ast.Name)
                and call.func.attr in ("append", "extend")
            ):
                if self._is_target_setting(call.func.value.id):
                    self.target_nodes.extend(call.args)
                else:
                    # Track mutations to regular variables for later resolution
                    for arg in call.args:
                        self.variable_mutations.append((call.func.value.id, arg))

    def resolve_modules(self) -> set[str]:
        """Resolve all collected INSTALLED_APPS/MIDDLEWARE references.

        Applies mutations (augmented assignments and method calls) to variables
        before resolving target nodes, enabling proper handling of patterns like:
            APPS = ['a']
            APPS += ['b']
            INSTALLED_APPS = APPS
        """
        # Apply mutations to variable assignments
        for var_name, mutation_node in self.variable_mutations:
            if var_name in self.variable_assignments:
                additional = _resolve_expression(
                    mutation_node, self.variable_assignments
                )
                self.variable_assignments[var_name].extend(additional)

        return {
            module
            for node in self.target_nodes
            for module in _resolve_expression(node, self.variable_assignments)
        }


def parse_django_settings(settings_file: str | Path) -> ParsedCode:
    """Parse a Django settings file and extract modules from INSTALLED_APPS.

    A file that cannot be parsed is skipped with a warning, and listed as
    unparsable.
    """
    settings_path = Path(settings_file)
    if not settings_path.is_file():
        logger.warning(f"Django settings file not found: {settings_path}")
        return ParsedCode()

    logger.debug(f"Parsing Django settings file: {settings_path}")
    content = settings_path.read_text(encoding="utf-8-sig")
    try:
        tree = ast.parse(content, filename=str(settings_path))
    except SyntaxError as e:
        logger.warning(f"Syntax error, cannot AST-parse {settings_path}: {e}")
        return ParsedCode(
            unparsable=[UnparsableSource(str(settings_path), e.msg, e.lineno)]
        )

    visitor = DjangoSettingsVisitor()
    visitor.visit(tree)
    found_modules = visitor.resolve_modules()

    if not found_modules:
        if visitor.target_nodes:
            logger.info(
                f"Found INSTALLED_APPS/MIDDLEWARE in {settings_path} but empty."
            )
        else:
            logger.warning(
                f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_path}."
            )
    else:
        module_count = len(found_modules)
        logger.info(f"Found {module_count} Django modules in {settings_path}.")

    return ParsedCode(imports=[ImportInfo.from_module_name(m) for m in found_modules])
