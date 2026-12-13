"""Compatibility alias for FreightForcasting.automation.pipeline."""

import sys

from FreightForcasting.automation import pipeline as _implementation

sys.modules[__name__] = _implementation
