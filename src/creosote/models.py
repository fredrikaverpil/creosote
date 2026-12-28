import dataclasses
from typing import Self

from packaging.utils import canonicalize_name
from typing_extensions import override


@dataclasses.dataclass(frozen=True, slots=True)
class ImportInfo:
    module: tuple[str, ...]
    name: tuple[str, ...]
    alias: str | None = None

    @classmethod
    def from_module_name(cls, module_name: str) -> Self:
        """Create ImportInfo from a simple module name (e.g., for Django apps)."""
        return cls(module=(), name=(module_name,), alias=None)


@dataclasses.dataclass(frozen=True, slots=True)
class UnparsableSource:
    """A source that cannot be parsed: a file, a notebook cell or Django settings."""

    name: str
    error: str
    line: int | None


@dataclasses.dataclass(slots=True)
class ParsedCode:
    """The imports found in code, and the sources that cannot be parsed."""

    imports: list[ImportInfo] = dataclasses.field(default_factory=list)
    unparsable: list[UnparsableSource] = dataclasses.field(default_factory=list)

    def extend(self, other: "ParsedCode") -> None:
        self.imports.extend(other.imports)
        self.unparsable.extend(other.unparsable)


@dataclasses.dataclass(frozen=True, slots=True, eq=False)
class DepName:
    """A dependency name, e.g. from pyproject.toml, --exclude-dep or a dist-info folder.

    Equal to another when their normalized names are equal: lowercased, with
    runs of "-", "_" and "." as "-" (PEP 503), so "Typing_Extensions" equals
    "typing-extensions". https://peps.python.org/pep-0503/#normalized-names

    `normalized` comes from packaging.utils.canonicalize_name, computed
    once since every comparison and hash uses it. `import_name` is
    not a normalized form but a guess at the module name.
    """

    given: str  # as written; used in output
    normalized: str = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        normalized = canonicalize_name(self.given.strip())
        object.__setattr__(self, "normalized", normalized)

    @property
    def import_name(self) -> str:
        """Best guess of the import name: given, with "-" and "." as "_"."""
        return self.given.replace("-", "_").replace(".", "_").strip()

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DepName):
            return NotImplemented
        return self.normalized == other.normalized

    @override
    def __hash__(self) -> int:
        return hash(self.normalized)


@dataclasses.dataclass(frozen=True, slots=True)
class DeclaredDep:
    """A dependency declared in the dependencies specification file.

    It is marked if declared only with an environment marker: a condition on
    the environment a dependency is installed in, after the `;` of a PEP 508
    dependency specifier. E.g. `pywin32; sys_platform == 'win32'` is
    installed on Windows only. Poetry and Pipfile tables state it with keys
    instead, e.g. `pywin32 = { version = "*", platform = "win32" }`.

    https://packaging.python.org/en/latest/specifications/dependency-specifiers/#environment-markers
    """

    name: DepName
    marked: bool


@dataclasses.dataclass(slots=True)
class DependencyInfo:
    name: DepName  # as defined in the dependencies specification file
    top_level_import_names: list[str] | None = None
    record_import_names: list[str] | None = None
    associated_imports: list[ImportInfo] = dataclasses.field(default_factory=list)
