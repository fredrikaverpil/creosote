import sys
from collections import defaultdict
from pathlib import Path

from loguru import logger

from creosote.models import DependencyInfo, DepName, ImportInfo
from creosote.venv import import_names_from_record_lines, pth_dirs_from_record_lines

# sys.stdlib_module_names leaves out the test suite package
STDLIB_MODULE_NAMES = sys.stdlib_module_names | {"test"}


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

                import_names_found = import_names_from_record_lines(
                    lines,
                    pth_dirs=pth_dirs_from_record_lines(lines, dirpath.parent),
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
