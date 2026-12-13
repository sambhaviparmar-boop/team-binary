"""Compatibility entry point for the historical research trial."""

import sys

from FreightForcasting.research import historical_trial as _implementation


if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
