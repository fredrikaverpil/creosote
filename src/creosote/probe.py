"""Report which installed distributions the given imports come from.

Runs as a script in the Python of the venv being checked, so it only uses the
stdlib and syntax of Python 3.8. Reads import paths, e.g.
["google.cloud.storage"], as JSON on stdin and writes on stdout:

- "distributions": the names of all installed distributions.
- "environment": the values of the PEP 508 environment markers.
- "owners": the names of the distributions each import path comes from.

The import system itself finds the modules, but none of their code runs.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import json
import os
import pkgutil
import platform
import sys
from importlib.abc import Loader
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from urllib.request import url2pathname

if TYPE_CHECKING:
    from collections.abc import Sequence
    from importlib.machinery import ModuleSpec
    from types import ModuleType

    from _typeshed.importlib import MetaPathFinderProtocol


class NoExecLoader(Loader):
    """Leaves the module empty."""

    def create_module(self, spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        pass


class NoExecFinder:
    """Finds modules with the given finders, without running their code."""

    def __init__(self, finders: list[MetaPathFinderProtocol]) -> None:
        self.finders = finders

    def find_spec(
        self,
        name: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        for finder in self.finders:
            spec = finder.find_spec(name, path, target)
            if spec is None:
                continue
            if spec.loader is not None:
                spec.loader = NoExecLoader()
                if spec.submodule_search_locations:
                    # legacy namespace packages do this in their __init__.py
                    spec.submodule_search_locations = list(
                        pkgutil.extend_path(spec.submodule_search_locations, name)
                    )
            return spec
        return None


class Owners:
    """Tells which distributions own a file."""

    def __init__(self) -> None:
        self.by_file: dict[str, set[str]] = {}
        self.by_editable_root: dict[str, str] = {}
        self.names: set[str] = set()
        for dist in importlib.metadata.distributions():
            name = get_name(dist)
            if name is None:
                continue
            self.names.add(name)
            for file in dist.files or ():
                path = normalize(str(dist.locate_file(file)))
                self.by_file.setdefault(path, set()).add(name)
            # PEP 610
            direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
            if direct_url.get("dir_info", {}).get("editable"):
                root = url2pathname(urlsplit(direct_url["url"]).path)
                self.by_editable_root[normalize(root)] = name

    def of_file(self, path: str) -> set[str]:
        path = normalize(path)
        if path in self.by_file:
            return self.by_file[path]
        roots = [r for r in self.by_editable_root if is_under(path, r)]
        return {self.by_editable_root[max(roots, key=len)]} if roots else set()

    def in_directory(self, path: str) -> set[str]:
        path = normalize(path)
        return {
            name
            for file, names in self.by_file.items()
            if is_under(file, path)
            for name in names
        }

    def of_import(self, import_path: str) -> set[str]:
        """Return the owners of each module along the import path.

        The path may go on past a module, e.g. to a class. Ending at a
        namespace package, it comes from every distribution with files in it.
        """
        with contextlib.suppress(ImportError):
            importlib.import_module(import_path)
        names: set[str] = set()
        parts = import_path.split(".")
        for i in range(1, len(parts) + 1):
            module = sys.modules.get(".".join(parts[:i]))
            spec = getattr(module, "__spec__", None)
            if spec is None:
                continue
            if spec.origin and os.path.isfile(spec.origin):
                names |= self.of_file(spec.origin)
            elif i == len(parts):
                for directory in spec.submodule_search_locations or ():
                    names |= self.in_directory(directory)
        return names


def get_name(dist: importlib.metadata.Distribution) -> str | None:
    try:
        metadata = dist.metadata
    except FileNotFoundError:  # no METADATA, Python 3.15+
        return None
    # typeshed: no get()
    return metadata["Name"] if "Name" in metadata else None  # noqa: SIM401


def normalize(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def is_under(path: str, directory: str) -> bool:
    return path.startswith(directory + os.sep)


def get_environment() -> dict[str, str]:
    """Return the values of the PEP 508 environment markers."""
    version = sys.implementation.version
    implementation_version = f"{version.major}.{version.minor}.{version.micro}"
    if version.releaselevel != "final":
        implementation_version += f"{version.releaselevel[0]}{version.serial}"
    return {
        "implementation_name": sys.implementation.name,
        "implementation_version": implementation_version,
        "os_name": os.name,
        "platform_machine": platform.machine(),
        "platform_python_implementation": platform.python_implementation(),
        "platform_release": platform.release(),
        "platform_system": platform.system(),
        "platform_version": platform.version(),
        "python_full_version": platform.python_version(),
        "python_version": ".".join(platform.python_version_tuple()[:2]),
        "sys_platform": sys.platform,
    }


def main() -> None:
    import_paths = json.load(sys.stdin)
    # before NoExecFinder: these import stdlib modules
    environment = get_environment()
    owners = Owners()
    sys.meta_path[:] = [NoExecFinder(sys.meta_path[:])]
    result = {
        "distributions": sorted(owners.names),
        "environment": environment,
        "owners": {path: sorted(owners.of_import(path)) for path in import_paths},
    }
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
