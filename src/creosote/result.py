import dataclasses

from creosote import models
from creosote.config import Config


@dataclasses.dataclass
class Result:
    """What a run found: the keys of --format json, in order."""

    config: Config
    dependencies: list[models.DependencyInfo]
    unparsable_sources: list[models.UnparsableSource]
    skipped: list[str]
    excluded_and_not_installed: list[str]
    redundant_excludes: list[str]
    unused: list[str]
    failed_features: list[str]
    exit_code: int
