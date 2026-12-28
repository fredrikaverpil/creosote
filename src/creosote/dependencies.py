import tomllib
from collections.abc import Mapping
from typing import Literal, TypeGuard, assert_never, cast

from loguru import logger
from packaging.dependency_groups import CyclicDependencyGroup, DependencyGroupResolver
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from pip_requirements_parser import (  # pyright: ignore[reportMissingTypeStubs]
    RequirementsFile,
)

from creosote.guards import is_dict_of_objects
from creosote.models import DepName

GroupName = str
PackageName = str
PEP621Type1 = list[PackageName]
PEP621Type2 = dict[GroupName, list[PackageName]]
PEP621Types = PEP621Type1 | PEP621Type2
# {"include-group": <group name>}
PEP735Include = dict[str, GroupName]
PEP735Type1 = dict[GroupName, list[PackageName]]
PEP735Type2 = dict[GroupName, list[PEP735Include | str]]
PEP735Type3 = list[PEP735Include | str]
PEP735Types = PEP735Type1 | PEP735Type2 | PEP735Type3
# Keys Creosote reads: POETRY_MARKER_KEYS; all keys:
# https://github.com/python-poetry/poetry-core/blob/main/src/poetry/core/json/schemas/poetry-schema.json
PoetryTable = dict[str, object]
PoetryType1 = dict[PackageName, str]
PoetryType2 = dict[PackageName, PoetryTable]
PoetryType3 = dict[PackageName, str | PoetryTable]
PoetryType4 = dict[PackageName, list[str | PoetryTable]]
PoetryTypes = PoetryType1 | PoetryType2 | PoetryType3 | PoetryType4
# Keys Creosote reads: PIPFILE_MARKER_KEYS; all keys:
# https://pipenv.pypa.io/en/latest/specifiers.html
PipfileTable = dict[str, object]
PipfileType1 = dict[PackageName, str]
PipfileType2 = dict[PackageName, PipfileTable]
PipfileType3 = dict[PackageName, str | PipfileTable]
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


TomlFormat = Literal["PEP-621", "PDM", "PEP-735", "Poetry", "pipenv/Pipfile"]

# supported TOML section prefixes
TOML_SECTIONS: dict[str, TomlFormat] = {
    "project.": "PEP-621",
    "tool.pdm": "PDM",
    "dependency-groups": "PEP-735",
    "tool.poetry": "Poetry",
    "packages": "pipenv/Pipfile",
    "dev-packages": "pipenv/Pipfile",
}


def find_toml_format(section: str) -> TomlFormat | None:
    return next(
        (f for prefix, f in TOML_SECTIONS.items() if section.startswith(prefix)), None
    )


def is_toml_deps_file(deps_file: str) -> bool:
    return deps_file.endswith((".toml", "Pipfile"))


def is_requirements_deps_file(deps_file: str) -> bool:
    return deps_file.endswith((".txt", ".in"))


def is_supported_section(section: str) -> bool:
    return find_toml_format(section) is not None


# errors in a group's includes, which make the group unusable
DEPENDENCY_GROUP_INCLUDE_ERRORS = (LookupError, CyclicDependencyGroup)


def find_dependency_group_error(deps_file: str, section: str) -> str | None:
    """Return why the includes of a dependency-groups.<name> section don't resolve.

    Only the named group and the groups it includes are checked. In a
    project with [tool.poetry.group], the groups are Poetry's to check.
    """
    group = section.removeprefix("dependency-groups.")
    if group == section:
        return None
    with open(deps_file, "rb") as infile:
        contents = tomllib.load(infile)
    if get_groups(contents, "tool.poetry.group"):
        return None
    groups = contents.get("dependency-groups")
    if not is_dict_of_objects(groups) or group not in groups:
        return None
    try:
        _ = DependencyGroupResolver(cast(PEP735Type2, groups)).resolve(group)
    except ExceptionGroup as e:
        if errors := e.subgroup(DEPENDENCY_GROUP_INCLUDE_ERRORS):
            return f"invalid include in {section}: {errors.exceptions[0]}"
    return None


def get_groups(contents: dict[str, object], dotted_key: str) -> dict[str, object]:
    """Return the groups in the table at a dotted key, by normalized name."""
    try:
        table = get_dotted(contents, dotted_key)
    except KeyError:
        return {}
    if not is_dict_of_objects(table):
        return {}
    return {canonicalize_name(name): value for name, value in table.items()}


def find_poetry_groups(
    contents: dict[str, object], section: str
) -> list[GroupName] | None:
    """Return the Poetry groups a section names, or None if it names none.

    tool.poetry.group names every group, tool.poetry.group.<name> one. In
    a project with [tool.poetry.group], dependency-groups and
    dependency-groups.<name> name Poetry groups too.
    """
    tables = ["tool.poetry.group"]
    if get_groups(contents, "tool.poetry.group"):
        tables.append("dependency-groups")
    for table in tables:
        if section == table:
            return list(get_groups(contents, table))
        group = section.removeprefix(f"{table}.")
        if group != section and "." not in group:
            return [group]
    return None


def split_poetry_group(group: object) -> tuple[list[object], list[GroupName]]:
    """Return the dependencies table of a Poetry group and the groups it includes."""
    if not is_dict_of_objects(group):
        return [], []
    tables = [group["dependencies"]] if "dependencies" in group else []
    include_groups = group.get("include-groups", [])
    if not isinstance(include_groups, list):
        return tables, []
    includes = [i for i in cast(list[object], include_groups) if isinstance(i, str)]
    return tables, includes


def get_pep735_entries(group: object) -> list[str | PEP735Include]:
    """Return the dependency strings and includes of a PEP 735 group, in order.

    Other entries, and a group that is not a list, are skipped.
    """
    if not isinstance(group, list):
        return []
    entries: list[str | PEP735Include] = []
    for item in cast(list[object], group):
        if isinstance(item, str):
            entries.append(item)
        elif (
            is_dict_of_objects(item)
            and item.keys() == {"include-group"}
            and isinstance(item["include-group"], str)
        ):
            entries.append(cast(PEP735Include, item))
    return entries


def split_pep735_group(group: object) -> tuple[list[str], list[GroupName]]:
    """Return the dependency strings of a PEP 735 group and the groups it includes."""
    entries = get_pep735_entries(group)
    dep_strings = [e for e in entries if isinstance(e, str)]
    includes = [e["include-group"] for e in entries if not isinstance(e, str)]
    return dep_strings, includes


def resolve_poetry_groups(
    contents: dict[str, object], groups: list[GroupName]
) -> tuple[list[object], list[str]]:
    """Return the dependency tables and strings of Poetry groups and their includes.

    As in Poetry, a group is its [tool.poetry.group] table and its
    [dependency-groups] entry, and either may include groups. Each group
    is read once; a missing group is skipped.
    """
    poetry_groups = get_groups(contents, "tool.poetry.group")
    pep735_groups = get_groups(contents, "dependency-groups")
    tables: list[object] = []
    dep_strings: list[str] = []
    visited: set[str] = set()

    def walk(name: str) -> None:
        name = canonicalize_name(name)
        if name in visited:
            return
        visited.add(name)
        group_tables, poetry_includes = split_poetry_group(poetry_groups.get(name))
        group_dep_strings, pep735_includes = split_pep735_group(pep735_groups.get(name))
        tables.extend(group_tables)
        dep_strings.extend(group_dep_strings)
        for include in [*poetry_includes, *pep735_includes]:
            walk(include)

    for group in groups:
        walk(group)
    return tables, dep_strings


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
        if name in visited:
            return []
        visited.add(name)
        dep_strings: list[str] = []
        for entry in get_pep735_entries(groups.get(name)):
            if isinstance(entry, str):
                dep_strings.append(entry)
            else:
                dep_strings.extend(walk(entry["include-group"]))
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
        """Read names of dependencies declared only with an environment marker.

        An environment marker is a condition on the environment a dependency
        is installed in, after the `;` of a PEP 508 dependency specifier:
        e.g. `pywin32; sys_platform == 'win32'` is installed on Windows only.
        Poetry and Pipfile tables state it with keys instead, e.g.
        `pywin32 = { version = "*", platform = "win32" }` (see
        POETRY_MARKER_KEYS and PIPFILE_MARKER_KEYS). A dependency declared
        more than once is marked only if every declaration has a marker.

        https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers
        """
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

    def get_deps_from_poetry_groups(
        self, contents: dict[str, object], groups: list[GroupName]
    ) -> list[PackageName]:
        """Get dependency names from Poetry groups and the groups they include."""
        tables, dep_strings = resolve_poetry_groups(contents, groups)
        dep_names: list[PackageName] = []
        for table in tables:
            dep_names.extend(
                self.get_deps_from_toml_section_keys(
                    cast(PoetryTypes, table), POETRY_MARKER_KEYS
                )
            )
        return dep_names + self.get_deps_from_dep_strings(dep_strings)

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
        spec: str | PoetryTable | PipfileTable | list[str | PoetryTable],
        marker_keys: frozenset[str],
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

            section_dep_names = self.read_toml_section(
                contents, section, section_contents
            )

            if not section_dep_names:
                logger.warning(f"No dependencies found in section {section}")
            else:
                dep_names.extend(section_dep_names)

        return sorted(dep_names)

    def read_toml_section(
        self,
        contents: dict[str, object],
        section: str,
        section_contents: AllSupportedTypes,
    ) -> list[PackageName]:
        """Read dependency names from a section of a toml spec file."""
        toml_format = find_toml_format(section)
        if toml_format is None:
            raise TypeError("Unsupported dependency format.")
        logger.debug(f"Detected {toml_format} toml section in {self.deps_file}")
        match toml_format:
            case "PEP-621" | "PDM":
                section_dep_names = self.get_deps_from_pep621_toml(
                    cast(PEP621Types, section_contents)
                )
            case "PEP-735" | "Poetry" if (
                groups := find_poetry_groups(contents, section)
            ) is not None:
                section_dep_names = self.get_deps_from_poetry_groups(contents, groups)
            case "PEP-735" if section.startswith("dependency-groups."):
                section_dep_names = self.get_deps_from_pep735_group(
                    cast(PEP735Type2, contents["dependency-groups"]),
                    section.removeprefix("dependency-groups."),
                )
            case "PEP-735":
                section_dep_names = self.get_deps_from_pep735_toml(
                    cast(PEP735Types, section_contents)
                )
            case "Poetry":
                section_dep_names = self.get_deps_from_toml_section_keys(
                    cast(PoetryTypes, section_contents), POETRY_MARKER_KEYS
                )
            case "pipenv/Pipfile":
                section_dep_names = self.get_deps_from_toml_section_keys(
                    cast(PipfileTypes, section_contents), PIPFILE_MARKER_KEYS
                )
            case _:
                assert_never(toml_format)
        return section_dep_names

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
