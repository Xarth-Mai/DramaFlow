"""DramaFlow external production management and pause gate."""

from dramaflow.management.production_pause import (
    PAUSE_KEY_PREFIX,
    ProductionPausedError,
    guard_production_submission,
    is_production_paused,
    pause_exists,
    require_production_submission_allowed,
    set_production_paused,
)

__all__ = [
    "PAUSE_KEY_PREFIX",
    "ProductionPausedError",
    "guard_production_submission",
    "is_production_paused",
    "pause_exists",
    "require_production_submission_allowed",
    "set_production_paused",
]
