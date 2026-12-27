"""Read-only bridge to an explicitly configured existing research workspace."""

import json
import os
from pathlib import Path
import subprocess

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


def research_root():
    # Root .env is ACL protected; deployment environment takes precedence.
    configured = os.environ.get("FREIGHTIQ_RESEARCH_ROOT")
    if not configured:
        try:
            configured = dotenv_values(ROOT / ".env", interpolate=False).get("FREIGHTIQ_RESEARCH_ROOT")
        except OSError:
            return None
    return Path(configured).resolve() if configured else None


class ResearchUnavailable(Exception):
    def __init__(self, code="RESEARCH_UNAVAILABLE"):
        self.code = code


def reader_environment():
    # Supply only ordinary Windows/Python runtime settings. Unrelated secrets,
    # inherited libpq defaults and all writer/provider DSNs stay out of the child.
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMDATA", "OS", "COMSPEC", "PATHEXT", "HOMEDRIVE", "HOMEPATH", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONNOUSERSITE="1")
    return environment


def verify_reader_workspace(root):
    try:
        for source in (ROOT / "FreightForcasting").rglob("*.py"):
            if "tests" in source.parts:
                continue
            counterpart = root / source.relative_to(ROOT)
            if not counterpart.is_file() or counterpart.read_text(encoding="utf-8-sig") != source.read_text(encoding="utf-8-sig"):
                raise ResearchUnavailable("RESEARCH_READER_VERSION_MISMATCH")
    except OSError:
        raise ResearchUnavailable("RESEARCH_CONFIGURATION_INACCESSIBLE") from None


class ResearchRepository:
    def load(self, query):
        root = research_root()
        if root is None:
            raise ResearchUnavailable("RESEARCH_NOT_CONFIGURED")
        ledger = root / "FreightForcasting/data/simulated_live/ledger/rolling_research_v2"
        if not (ledger / "state/current_observations.json").is_file():
            raise ResearchUnavailable("RESEARCH_LEDGER_MISSING")
        # Reuse reviewed code, not arbitrary code selected by a client. Normalize
        # CRLF/BOM differences; do not accept changed production Python modules.
        verify_reader_workspace(root)
        interpreter = root / ".venv/Scripts/python.exe"
        if not interpreter.is_file():
            raise ResearchUnavailable("RESEARCH_ENVIRONMENT_MISSING")
        try:
            result = subprocess.run([str(interpreter), "-B", str(ROOT / "backend/scripts/read_research_workspace.py"), str(root)],
                input=json.dumps(query), capture_output=True, text=True, encoding="utf-8", cwd=root, env=reader_environment(), timeout=150)
            payload = json.loads(result.stdout)
            if result.returncode or not payload.get("ok"):
                code = {"FileNotFoundError": "RESEARCH_ARTIFACT_MISSING", "PermissionError": "RESEARCH_CONFIGURATION_INACCESSIBLE",
                        "ModuleNotFoundError": "RESEARCH_ENVIRONMENT_MISSING"}.get(payload.get("error_type"), "RESEARCH_INTEGRITY_UNAVAILABLE")
                raise ResearchUnavailable(code)
            return payload["data"]
        except ResearchUnavailable:
            raise
        except Exception:
            raise ResearchUnavailable("RESEARCH_READER_UNAVAILABLE") from None
