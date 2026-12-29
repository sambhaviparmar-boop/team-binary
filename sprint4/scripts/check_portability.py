"""Fail on machine-bound paths or credential-bearing DSNs in runtime artifacts."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".yml", ".yaml", ".toml", ".ini", ".sql"}
FORBIDDEN = {
    "macOS home path": re.compile(r"/Users/[A-Za-z0-9._ -]+/"),
    "Windows user-profile path": re.compile(r"(?i)C:[/\\]+Users[/\\]+[^\s\"'`]+"),
    "Unix temporary path": re.compile(r"/tmp/"),
    "POSIX virtualenv interpreter": re.compile(r"\.venv/bin/python(?:3(?:\.\d+)?)?\b"),
    "Windows virtualenv interpreter": re.compile(r"\.venv[/\\]Scripts[/\\]python\.exe\b", re.IGNORECASE),
    "credential-bearing PostgreSQL URL": re.compile(r"postgres(?:ql)?://[^\s/:@]+:[^\s@]+@", re.IGNORECASE),
}


def candidate_files() -> list[Path]:
    output = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    paths = [ROOT / Path(item.decode("utf-8")) for item in output.split(b"\0") if item]
    return [
        path for path in paths
        if path.is_file()
        and path.suffix.lower() in TEXT_SUFFIXES
        and path.name not in {".env.example", "check_portability.py"}
    ]


def main() -> int:
    failures: list[str] = []
    for path in candidate_files():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(lines, start=1):
            for label, pattern in FORBIDDEN.items():
                if pattern.search(line):
                    failures.append(f"{path.relative_to(ROOT)}:{number}: {label}")
    if failures:
        print("Portability/security scan found prohibited tracked or unignored content:")
        print("\n".join(f"- {item}" for item in failures))
        return 1
    print("Portability/security scan passed: no prohibited machine paths or credential-bearing PostgreSQL URLs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
