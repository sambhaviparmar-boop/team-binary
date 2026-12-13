"""Compatibility alias for FreightForcasting.automation.storage."""

import sys

from FreightForcasting.automation import storage as _implementation

sys.modules[__name__] = _implementation
