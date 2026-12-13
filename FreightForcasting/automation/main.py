"""Command-line runner and status viewer for the rolling research ledger."""

import argparse
from datetime import date
import logging
from pathlib import Path

from FreightForcasting.simulated_live.generate_extension import json_bytes
from .config import WORKSPACE
from .pipeline import pipeline_status, run_daily


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Reconcile to the latest completed Kolkata day.")
    mode.add_argument("--as-of", type=date.fromisoformat, help="Simulate this Kolkata run date in an isolated workspace.")
    mode.add_argument("--status", action="store_true", help="Inspect the rolling ledger and recent runs.")
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        result = (pipeline_status(args.workspace) if args.status
                  else run_daily(args.workspace, as_of=args.as_of, trigger="manual"))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        parser.exit(1, f"Research pipeline stopped: {error}\n")
    print(json_bytes(result).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
