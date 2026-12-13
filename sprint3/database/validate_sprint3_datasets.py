"""Run both Sprint 3 research dataset structural validations."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sprint3.optimization.supporting_modules.research_datasets import main

if __name__ == "__main__":
    main()
