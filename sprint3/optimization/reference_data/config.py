"""TOML configuration loading with explicit template and provenance gates."""

import tomllib
from datetime import date, datetime
from pathlib import Path
from typing import AbstractSet, Mapping

from sprint3.optimization.cargo_request.schemas import (
    BerthSpec,
    ConfigurationDocument,
    ConfigurationError,
    DataStatus,
    PortConstraint,
    Provenance,
    TideWindow,
    VesselSpec,
)

SPRINT3_CONFIG_DIR = Path(__file__).resolve().parents[3] / "sprint3" / "config"


def _optional_value(record: Mapping[str, object], key: str) -> object | None:
    value = record.get(key)
    if value is None or value == "":
        return None
    return value


def _provenance(record: Mapping[str, object]) -> Provenance:
    try:
        status = DataStatus(record["data_status"])
        effective_from = _optional_value(record, "effective_from")
        effective_to = _optional_value(record, "effective_to")
        if effective_from is not None and not isinstance(effective_from, (str, date)):
            raise TypeError("effective_from must be an ISO date.")
        if effective_to is not None and not isinstance(effective_to, (str, date)):
            raise TypeError("effective_to must be an ISO date.")
        return Provenance(
            source_reference=str(record["source_reference"]),
            data_status=status,
            source_id=record.get("source_id"),
            effective_from=(
                date.fromisoformat(effective_from)
                if isinstance(effective_from, str)
                else effective_from
            ),
            effective_to=(
                date.fromisoformat(effective_to)
                if isinstance(effective_to, str)
                else effective_to
            ),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ConfigurationError("Invalid provenance fields in reference record.") from error


def _source_fields(record: Mapping[str, object]) -> tuple[str, str]:
    verification = record.get("verification_status")
    source_tag = record.get("source_tag")
    if not isinstance(verification, str) or not verification.strip():
        raise ConfigurationError("Reference record requires verification_status.")
    if not isinstance(source_tag, str) or not source_tag.strip():
        raise ConfigurationError("Reference record requires source_tag.")
    return verification, source_tag


def _number(record: Mapping[str, object], key: str) -> float | None:
    value = _optional_value(record, key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigurationError(f"{key} must be a number or explicitly blank.")
    return float(value)


def _string_set(record: Mapping[str, object], key: str) -> frozenset[str] | None:
    value = record.get(key)
    if value is None:
        return None
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ConfigurationError(f"{key} must be an array of strings when supplied.")
    return frozenset(value)


def load_vessel_specs(path: str | Path | None = None) -> tuple[VesselSpec, ...]:
    """Load typed vessel records, preserving blank mandatory fields as missing."""
    document = load_config(path or SPRINT3_CONFIG_DIR / "vessel_specs.toml")
    vessels: list[VesselSpec] = []
    for index, record in enumerate(document.records):
        try:
            verification, source_tag = _source_fields(record)
            dwt_min = _number(record, "dwt_min_tonnes")
            dwt_max = _number(record, "dwt_max_tonnes")
            vessels.append(
                VesselSpec(
                    vessel_id=str(record["record_id"]),
                    vessel_class=str(record["vessel_class"]),
                    dwt_tonnes=_number(record, "dwt_tonnes"),
                    usable_cargo_capacity_tonnes=_number(
                        record, "usable_cargo_capacity_tonnes"
                    ),
                    loa_m=_number(record, "loa_m"),
                    beam_m=_number(record, "beam_m"),
                    light_draft_m=_number(record, "light_draft_m"),
                    laden_draft_m=_number(record, "laden_draft_m"),
                    speed_knots=_number(record, "speed_knots"),
                    provenance=_provenance(record),
                    verification_status=verification,
                    source_tag=source_tag,
                    dwt_min_tonnes=dwt_min,
                    dwt_max_tonnes=dwt_max,
                    laden_draft_min_m=_number(record, "laden_draft_min_m"),
                    laden_draft_max_m=_number(record, "laden_draft_max_m"),
                )
            )
        except (KeyError, TypeError, ValueError, ConfigurationError) as error:
            raise ConfigurationError(f"Invalid vessel record {index}.") from error
    return tuple(vessels)


def load_port_constraints(path: str | Path | None = None) -> tuple[PortConstraint, ...]:
    """Load typed port/berth records without inferring limits from published values."""
    document = load_config(path or SPRINT3_CONFIG_DIR / "port_berth_constraints.toml")
    ports: list[PortConstraint] = []
    for index, record in enumerate(document.records):
        try:
            verification, source_tag = _source_fields(record)
            berth_name_value = _optional_value(record, "berth")
            berth: BerthSpec | None = None
            if berth_name_value is not None:
                berth_name = str(berth_name_value)
                berth = BerthSpec(
                    berth_id=str(record.get("berth_id") or berth_name),
                    berth_name=berth_name,
                    max_loa_m=_number(record, "berth_loa_m"),
                    max_beam_m=_number(record, "max_beam_m"),
                    allowed_commodities=_string_set(record, "allowed_commodities"),
                    berth_type=(
                        str(record["berth_type"])
                        if _optional_value(record, "berth_type") is not None
                        else None
                    ),
                    provenance=_provenance(record),
                    verification_status=verification,
                    source_tag=source_tag,
                    allowed_vessel_classes=_string_set(record, "allowed_vessel_classes"),
                    design_draft_m=_number(record, "published_design_draft_m"),
                    present_depth_m=_number(record, "published_present_depth_m"),
                    reference_draft_m=_number(record, "published_reference_draft_m"),
                    design_max_dwt_tonnes=_number(
                        record, "published_design_max_dwt_tonnes"
                    ),
                )
            port_name = str(record["port"])
            ports.append(
                PortConstraint(
                    port_id=str(record.get("port_id") or port_name),
                    port_name=port_name,
                    max_draft_m=_number(record, "allowable_draft_m"),
                    berth=berth,
                    provenance=_provenance(record),
                    verification_status=verification,
                    source_tag=source_tag,
                    max_dwt_tonnes=_number(record, "max_dwt_tonnes"),
                    requires_tide_window=record.get("requires_tide_window"),
                )
            )
        except (KeyError, TypeError, ValueError, ConfigurationError) as error:
            raise ConfigurationError(f"Invalid port/berth record {index}.") from error
    return tuple(ports)


def load_tide_windows(path: str | Path | None = None) -> tuple[TideWindow, ...]:
    """Load complete tide records; the empty template remains empty."""
    document = load_config(
        path or SPRINT3_CONFIG_DIR / "tide_windows.toml",
        allow_template=True,
    )
    windows: list[TideWindow] = []
    for index, record in enumerate(document.records):
        try:
            verification, source_tag = _source_fields(record)
            starts_at = record["starts_at"]
            ends_at = record["ends_at"]
            if not isinstance(starts_at, datetime) or not isinstance(ends_at, datetime):
                raise ConfigurationError("Tide window requires datetime starts_at and ends_at.")
            windows.append(
                TideWindow(
                    window_id=str(record["window_id"]),
                    port_id=str(record["port_id"]),
                    berth_id=(
                        str(record["berth_id"])
                        if record.get("berth_id") is not None
                        else None
                    ),
                    starts_at=starts_at,
                    ends_at=ends_at,
                    tide_type=str(record["tide_type"]),
                    allowable_draft_m=_number(record, "allowable_draft_m"),
                    datum=str(record["datum"]),
                    provenance=_provenance(record),
                    verification_status=verification,
                    source_tag=source_tag,
                )
            )
        except (KeyError, TypeError, ValueError, ConfigurationError) as error:
            raise ConfigurationError(f"Invalid tide-window record {index}.") from error
    return tuple(windows)

def load_config(path: str | Path, *, allow_template: bool = False) -> ConfigurationDocument:
    """Load a TOML document; template-only files require explicit opt-in."""
    config_path = Path(path)
    try:
        with config_path.open("rb") as stream:
            raw = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ConfigurationError(f"Could not load configuration: {config_path}") from error

    if not isinstance(raw.get("schema_version"), int) or raw["schema_version"] < 1:
        raise ConfigurationError("schema_version must be a positive integer.")
    try:
        status = DataStatus(raw["data_status"])
    except (KeyError, ValueError, TypeError) as error:
        raise ConfigurationError("data_status must be a recognized provenance status.") from error
    if status is DataStatus.TEMPLATE_ONLY and not allow_template:
        raise ConfigurationError("Template-only configuration cannot be used as runtime input.")

    allowed_raw = raw.get("allowed_record_statuses")
    allowed_statuses = None
    if allowed_raw is not None:
        if not isinstance(allowed_raw, list):
            raise ConfigurationError("allowed_record_statuses must be an array.")
        try:
            allowed_statuses = {DataStatus(item) for item in allowed_raw}
        except (ValueError, TypeError) as error:
            raise ConfigurationError(
                "allowed_record_statuses contains an unrecognized status."
            ) from error
        if DataStatus.TEMPLATE_ONLY in allowed_statuses:
            raise ConfigurationError("template_only is not a record data status.")

    records = raw.get("records")
    if not isinstance(records, list) or any(not isinstance(item, dict) for item in records):
        raise ConfigurationError("records must be an array of tables.")
    for index, record in enumerate(records):
        try:
            record_status = DataStatus(record["data_status"])
        except (KeyError, ValueError, TypeError) as error:
            raise ConfigurationError(
                f"Record {index} must have a recognized data_status."
            ) from error
        if allowed_statuses is not None and record_status not in allowed_statuses:
            raise ConfigurationError(
                f"Record {index} has a data_status not allowed by this document."
            )
        if not isinstance(record.get("source_reference"), str) or not record["source_reference"].strip():
            raise ConfigurationError(f"Record {index} must include source_reference.")

    return ConfigurationDocument(
        schema_version=raw["schema_version"],
        data_status=status,
        records=tuple(records),
        path=config_path,
    )


def require_usable_config(
    document: ConfigurationDocument,
    *,
    allowed_statuses: AbstractSet[DataStatus],
) -> None:
    """Reject empty documents and statuses not explicitly approved by the caller."""
    if document.data_status not in allowed_statuses:
        raise ConfigurationError(
            f"Configuration status {document.data_status.value!r} is not approved."
        )
    if not document.records:
        raise ConfigurationError("Configuration has no records.")


def records_as_mappings(document: ConfigurationDocument) -> tuple[Mapping[str, object], ...]:
    """Expose the already validated records without supplying defaults."""
    return document.records
