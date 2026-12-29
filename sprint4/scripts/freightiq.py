"""Cross-platform setup, local launch, and verification entry point for Sprint 4."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen


SPRINT4 = Path(__file__).resolve().parents[1]
REPOSITORY = SPRINT4.parent
BACKEND = SPRINT4 / "backend"
FRONTEND = SPRINT4 / "frontend"
ENV_FILE = SPRINT4 / ".env"
ENV_TEMPLATE = SPRINT4 / ".env.example"
CONTAINER = "freightiq-verification-db"


def run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
    print("$ " + " ".join(command))
    subprocess.run(command, cwd=cwd, env=env, check=True)


def backend_python() -> Path:
    relative = Path("Scripts/python.exe") if os.name == "nt" else Path("bin/python")
    return BACKEND / ".venv" / relative


def npm_command() -> str:
    executable = shutil.which("npm")
    if not executable:
        raise SystemExit("Node.js/npm was not found on PATH. Install Node.js 24 LTS, then reopen the terminal.")
    return executable


def ensure_environment() -> None:
    if not ENV_FILE.exists():
        shutil.copyfile(ENV_TEMPLATE, ENV_FILE)
        if os.name != "nt":
            ENV_FILE.chmod(0o600)
        print("Created sprint4/.env from the tracked template; existing .env files are never overwritten.")
    required = {"DATABASE_URL", "FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL", "FREIGHTIQ_FORECAST_HISTORY_SCHEMA", "VITE_API_BASE_URL", "FREIGHTIQ_CORS_ORIGINS"}
    configured: dict[str, str] = {}
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        configured[name.strip()] = value.strip().strip("\"'")
    missing = sorted(
        name for name in required
        if not (os.environ.get(name) or configured.get(name))
        or "replace-with" in (os.environ.get(name) or configured.get(name, "")).lower()
    )
    if missing:
        print("Configure these keys privately in sprint4/.env before database verification: " + ", ".join(missing))


def check_tools() -> None:
    if sys.version_info[:2] != (3, 13):
        raise SystemExit(f"Python 3.13 is required for the pinned project dependencies; found {sys.version.split()[0]}.")
    missing = [tool for tool in ("git", "node", "npm", "docker") if shutil.which(tool) is None]
    for tool in missing:
        print(f"Prerequisite not found on PATH: {tool}")
    if any(tool in missing for tool in ("node", "npm")):
        raise SystemExit("Install Node.js 24 LTS with npm, reopen the terminal, and retry.")
    node = subprocess.run([shutil.which("node") or "node", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", node)
    if not match or int(match.group(1)) != 24:
        raise SystemExit(f"Node.js 24.x is the verified project runtime; found {node}.")
    npm_version = subprocess.run([shutil.which("npm") or "npm", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    if not re.fullmatch(r"11\.\d+\.\d+", npm_version):
        raise SystemExit(f"npm 11.x is the verified project package manager; found {npm_version}.")
    print(f"Python {sys.version.split()[0]}; Node.js {node}; npm {npm_version}.")
    if not shutil.which("docker"):
        print("Docker Desktop is unavailable; only database-dependent setup/verification will be blocked.")


def wait_for_postgres() -> None:
    docker = shutil.which("docker") or "docker"
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        result = subprocess.run([docker, "exec", CONTAINER, "pg_isready", "-U", "postgres", "-d", "freightiq"], capture_output=True, text=True)
        if result.returncode == 0:
            print("PostgreSQL is accepting connections in the intended local container.")
            return
        time.sleep(2)
    raise SystemExit("PostgreSQL did not become ready in 120 seconds. Inspect Docker Desktop and the container health status.")


def start_database() -> None:
    docker = shutil.which("docker")
    if not docker:
        raise SystemExit("Docker CLI is unavailable. Install/start Docker Desktop, then rerun setup --start-database.")
    inspect = subprocess.run([docker, "inspect", "--format", "{{.State.Running}}", CONTAINER], capture_output=True, text=True)
    if inspect.returncode == 0:
        if inspect.stdout.strip().lower() != "true":
            run([docker, "start", CONTAINER], cwd=REPOSITORY)
        wait_for_postgres()
        return
    if not os.environ.get("POSTGRES_PASSWORD"):
        raise SystemExit("No existing verification container was found. For a fresh local database, set POSTGRES_PASSWORD only in the process environment, then rerun setup --start-database.")
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", int(os.environ.get("FREIGHTIQ_PG_PORT", "55433"))))
        except OSError as exc:
            raise SystemExit("The requested local database port is already occupied; refusing to attach to another PostgreSQL instance.") from exc
    run([docker, "compose", "-f", str(SPRINT4 / "docker-compose.yml"), "up", "-d"], cwd=SPRINT4)
    wait_for_postgres()


def setup(install: bool, start_db: bool) -> None:
    check_tools()
    ensure_environment()
    interpreter = backend_python()
    if not interpreter.exists():
        run([sys.executable, "-m", "venv", str(interpreter.parent.parent)], cwd=REPOSITORY)
    if install:
        run([str(interpreter), "-m", "pip", "install", "-r", str(BACKEND / "requirements.txt")], cwd=REPOSITORY)
        run([npm_command(), "ci"], cwd=FRONTEND)
        run([npm_command(), "exec", "playwright", "install", "chromium"], cwd=FRONTEND)
    if start_db:
        start_database()
    print("Setup checks complete. Database roles, approved historical-data restoration, and local credentials are intentionally not fabricated by this script.")


def wait_for_url(url: str, process: subprocess.Popen[bytes], name: str) -> None:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"{name} exited during startup with status {process.returncode}.")
        try:
            with urlopen(url, timeout=1):
                return
        except (OSError, URLError):
            time.sleep(0.25)
    raise SystemExit(f"{name} did not become ready at its configured local URL.")


def port_available(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def launch() -> None:
    ensure_environment()
    required = {"DATABASE_URL", "FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL", "FREIGHTIQ_FORECAST_HISTORY_SCHEMA", "VITE_API_BASE_URL", "FREIGHTIQ_CORS_ORIGINS"}
    configured = {line.split("=", 1)[0].strip() for line in ENV_FILE.read_text(encoding="utf-8").splitlines() if "=" in line and not line.lstrip().startswith("#")}
    if required - configured:
        raise SystemExit("sprint4/.env is missing required application keys; compare it with sprint4/.env.example.")
    interpreter = backend_python()
    if not interpreter.is_file():
        raise SystemExit("Sprint 4 backend virtual environment is missing. Run `python sprint4/scripts/freightiq.py setup` first.")
    for port in (8000, 5173):
        if not port_available(port):
            raise SystemExit(f"Port {port} is already occupied. Stop the known owner before launching; unrelated servers are never reused.")
    backend = subprocess.Popen([str(interpreter), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=BACKEND)
    npm_args = [npm_command(), "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173"]
    if os.name == "nt":
        npm_process = subprocess.Popen(subprocess.list2cmdline(npm_args), cwd=FRONTEND, shell=True, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        npm_process = subprocess.Popen(npm_args, cwd=FRONTEND, start_new_session=True)
    try:
        wait_for_url("http://127.0.0.1:8000/api/v1/health", backend, "FastAPI")
        wait_for_url("http://127.0.0.1:5173/freight-forecasting", npm_process, "Vite")
        print("FreightIQ is ready at http://127.0.0.1:5173/freight-forecasting. Press Ctrl+C to stop only the two processes started here.")
        while backend.poll() is None and npm_process.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop_process(npm_process)
        stop_process(backend)


def verify_database() -> None:
    code = r'''from pathlib import Path
import os
from dotenv import dotenv_values
import psycopg
values = dotenv_values(Path(".env"), interpolate=False)
expected_port = int(os.environ.get("FREIGHTIQ_EXPECTED_DB_PORT", "55433"))
for label, name in (("historical", "DATABASE_URL"), ("history", "FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL")):
    value = os.environ.get(name) or values.get(name)
    if not value or "replace-with" in value.lower():
        raise SystemExit(f"{label} connection is not configured in sprint4/.env")
    try:
        with psycopg.connect(value, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("select current_database(), current_user, (select rolsuper or rolcreatedb or rolcreaterole or rolreplication or rolbypassrls from pg_roles where rolname=current_user), has_database_privilege(current_user,current_database(),'CREATE')")
                database, role, elevated, database_create = cur.fetchone()
                if database != "freightiq" or elevated or database_create or conn.info.port != expected_port:
                    raise SystemExit(f"{label} connection is not the expected restricted application role on the configured port")
                if label == "historical":
                    cur.execute("select has_schema_privilege(current_user,'public','USAGE'), has_schema_privilege(current_user,'public','CREATE'), has_table_privilege(current_user,'public.freight_observations','SELECT'), has_table_privilege(current_user,'public.data_sources','SELECT'), has_table_privilege(current_user,'public.freight_observations','INSERT'), has_table_privilege(current_user,'public.data_sources','INSERT')")
                    schema_usage, schema_create, observation_read, source_read, observation_write, source_write = cur.fetchone()
                    if not schema_usage or schema_create or not observation_read or not source_read or observation_write or source_write:
                        raise SystemExit("Historical reader privileges do not match read-only requirements")
                else:
                    for schema in ("sprint4", "sprint4_test"):
                        cur.execute("select has_schema_privilege(current_user,%s,'USAGE'), has_schema_privilege(current_user,%s,'CREATE'), has_table_privilege(current_user,%s,'SELECT'), has_table_privilege(current_user,%s,'INSERT'), has_table_privilege(current_user,%s,'UPDATE'), has_table_privilege(current_user,%s,'DELETE'), has_table_privilege(current_user,%s,'TRUNCATE')", (schema, schema, f"{schema}.forecast_history", f"{schema}.forecast_history", f"{schema}.forecast_history", f"{schema}.forecast_history", f"{schema}.forecast_history"))
                        usage, schema_create, can_read, can_insert, can_update, can_delete, can_truncate = cur.fetchone()
                        if not usage or schema_create or not can_read or not can_insert or can_update or can_delete or can_truncate:
                            raise SystemExit("Forecast-history role privileges do not match SELECT/INSERT-only requirements")
                print(f"{label}: authenticated to expected database as non-superuser role {role}")
    except psycopg.Error:
        raise SystemExit(f"{label} PostgreSQL authentication/connectivity failed (details suppressed)") from None
'''
    run([str(backend_python()), "-c", code], cwd=SPRINT4)


def verify() -> None:
    interpreter = backend_python()
    if not interpreter.is_file():
        raise SystemExit("Sprint 4 backend virtual environment is missing. Run the setup command first.")
    occupied = [port for port in (8010, 5174) if not port_available(port)]
    if occupied:
        raise SystemExit("Playwright verification ports are occupied: " + ", ".join(map(str, occupied)) + ". Stop only the identified owner before retrying.")
    verify_database()
    run([str(interpreter), "-m", "pip", "check"], cwd=BACKEND)
    backend_env = os.environ.copy()
    backend_env["FREIGHTIQ_FORECAST_HISTORY_SCHEMA"] = "sprint4_test"
    run([str(interpreter), "-m", "pytest", "-q", "tests"], cwd=BACKEND, env=backend_env)
    for script in ("lint", "test", "build", "test:e2e"):
        run([npm_command(), "run", script], cwd=FRONTEND)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup_parser = commands.add_parser("setup", help="validate prerequisites, preserve/create sprint4/.env, and install local dependencies")
    setup_parser.add_argument("--check-only", action="store_true", help="do not install Python/Node dependencies")
    setup_parser.add_argument("--start-database", action="store_true", help="start only the named verification container, or create the fresh Compose instance")
    commands.add_parser("run", help="start API and frontend on 127.0.0.1, refusing occupied ports")
    commands.add_parser("verify", help="check PostgreSQL roles then run mandatory Sprint 4 suites")
    args = parser.parse_args()
    if args.command == "setup":
        setup(not args.check_only, args.start_database)
    elif args.command == "run":
        launch()
    else:
        verify()


if __name__ == "__main__":
    main()
