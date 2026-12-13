"""Compatibility alias for FreightForcasting.automation.scheduler."""

import sys

from FreightForcasting.automation import scheduler as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
