"""BoT-SORT settings: shared MOT association plus controlled camera motion."""
from dataclasses import dataclass

from src.tracking.bytetrack_config import _MOTConfig
from src.tracking.exceptions import TrackerConfigurationError


@dataclass(frozen=True, slots=True)
class BoTSortConfig(_MOTConfig):
    """The Phase 7.5 BoT-SORT geometry/GMC configuration.

    sparseOptFlow requires the actual matching source pixels on every update.
    none disables camera motion compensation for a fixed-camera baseline.
    Appearance-based Re-ID is deliberately deferred to Phase 9.
    """

    gmc_method: str = "sparseOptFlow"
    with_reid: bool = False

    def __post_init__(self):
        _MOTConfig.__post_init__(self)
        if not isinstance(self.gmc_method, str) or self.gmc_method not in ("sparseOptFlow", "none"):
            raise TrackerConfigurationError("gmc_method must be 'sparseOptFlow' or 'none' in Phase 7.5.")
        if type(self.with_reid) is not bool or self.with_reid:
            raise TrackerConfigurationError("Appearance Re-ID is not enabled in Phase 7.5; configure it in Phase 9.")
