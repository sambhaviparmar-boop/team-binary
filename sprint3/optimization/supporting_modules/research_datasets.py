"""Reproducible structural screening; outputs are not operational inputs."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean, quantiles
import tomllib

ROOT = Path(__file__).resolve().parents[3]
RAW_ROOT = ROOT / "Data Collection/02_Raw_Data"
SPRINT3_RAW = ROOT / "sprint3/data/raw"
RAW = SPRINT3_RAW if SPRINT3_RAW.is_dir() else RAW_ROOT
PROCESSED = ROOT / "sprint3/data/processed"
CONFIG = ROOT / "sprint3/config"
BULK_TYPES = {"bulk carrier", "self discharging bulk carrier"}
METADATA = {
    "verification_status": "unverified",
    "data_classification": "research_only",
}
VESSEL_FIELDS = (
    "imo ship_name normalized_ship_type derived_vessel_class deadweight_tonnes deadweight_basis length_m "
    "length_basis beam_m recorded_draft_m draft_basis light_draft_m laden_draft_m "
    "usable_cargo_capacity_tonnes year_built source_reference observation_date "
    "verification_status data_classification optimization_eligibility missing_required_fields "
    "source_conflict raw_deadweight raw_length raw_length_m raw_beam raw_beam_m raw_ship_draught"
).split()
DEMURRAGE_FIELDS = (
    "demurrage_id voyage_id demurrage_hours demurrage_usd charter_party_type laycan_missed_flag "
    "claim_dispute_probability implied_demurrage_usd_per_hour implied_demurrage_usd_per_day "
    "rate_derivation_method outlier_flag source_reference verification_status data_classification"
).split()


def number(value):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def valid_imo(value):
    return bool(re.fullmatch(r"[0-9]{7}", value)) and value != "0000000" and (
        sum(int(digit) * weight for digit, weight in zip(value[:6], range(7, 1, -1))) % 10
        == int(value[-1])
    )


def normalize_type(value):
    return " ".join(value.casefold().replace("-", " ").split())


def distribution(values):
    values = sorted(values)
    if not values:
        return {}
    percentiles = quantiles(values, n=100, method="inclusive") if len(values) > 1 else values * 99
    return {
        "min": values[0], "p25": percentiles[24], "median": percentiles[49],
        "mean": mean(values), "p75": percentiles[74], "p95": percentiles[94],
        "max": values[-1],
    }


def read_source(path, required, identifier, output):
    if path.resolve().parent == output.resolve():
        raise ValueError("Use a separate output directory from the raw source directory.")
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not set(required).issubset(fields):
            raise ValueError(f"{path}: duplicate headers or missing columns {sorted(set(required) - set(fields))}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"{path}: row width differs from header")
    if not rows:
        raise ValueError(f"{path}: no records")
    ids = Counter(row[identifier] for row in rows)
    profiles = {}
    for field in fields:
        present = [row[field] for row in rows if row[field].strip()]
        numeric = [value for item in present if (value := number(item)) is not None]
        profiles[field] = {
            "missing": len(rows) - len(present),
            "distinct_present": len(set(present)),
            "inferred_type": (
                "empty" if not present else "numeric" if len(numeric) == len(present) else "text_or_mixed"
            ),
            "numeric_min": min(numeric, default=None), "numeric_max": max(numeric, default=None),
        }
    with path.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = {
        "original_filename": path.name, "file_size_bytes": path.stat().st_size,
        "sha256": checksum,
        "record_count": len(rows), "column_count": len(fields),
        "date_received": None, "license_status": "not established",
        "source_information": "Original publisher and extraction lineage not established",
        "known_limitations": "No supplied source documentation; field labels are not verified units or semantics",
        "permitted_usage": "Internal development-only research; no operational approval or redistribution rights established",
        **METADATA,
    }
    audit = {
        "manifest": manifest, "columns": profiles, "unique_identifiers": len(ids),
        "exact_duplicates": len(rows) - len({tuple(row.values()) for row in rows}),
    }
    return rows, ids, audit


def write_csv(directory, name, fields, rows):
    path = directory / name
    if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
        raise ValueError(f"Refusing to overwrite a linked output: {path}")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def derive_vessel_class(dwt, ranges):
    if dwt is None or dwt <= 0:
        return "missing_dwt"
    for label, lower, upper in ranges:
        # Panamax wins the shared 60,000-tonne boundary; other maxima are inclusive.
        if lower <= dwt < upper or (label in {"Panamax", "Capesize"} and dwt == upper):
            return label
    return "outside_supported_ranges"


def vessel_ranges():
    with (CONFIG / "vessel_specs.toml").open("rb") as stream:
        specs = tomllib.load(stream)["records"]
    return [
        (row["vessel_class"], row["dwt_min_tonnes"], row["dwt_max_tonnes"])
        for row in specs if row.get("dwt_min_tonnes")
    ]


def vessel_record(raw, identifiers, rules, ranges):
    reasons = []
    imo = raw["imo"]
    if not valid_imo(imo):
        reasons.append("invalid_imo")
    if identifiers[imo] != 1:
        reasons.append("duplicate_imo")
    physical = {key: number(raw[key]) for key in ("deadweight", "length", "length_m", "beam", "beam_m", "ship_draught")}
    for key, value in physical.items():
        if raw[key].strip() and (value is None or value <= 0):
            reasons.append(f"invalid_{key}")
    for key in ("length", "beam", "draft"):
        column = "ship_draught" if key == "draft" else key
        alternatives = (column,) if key == "draft" else (column, f"{column}_m")
        for field in alternatives:
            value = physical[field]
            if value is not None and value > 0 and not rules[f"minimum_{key}"] <= value <= rules[f"maximum_{key}"]:
                reasons.append(f"{field}_outside_research_screen")
        if key != "draft":
            original, alternative = (physical[field] for field in alternatives)
            if original is not None and alternative is not None and abs(original - alternative) > rules["alternate_dimension_tolerance"]:
                reasons.append(f"conflicting_{key}_observations_or_units")
    year = number(raw["year_built"])
    if raw["year_built"].strip() and (
        year is None or not year.is_integer() or not rules["minimum_build_year"] <= year <= rules["assessment_year"]
    ):
        reasons.append("future_build_year" if year is not None and year > rules["assessment_year"] else "invalid_build_year")
    conflict_fields = source_conflicts(raw)
    if set(conflict_fields).intersection({
        "local_conflict_deadweight", "conflict_latest_deadweight", "local_conflict_length",
        "local_conflict_beam", "local_conflict_ship_draught", "local_conflict_ship_type",
        "conflict_latest_ship_type", "local_conflict_year_built", "conflict_latest_year_built",
    }):
        reasons.append("physical_or_classification_source_conflict")
    source = ["vessels.csv", *(f"{key}={value}" for key, value in raw.items()
               if value and (key in {"sources", "local_sources"} or key.startswith(("local_source_", "public_source_", "gfw_source_"))))]
    return {
        "imo": imo, "ship_name": raw["ship_name"], "normalized_ship_type": normalize_type(raw["ship_type"]),
        "derived_vessel_class": derive_vessel_class(physical["deadweight"], ranges),
        # The explicit _m columns are reported as such, not certified as LOA or verified metres.
        "deadweight_tonnes": physical["deadweight"],
        "deadweight_basis": "reported deadweight; tonnes assumed for research class only" if physical["deadweight"] else None,
        "length_m": physical["length_m"],
        "length_basis": "reported length_m; LOA unconfirmed" if physical["length_m"] else None,
        "beam_m": physical["beam_m"], "recorded_draft_m": None,
        "draft_basis": "ship_draught units and load condition unconfirmed" if raw["ship_draught"] else None,
        "light_draft_m": None, "laden_draft_m": None, "usable_cargo_capacity_tonnes": None,
        "year_built": int(year) if year is not None and year.is_integer() else None,
        "source_reference": " | ".join(source), "observation_date": raw["last_observation"],
        "optimization_eligibility": "not_eligible",
        "missing_required_fields": (
            "verified_dwt_tonnes|verified_loa_m|verified_beam_m|light_draft_m|"
            "laden_draft_m|usable_cargo_capacity_tonnes|speed_knots"
        ),
        "source_conflict": "|".join(conflict_fields), **METADATA,
        **{f"raw_{key}": raw[key] for key in physical},
    }, reasons


def source_conflicts(row):
    return [
        key for key, value in row.items()
        if key.startswith(("local_conflict_", "conflict_latest_"))
        and value.casefold() in {"true", "1", "yes"}
    ]


def process_vessels(input_dir, output_dir, rules):
    required = "imo ship_name ship_type deadweight length length_m beam beam_m ship_draught year_built last_observation".split()
    rows, ids, audit = read_source(input_dir / "vessels.csv", required, "imo", output_dir)
    relevant = [row for row in rows if normalize_type(row["ship_type"]) in BULK_TYPES]
    physical_fields = ("deadweight", "length", "beam", "ship_draught")
    positive_counts = {field: sum((number(row[field]) or 0) > 0 for row in relevant) for field in physical_fields}
    cleaned, rejected = [], []
    ranges = vessel_ranges()
    for raw in relevant:
        record, reasons = vessel_record(raw, ids, rules, ranges)
        if reasons:
            rejected.append({**raw, "derived_vessel_class": record["derived_vessel_class"], "rejection_reasons": "|".join(reasons)})
        else:
            cleaned.append(record)
    classes = sorted({row["derived_vessel_class"] for row in cleaned + rejected})
    summaries = []
    for label in classes:
        group = [row for row in cleaned if row["derived_vessel_class"] == label]
        rejected_group = [row for row in rejected if row["derived_vessel_class"] == label]
        summary = {"derived_vessel_class": label, "cleaned": len(group), "rejected": len(rejected_group),
                   "source_conflicts": sum(bool(row["source_conflict"]) for row in group)
                   + sum(bool(source_conflicts(row)) for row in rejected_group)}
        for field in ("deadweight_tonnes", "length_m", "beam_m", "raw_length", "raw_beam", "raw_ship_draught"):
            values = [value for row in group if (value := number(row[field])) is not None]
            summary[f"{field}_missing"] = len(group) - len(values)
            stats = distribution(values)
            for key in ("min", "p25", "median", "mean", "p75", "p95", "max"):
                summary[f"{field}_{key}"] = stats.get(key)
        summaries.append(summary)
    write_csv(output_dir, "vessels_bulk_cleaned.csv", VESSEL_FIELDS, cleaned)
    write_csv(output_dir, "vessels_rejected.csv", [*rows[0], "derived_vessel_class", "rejection_reasons"], rejected)
    write_csv(output_dir, "vessel_class_summary.csv", list(summaries[0]) if summaries else ["derived_vessel_class"], summaries)
    audit.update(
        bulk_records=len(relevant), excluded_ship_types=len(rows) - len(relevant),
        ship_types=dict(Counter(normalize_type(row["ship_type"]) for row in rows)),
        source_conflict_flags=dict(Counter(flag for row in rows for flag in source_conflicts(row))),
        bulk_records_with_source_conflicts=sum(bool(source_conflicts(row)) for row in relevant),
        invalid_imo_identifiers=sum(not valid_imo(row["imo"]) for row in rows),
        raw_positive=positive_counts,
        raw_all_positive=sum(all((number(row[field]) or 0) > 0 for field in physical_fields) for row in relevant),
        screened_all_positive=sum(all((number(row[f"raw_{field}"]) or 0) > 0 for field in physical_fields) for row in cleaned),
        cleaned=len(cleaned), rejected=len(rejected), operationally_eligible=0,
        rejection_reasons=dict(Counter(reason for row in rejected for reason in row["rejection_reasons"].split("|"))),
        classes=summaries,
    )
    return audit


def process_demurrage(input_dir, output_dir, rules):
    required = DEMURRAGE_FIELDS[:7]
    rows, ids, audit = read_source(input_dir / "demurrage_costs.csv", required, "demurrage_id", output_dir)
    voyages = Counter(row["voyage_id"] for row in rows)
    cleaned, rejected = [], []
    for raw in rows:
        hours, cost, probability = (number(raw[key]) for key in (
            "demurrage_hours", "demurrage_usd", "claim_dispute_probability"))
        reasons = []
        if ids[raw["demurrage_id"]] != 1 or not re.fullmatch(r"DEM-[0-9]{10}", raw["demurrage_id"]):
            reasons.append("invalid_or_duplicate_demurrage_id")
        if not re.fullmatch(r"VOY-[0-9]{9}", raw["voyage_id"]):
            reasons.append("invalid_voyage_id")
        if hours is None or hours < 0:
            reasons.append("invalid_hours")
        if cost is None or cost < 0:
            reasons.append("invalid_cost")
        if (hours == 0) != (cost == 0):
            reasons.append("zero_hours_cost_mismatch")
        if probability is None or not 0 <= probability <= 1:
            reasons.append("invalid_probability")
        if raw["laycan_missed_flag"] not in {"0", "1"}:
            reasons.append("invalid_laycan_flag")
        if raw["charter_party_type"] not in rules["charter_types"]:
            reasons.append("unknown_charter_type")
        if hours and hours > 0 and cost is not None and not math.isfinite(cost / hours * 24):
            reasons.append("nonfinite_implied_rate")
        if reasons:
            rejected.append({**raw, "rejection_reasons": "|".join(reasons)})
            continue
        hourly = cost / hours if hours else None
        cleaned.append({
            **raw, "implied_demurrage_usd_per_hour": hourly,
            "implied_demurrage_usd_per_day": None if hourly is None else hourly * 24,
            "rate_derivation_method": "observed_cost / observed_hours; daily = hourly * 24" if hours else None,
            "outlier_flag": None, "source_reference": "demurrage_costs.csv", **METADATA,
        })
    rate_key = "implied_demurrage_usd_per_day"
    derived = [row for row in cleaned if row[rate_key] is not None]
    overall = distribution([row[rate_key] for row in derived])
    fences = None
    if overall:
        iqr = (overall["p75"] - overall["p25"]) * rules["iqr_multiplier"]
        fences = [overall["p25"] - iqr, overall["p75"] + iqr]
        for row in derived:
            row["outlier_flag"] = not fences[0] <= row[rate_key] <= fences[1]
    summaries = []
    for charter in ("overall", *sorted(rules["charter_types"])):
        group = [row for row in cleaned if charter == "overall" or row["charter_party_type"] == charter]
        rates = [row[rate_key] for row in group if row[rate_key] is not None]
        stats = distribution(rates)
        summaries.append({
            "charter_party_type": charter, "count": len(group), "positive_hours": len(rates),
            "zero_hours": len(group) - len(rates), "outliers": sum(row["outlier_flag"] is True for row in group),
            **{key: stats.get(key) for key in ("min", "p25", "median", "mean", "p75", "p95", "max")},
        })
    write_csv(output_dir, "demurrage_costs_cleaned.csv", DEMURRAGE_FIELDS, cleaned)
    write_csv(output_dir, "demurrage_rates_derived.csv", DEMURRAGE_FIELDS, derived)
    write_csv(output_dir, "demurrage_summary.csv", list(summaries[0]), summaries)
    write_csv(output_dir, "demurrage_rejected.csv", [*rows[0], "rejection_reasons"], rejected)
    audit.update(
        unique_voyages=len(voyages), cleaned=len(cleaned), rejected=len(rejected),
        positive_hours=sum((number(row["demurrage_hours"]) or 0) > 0 for row in rows),
        zero_hours=sum(number(row["demurrage_hours"]) == 0 for row in rows),
        zero_hours_cost_mismatches=sum(
            (number(row["demurrage_hours"]) == 0) != (number(row["demurrage_usd"]) == 0) for row in rows
        ),
        outlier_fences_usd_per_day=fences, summaries=summaries,
        rejection_reasons=dict(Counter(reason for row in rejected for reason in row["rejection_reasons"].split("|"))),
    )
    return audit


def main(dataset=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=RAW)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED)
    parser.add_argument("--rules", type=Path, default=CONFIG / "research" / "screening.toml")
    args = parser.parse_args()
    try:
        with args.rules.open("rb") as stream:
            rules = tomllib.load(stream)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        processors = {"vessel": process_vessels, "demurrage": process_demurrage}
        for key in (dataset,) if dataset else processors:
            results = processors[key](args.input_dir, args.output_dir, rules[key])
            path = args.output_dir / f"{key}_validation.json"
            if path.is_symlink() or (path.exists() and path.stat().st_nlink > 1):
                raise ValueError(f"Refusing to overwrite a linked output: {path}")
            path.write_text(json.dumps(results, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
            print(f"{key}: source={results['manifest']['record_count']}, cleaned={results['cleaned']}, rejected={results['rejected']}; {path}")
    except (OSError, csv.Error, ValueError, KeyError) as error:
        parser.exit(1, f"Dataset processing failed: {error}\n")
