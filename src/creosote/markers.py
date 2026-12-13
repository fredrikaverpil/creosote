"""Environments to evaluate PEP 508 environment markers in."""

from pathlib import Path

from loguru import logger
from packaging.markers import default_environment


def python_full_versions(venv: str) -> list[str]:
    """Return candidate `python_full_version` values of venv, from its pyvenv.cfg.

    An X.Y version gives X.Y.0 and X.Y.99. Empty if pyvenv.cfg is missing or
    holds no version.
    """
    try:
        lines = (Path(venv) / "pyvenv.cfg").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []

    values: dict[str, str] = {}
    for line in lines:
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip()

    # version_info: uv ("3.11"), virtualenv ("3.11.4.final.0"); version: venv
    version = values.get("version_info") or values.get("version") or ""
    parts: list[str] = []
    for part in version.split(".")[:3]:
        if not part.isdigit():
            break
        parts.append(part)

    match parts:
        case [major, minor, micro]:
            return [f"{major}.{minor}.{micro}"]
        case [major, minor]:
            return [f"{major}.{minor}.0", f"{major}.{minor}.99"]
        case _:
            return []


def marker_environments(venvs: list[str]) -> list[dict[str, str]]:
    """Return the environments to evaluate markers in, one or more per venv.

    Host values come from the running interpreter, the Python version from
    each venv's pyvenv.cfg. Without venvs, or without a version in pyvenv.cfg,
    the running interpreter's version is used.
    """
    host = {key: str(value) for key, value in default_environment().items()}
    environments: list[dict[str, str]] = []
    for venv in venvs:
        full_versions = python_full_versions(venv)
        if not full_versions:
            version = host["python_full_version"]
            logger.debug(f"No Python version in pyvenv.cfg of {venv}, using {version}")
            environments.append(host)
            continue
        for full_version in full_versions:
            major, minor, _ = full_version.split(".")
            environments.append(
                host
                | {
                    "python_version": f"{major}.{minor}",
                    "python_full_version": full_version,
                }
            )
    return environments or [host]
