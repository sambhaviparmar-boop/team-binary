"""Compatibility alias for FreightForcasting.automation.observations."""

import sys

from FreightForcasting.automation import observations as _implementation

sys.modules[__name__] = _implementation
