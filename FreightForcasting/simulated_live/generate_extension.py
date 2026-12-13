"""Append or repair the local synthetic observation ledger without a database."""

import argparse
from contextlib import contextmanager
import csv
from datetime import date
from hashlib import sha256
import io
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .provider import (
    BOUNDARY_PATH, CONFIG_PATH, CSV_COLUMNS, DAY, DEFAULT_OUTPUT, PROXIES, RATE, SCENARIO_COLUMNS,
    completed_day, days_between, object_sha, read_json,
)
from .synthetic_provider import SyntheticProvider


CSV_NAME = "synthetic_freight_extension.csv"
CHECKPOINT_NAME = "generator_checkpoint.json"
MANIFEST_NAME = "generation_manifest.json"


def csv_bytes(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def read_observations(path):
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
            raise ValueError("Unexpected freight CSV columns or order.")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("A freight CSV row has a missing or extra field.")
    return rows


def keyed_rows(rows, provider, latest):
    scenario_keys = {tuple(scenario["key"]) for scenario in provider.scenarios}
    result, record_ids = {}, set()
    for row in rows:
        current = date.fromisoformat(row["assessment_date"])
        scenario = tuple(row[column] for column in SCENARIO_COLUMNS)
        key = (current, scenario)
        if (scenario not in scenario_keys or not provider.first_date <= current <= latest
                or row["assessment_date"] != current.isoformat()):
            raise ValueError(f"Unexpected scenario or incomplete assessment date: {key}.")
        if key in result or row["record_id"] in record_ids:
            raise ValueError(f"Duplicate scenario-date or record ID: {key}.")
        result[key] = row
        record_ids.add(row["record_id"])
    return result


@contextmanager
def output_lock(output):
    """Let the OS release the lock if the owner is interrupted."""
    with (output / ".generator.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError("Another generator process holds the output lock.") from error
        yield


def atomic_publish(path, contents):
    if path.exists() and path.read_bytes() == contents:
        return
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as candidate:
        temporary = Path(candidate.name)
        try:
            candidate.write(contents)
            candidate.flush()
            os.fsync(candidate.fileno())
            candidate.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def read_commitments(output, provider, latest):
    checkpoint = output / CHECKPOINT_NAME
    manifest = output / MANIFEST_NAME
    commits = []
    if checkpoint.exists():
        saved = read_json(checkpoint)
        if not isinstance(saved, dict):
            raise ValueError("Invalid generator checkpoint document.")
        state = saved.get("state")
        if (not isinstance(state, dict) or not isinstance(state.get("levels"), list)
                or saved.get("state_sha256") != object_sha(state)):
            raise ValueError("Invalid generator checkpoint checksum.")
        commits.append(state)
    if manifest.exists():
        commits.append(read_json(manifest))
    commitments = []
    for item in commits:
        required = {"last_observation_date", "csv_sha256", "schema_version", "generation_lineage", "freight_rows"}
        if not isinstance(item, dict) or not required <= item.keys():
            raise ValueError("Incomplete generator checkpoint or generation manifest.")
        end = date.fromisoformat(item["last_observation_date"])
        count = (end - provider.first_date).days + 1
        digest = item["csv_sha256"]
        if (item["schema_version"] != 1 or item["generation_lineage"] != provider.lineage
                or not provider.first_date <= end <= latest
                or item["freight_rows"] != count * len(provider.scenarios)
                or not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError("Invalid generator checkpoint or generation manifest.")
        if "levels" in item:
            provider.restore(end, item["levels"])
            provider.reset()
        commitments.append((end, item))
    return commitments


def through_date(rows, end):
    return [row for row in rows if row["assessment_date"] <= end.isoformat()]


def last_levels(rows, scenario_count):
    final = rows[-scenario_count:]
    return [*(final[0][field] for field in PROXIES), *(row[RATE] for row in final)]


def committed_prefix(rows, end, commitment):
    prefix = through_date(rows, end)
    if len(prefix) != commitment["freight_rows"] or sha256(csv_bytes(prefix)).hexdigest() != commitment["csv_sha256"]:
        raise ValueError(f"Observation history conflicts with the committed prefix through {end}.")
    return prefix


def generate_extension(provider, output: Path, through: date, *, now=None, replay_from=None):
    """Resume a committed prefix and replay missing or uncommitted dates in order."""
    latest = completed_day(provider.config["timezone"], now)
    if not provider.first_date <= through <= latest:
        raise ValueError(f"Cutoff must be between {provider.first_date} and the latest completed day {latest}.")
    if replay_from is not None and not provider.first_date <= replay_from <= through:
        raise ValueError("Replay start must fall inside the requested simulation range.")
    output.mkdir(parents=True, exist_ok=True)
    path = output / CSV_NAME
    with output_lock(output):
        provider.reset()
        current = read_observations(path) if path.exists() else []
        existing = keyed_rows(current, provider, latest)
        commitments = read_commitments(output, provider, latest)
        ends = [through, *(day for day, _ in commitments), *(key[0] for key in existing)]
        end = max(ends)
        scenario_count = len(provider.scenarios)
        ordered_existing = [existing[key] for key in sorted(existing)]

        rows = []
        for committed_end, commitment in sorted(commitments, key=lambda pair: pair[0], reverse=True):
            prefix = through_date(ordered_existing, committed_end)
            if len(prefix) != commitment["freight_rows"]:
                continue
            committed_prefix(ordered_existing, committed_end, commitment)
            if "levels" in commitment and commitment["levels"] != last_levels(prefix, scenario_count):
                raise ValueError("Checkpoint state conflicts with the committed closing observation.")
            if replay_from is not None:
                prefix = through_date(prefix, replay_from - DAY)
            if prefix:
                provider.restore(date.fromisoformat(prefix[-1]["assessment_date"]), last_levels(prefix, scenario_count))
                rows = prefix
            break

        for assessment_date in days_between(provider.last_date + DAY, end):
            for row in provider.next_day(assessment_date).observations:
                key = (assessment_date, tuple(row[column] for column in SCENARIO_COLUMNS))
                if key in existing and existing[key] != row:
                    raise ValueError(f"Existing observation conflicts with deterministic replay: {key}.")
                rows.append(row)
        for committed_end, commitment in commitments:
            prefix = committed_prefix(rows, committed_end, commitment)
            if "levels" in commitment and commitment["levels"] != last_levels(prefix, scenario_count):
                raise ValueError("Checkpoint state conflicts with the reconstructed closing observation.")

        contents = csv_bytes(rows)
        shared = {
            "schema_version": 1, "generation_lineage": provider.lineage,
            "last_observation_date": end.isoformat(), "freight_rows": len(rows),
            "csv_sha256": sha256(contents).hexdigest(),
        }
        state = {**shared, "levels": list(provider.levels)}
        checkpoint = json_bytes({"state": state, "state_sha256": object_sha(state)})
        manifest = {
            **shared, "generator_version": provider.version, "timezone": provider.config["timezone"],
            "first_observation_date": provider.first_date.isoformat(), "scenarios": scenario_count,
            "observation_days": (end - provider.first_date).days + 1,
            "historical_rows": provider.boundary["historical_observations"],
            "combined_freight_rows": provider.boundary["historical_observations"] + len(rows),
            "configuration_sha256": provider.config_sha, "historical_boundary_sha256": provider.boundary_sha,
            "checkpoint_sha256": sha256(checkpoint).hexdigest(), "numpy_version": provider.config["numpy_version"],
            "classification": "synthetic", "csv": CSV_NAME,
        }
        # A crash between replacements leaves the previous commitment usable to verify and replay the suffix.
        atomic_publish(path, contents)
        atomic_publish(output / CHECKPOINT_NAME, checkpoint)
        atomic_publish(output / MANIFEST_NAME, json_bytes(manifest))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY_PATH)
    cutoff = parser.add_mutually_exclusive_group()
    cutoff.add_argument("--through", type=date.fromisoformat, help="Inclusive cutoff; defaults to the last completed day.")
    cutoff.add_argument("--day", type=date.fromisoformat, help="Advance to this date and fill any preceding gaps.")
    parser.add_argument("--replay-from", type=date.fromisoformat, help="Verify and replay from this date through the ledger end.")
    args = parser.parse_args()
    try:
        provider = SyntheticProvider.from_repository(args.config, args.boundary)
        through = args.through or args.day or completed_day(provider.config["timezone"])
        result = generate_extension(provider, args.output_dir, through, replay_from=args.replay_from)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Generation stopped: {error}\n")
    print(f"{result['first_observation_date']} through {result['last_observation_date']}: "
          f"{result['freight_rows']:,} synthetic freight rows across {result['scenarios']} scenarios. "
          f"Combined {result['combined_freight_rows']:,}. CSV SHA-256 {result['csv_sha256']}")


if __name__ == "__main__":
    main()
