import ntpath
import os
import posixpath
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from creosote.models import DependencyInfo, DepName, ImportInfo

# Define the PEP 440 compliant version pattern (non-capturing)
# https://packaging.python.org/en/latest/specifications/version-specifiers/
VERSION_PATTERN_STR = (
    r"v?(?:(?:[0-9]+!)?"  # epoch
    r"(?:[0-9]+(?:\.[0-9]+)*)"  # release
    r"(?:(?:[-_\.]?(?:a|b|c|rc|alpha|beta|pre|preview)[-_\.]?(?:[0-9]+)?))?"  # pre
    r"(?:(?:-(?:[0-9]+))|(?:[-_\.]?(?:post|rev|r)[-_\.]?(?:[0-9]+)?))?"  # post
    r"(?:(?:[-_\.]?(?:dev)[-_\.]?(?:[0-9]+)?))?)"  # dev
    r"(?:\+[a-z0-9]+(?:[-_\.][a-z0-9]+)*)?"  # local
)

# Capture package names before PEP 440 compliant versions.
# Package name allows letters, numbers, underscore, dot, hyphen.
# Version part uses the non-capturing pattern defined above.
# re.IGNORECASE handles version specifier case (e.g., rc vs RC).
DIST_INFO_PATTERN = re.compile(
    rf"([\w\.-]+)-(?:{VERSION_PATTERN_STR})\.dist-info", re.IGNORECASE
)

# sys.stdlib_module_names leaves out the test suite package
STDLIB_MODULE_NAMES = sys.stdlib_module_names | {"test"}


# Major and minor version, as in "3.14.10" or "3.12.1.final.0"
PYTHON_VERSION_PATTERN = re.compile(r"(\d+)\.(\d+)")
# The venv's lib folder, as in "python3.14" or "python3.14t"
LIB_PYTHON_PATTERN = re.compile(r"python(\d+)\.(\d+)t?")


def get_venv_python_version(venv: str) -> tuple[int, int] | None:
    """Return the major and minor version of the venv's Python, or None if unknown.

    Reads `version_info` or `version` in pyvenv.cfg, else the name of the
    `lib/pythonX.Y` folder.
    """
    try:
        cfg = Path(venv, "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        cfg = ""
    for line in cfg.splitlines():
        key, sep, value = line.partition("=")
        if (
            sep
            and key.strip() in {"version_info", "version"}
            and (match := PYTHON_VERSION_PATTERN.match(value.strip()))
        ):
            return int(match[1]), int(match[2])
    versions = [
        (int(match[1]), int(match[2]))
        for lib in Path(venv, "lib").glob("python*")
        if (match := LIB_PYTHON_PATTERN.fullmatch(lib.name))
    ]
    return max(versions, default=None)


def find_dist_infos(venv: str) -> list[tuple[DepName, Path]]:
    """Return the dependency name and path of each dist-info folder in the venv.

    Note:
        The folder name may contain case sensitive variations of the
        dependency name, like e.g. GitPython for gitpython.
    """
    logger.debug(f"Gathering all *.dist-info folders in venv {venv}...")
    dist_infos: list[tuple[DepName, Path]] = []
    for root, dirnames, _ in os.walk(Path(venv)):
        dist_info_dirnames = [d for d in dirnames if d.endswith(".dist-info")]
        # site-packages: dist-info folders below it are vendored
        if dist_info_dirnames:
            dirnames.clear()
        for dirname in dist_info_dirnames:
            dirpath = Path(root, dirname)
            logger.debug(f"Found {dirpath}")
            if match := DIST_INFO_PATTERN.fullmatch(dirname):
                dist_infos.append((DepName(match.group(1)), dirpath))
    return sorted(dist_infos, key=lambda dist_info: dist_info[1])


class DepsResolver:
    def __init__(
        self,
        imports: list[ImportInfo],
        dependency_names: list[str],
        dist_infos: list[tuple[DepName, Path]],
    ):
        # full import path -> imports with exactly that path / starting with it
        self.imports_by_path: defaultdict[tuple[str, ...], list[ImportInfo]] = (
            defaultdict(list)
        )
        self.imports_by_prefix: defaultdict[tuple[str, ...], list[ImportInfo]] = (
            defaultdict(list)
        )
        for imp in imports:
            # from x import * imports x
            full = imp.module if imp.name == ("*",) else imp.module + imp.name
            self.imports_by_path[full].append(imp)
            for i in range(1, len(full) + 1):
                self.imports_by_prefix[full[:i]].append(imp)
        self.dependencies: list[DependencyInfo] = [
            DependencyInfo(name=DepName(dep)) for dep in dependency_names
        ]
        # dependency name from the dist-info folder -> dist-info folders
        self.dist_info_dirs: defaultdict[DepName, list[Path]] = defaultdict(list)
        for name, dirpath in dist_infos:
            self.dist_info_dirs[name].append(dirpath)
        self.unused_deps: list[DependencyInfo] = []

    def map_dep_to_import_via_top_level_txt_file(
        self, dep_info: DependencyInfo
    ) -> bool:
        """Map dependency to import via top_level.txt file.

        Return True if import name was found in the top_level.txt,
        otherwise return False.
        """

        for dirpath in self.dist_info_dirs.get(dep_info.name, []):
            if (top_level_filepath := dirpath / "top_level.txt").is_file():
                with open(
                    top_level_filepath, encoding="utf-8", errors="replace"
                ) as infile:
                    lines = infile.readlines()
                dep_info.top_level_import_names = [
                    line.strip() for line in lines if line.strip()
                ]
                import_names = ", ".join(dep_info.top_level_import_names)
                logger.debug(
                    f"[{dep_info.name.given}] found import name(s) "
                    + f"via top_level.txt: {import_names} ⭐️"
                )
                return True
        logger.debug(
            f"[{dep_info.name.given}] did not find dep in a top_level.txt file"
        )
        return False

    def map_dep_to_import_via_record_file(self, dep_info: DependencyInfo) -> bool:
        for dirpath in self.dist_info_dirs.get(dep_info.name, []):
            if (record_filepath := dirpath / "RECORD").is_file():
                with open(
                    record_filepath, encoding="utf-8", errors="replace"
                ) as infile:
                    lines = infile.readlines()

                import_names_found = self.import_names_from_record_lines(
                    lines,
                    pth_dirs=self.pth_dirs_from_record_lines(lines, dirpath.parent),
                )
                if import_names_found:
                    dep_info.record_import_names = import_names_found

                    import_names = ",".join(dep_info.record_import_names)
                    logger.debug(
                        f"[{dep_info.name.given}] found import name "
                        + f"via RECORD: {import_names} ⭐️"
                    )
                    return True

        logger.debug(f"[{dep_info.name.given}] did not find dep in a RECORD file")
        return False

    @staticmethod
    def pth_dirs_from_record_lines(lines: list[str], site_packages: Path) -> list[str]:
        """Return the sys.path dirs added by .pth files listed in a RECORD file.

        Dirs are relative to site-packages, normalized and /-separated.
        Like site.py, hidden .pth files and comment and import lines are
        skipped. Dirs outside site-packages (absolute, rooted, with a drive
        or ..) are skipped too, as RECORD files never live under them.
        """
        pth_dirs: list[str] = []
        for line in lines:
            filename = line.split(",")[0]
            if (
                not filename.endswith(".pth")
                or filename.startswith(".")
                or "/" in filename.replace("\\", "/")
                or not (pth_filepath := site_packages / filename).is_file()
            ):
                continue
            with open(pth_filepath, encoding="utf-8", errors="replace") as infile:
                for pth_line in infile:
                    pth_entry = pth_line.strip()
                    if (
                        not pth_entry
                        or pth_entry.startswith(("#", "import ", "import\t"))
                        or ntpath.splitdrive(pth_entry)[0]
                    ):
                        continue
                    pth_dir = posixpath.normpath(pth_entry.replace("\\", "/"))
                    if pth_dir not in (".", "..") and not pth_dir.startswith(
                        ("/", "../")
                    ):
                        pth_dirs.append(pth_dir)
        return pth_dirs

    @staticmethod
    def import_names_from_record_lines(
        lines: list[str], pth_dirs: Sequence[str] = ()
    ) -> list[str]:
        """Return the topmost regular packages and modules listed in a RECORD file.

        Directories without an __init__ module are treated as PEP 420
        namespace packages, so e.g. google/cloud/storage/__init__.py
        yields "google.cloud.storage" rather than "google". Modules
        directly inside a namespace package yield their own path, e.g.
        opentelemetry/propagators/textmap.py yields
        "opentelemetry.propagators.textmap". Top-level modules, e.g.
        six.py, yield their own name. Files under dirs that a .pth file
        adds to sys.path are named relative to the deepest such dir, e.g.
        win32/lib/pywintypes.py yields "pywintypes" for pth_dirs "win32"
        and "win32/lib".
        """
        # deepest first; RECORD and .pth casing can differ, e.g. Pythonwin
        sys_path_dirs = sorted(
            (tuple(d.casefold().split("/")) for d in pth_dirs), key=len, reverse=True
        )
        modules: list[tuple[tuple[str, ...], str]] = []
        for line in lines:
            *path_dirs, filename = line.split(",")[0].replace("\\", "/").split("/")
            if sys_path_dirs:
                folded_dirs = tuple(d.casefold() for d in path_dirs)
                if sys_path_dir := next(
                    (d for d in sys_path_dirs if folded_dirs[: len(d)] == d), None
                ):
                    path_dirs = path_dirs[len(sys_path_dir) :]
            # extension modules carry ABI tags, e.g. foo.cpython-312-x86_64-linux-gnu.so
            stem = filename[:-3] if filename.endswith(".py") else filename.split(".")[0]
            if (
                (
                    path_dirs
                    or (
                        stem != "__init__"
                        # setuptools editable, e.g. __editable___foo_1_0_finder.py
                        and not stem.startswith("__editable__")
                    )
                )
                and all(d.isidentifier() for d in path_dirs)
                and filename.endswith((".py", ".so", ".pyd"))
                and stem.isidentifier()
            ):
                modules.append((tuple(path_dirs), stem))
        init_dirs = {dirs for dirs, stem in modules if stem == "__init__"}
        import_names_found: dict[str, None] = {}
        for dirs, stem in modules:
            parts = dirs if stem == "__init__" else (*dirs, stem)
            topmost = next(
                (parts[:i] for i in range(1, len(parts)) if parts[:i] in init_dirs),
                parts,
            )
            import_names_found[".".join(topmost)] = None
        return list(import_names_found)

    def populate_dependency_info(self) -> None:
        """Populate DependencyInfo object with import naming info.

        There are three strategies from where the import name can be
        found, tried in this order:
            1. From the RECORD file in the venv.
            2. In the top_level.txt file in the venv, when RECORD yields
               no import name, e.g. for setuptools editable installs.
            3. Guess the import name from the dep name.

        Later, these gathered import names will be compared against the
        imports found in the source code by the AST parser.
        """
        logger.debug("Attempting to find import names...")

        for dep_info in self.dependencies:
            if self.map_dep_to_import_via_record_file(dep_info):
                continue
            if self.map_dep_to_import_via_top_level_txt_file(dep_info):
                continue
            logger.debug(
                f"[{dep_info.name.given}] relying on import name "
                + f"guess: {dep_info.name.import_name} 🤞"
            )

    def associate_dep_with_import(
        self, dep_info: DependencyInfo, import_name: str
    ) -> None:
        parts = tuple(import_name.split("."))
        # imports at or below import_name, e.g. google.cloud.storage.Client
        dep_info.associated_imports.extend(self.imports_by_prefix.get(parts, ()))
        # imports of a parent namespace, e.g. google.cloud
        for i in range(1, len(parts)):
            dep_info.associated_imports.extend(self.imports_by_path.get(parts[:i], ()))

    def resolve(self) -> None:
        """Associate dependency name with import (module) name.

        The AST has found imports from the source code. This function
        will now attempt to associate these imports with the
        DependencyInfo data, gathered from the venv's RECORD or
        top_level.txt, and a best-guess.
        """
        for dep_info in self.dependencies:
            record_names = dep_info.record_import_names or []
            import_names = list(record_names or dep_info.top_level_import_names or [])
            # a stdlib name next to others is stray, e.g. a test package:
            # Python imports the stdlib module first
            own_names = [
                n for n in import_names if n.split(".")[0] not in STDLIB_MODULE_NAMES
            ]
            if own_names:
                import_names = own_names
            # this is really just guessing, but it's better than nothing
            guess = dep_info.name.import_name
            # skip a guess that only names the namespace of a RECORD name,
            # e.g. "google" next to "google.cloud.storage"
            if not any(r.startswith(f"{guess}.") for r in record_names):
                import_names.append(guess)
            for import_name in dict.fromkeys(import_names):
                self.associate_dep_with_import(dep_info, import_name)

    def get_unused_dependencies(self) -> None:
        self.unused_deps = [
            dep_info
            for dep_info in self.dependencies
            if not dep_info.associated_imports
        ]

    def resolve_unused_dependency_names(self) -> list[str]:
        self.populate_dependency_info()
        self.resolve()
        self.get_unused_dependencies()

        logger.debug(
            "Dependencies with populated 'associated_import' attribute are used in "
            + "code. End result of resolve:"
        )
        for dep_info in self.dependencies:
            logger.debug(f"- {dep_info}")

        unused_dependency_names = sorted(
            [dep_info.name.given for dep_info in self.unused_deps]
        )

        return unused_dependency_names
