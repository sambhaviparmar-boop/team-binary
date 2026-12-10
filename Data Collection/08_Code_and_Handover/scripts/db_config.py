import os
from pathlib import Path

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


def get_database_url():
    load_dotenv(ENV_PATH, override=False, interpolate=False)
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Configure the repository-root .env "
            "or set DATABASE_URL in the environment."
        )
    return database_url
