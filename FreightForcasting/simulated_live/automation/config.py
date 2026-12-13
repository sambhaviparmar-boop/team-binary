"""Compatibility alias for FreightForcasting.automation.config."""

import sys

from FreightForcasting.automation import config as _implementation

sys.modules[__name__] = _implementation
