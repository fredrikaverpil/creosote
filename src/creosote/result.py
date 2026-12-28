import dataclasses

from creosote import models
from creosote.config import Config


@dataclasses.dataclass
class Result:
    """What a run found: the keys of --format json, in order."""

    config: Config
    dependencies: list[models.DependencyInfo]
    unparsable_sources: list[models.UnparsableSource]
    marked_deps_not_installed: list[str]
    excluded_deps_not_installed: list[str]
    redundant_excludes: list[str]
    unused_deps: list[str]
    failed_features: list[str]
