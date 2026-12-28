from pathlib import Path

from loguru import logger

from creosote.models import DepName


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
