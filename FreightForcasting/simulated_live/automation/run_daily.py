"""Compatibility alias for FreightForcasting.automation.main."""

import sys

from FreightForcasting.automation import main as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
