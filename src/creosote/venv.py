import ntpath
import os
import posixpath
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from loguru import logger

from creosote.models import DeclaredDep, DepName

# Major and minor version, as in "3.14.10" or "3.12.1.final.0"
PYTHON_VERSION_PATTERN = re.compile(r"(\d+)\.(\d+)")
# The venv's lib folder, as in "python3.14" or "python3.14t"
LIB_PYTHON_PATTERN = re.compile(r"python(\d+)\.(\d+)t?")


def get_venv_python_version(venv: Path) -> tuple[int, int] | None:
    """Return the major and minor version of the venv's Python, or None if unknown.

    Reads `version_info` or `version` in pyvenv.cfg, else the name of the
    `lib/pythonX.Y` folder.
    """
    try:
        cfg = (venv / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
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
        for lib in (venv / "lib").glob("python*")
        if (match := LIB_PYTHON_PATTERN.fullmatch(lib.name))
    ]
    return max(versions, default=None)


def warn_newer_venvs(venvs: list[Path]) -> None:
    """Warn about each venv whose Python is newer than Creosote's."""
    own = sys.version_info[:2]
    for venv in venvs:
        version = get_venv_python_version(venv)
        if version is not None and own < version:
            newer = f"{version[0]}.{version[1]}"
            logger.warning(
                f"Creosote runs on Python {own[0]}.{own[1]}, the venv {venv} on "
                + f"{newer}: try running Creosote on Python {newer} or newer"
            )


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


def find_dist_infos(venv: Path) -> list[tuple[DepName, Path]]:
    """Return the dependency name and path of each dist-info folder in the venv.

    Note:
        The folder name may contain case sensitive variations of the
        dependency name, like e.g. GitPython for gitpython.
    """
    logger.debug(f"Gathering all *.dist-info folders in venv {venv}...")
    dist_infos: list[tuple[DepName, Path]] = []
    for root, dirnames, _ in os.walk(venv):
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
                if pth_dir not in (".", "..") and not pth_dir.startswith(("/", "../")):
                    pth_dirs.append(pth_dir)
    return pth_dirs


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
            if (
                sys_path_dir := next(
                    (d for d in sys_path_dirs if folded_dirs[: len(d)] == d), None
                )
            ) is not None:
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


def get_marked_deps_which_are_not_installed(
    declared_deps: list[DeclaredDep],
    dist_infos: dict[Path, list[tuple[DepName, Path]]],
) -> list[DepName]:
    """Return dependencies declared with a marker, installed in none of the venvs.

    Their marker likely doesn't hold, and their import names are unknown.
    """
    installed = {name for infos in dist_infos.values() for name, _ in infos}
    not_installed = [
        d.name for d in declared_deps if d.marked and d.name not in installed
    ]
    for dep in not_installed:
        logger.info(f"Skipping {dep.given}: declared with a marker, not installed")
    return not_installed
