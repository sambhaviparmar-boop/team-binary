"""Read-only, provenance-preserving reference-data access."""

import csv
from datetime import datetime
from pathlib import Path
from typing import Mapping, Protocol, Sequence

from sprint3.optimization.reference_data.config import (
    SPRINT3_CONFIG_DIR,
    load_port_constraints,
    load_tide_windows,
    load_vessel_specs,
)
from sprint3.optimization.supporting_modules.research_datasets import METADATA
from sprint3.optimization.cargo_request.schemas import (
    DataStatus,
    MissingRequiredDataError,
    ValidationMode,
)


class ReferenceDataLoader(Protocol):
    def load_snapshot(
        self,
        *,
        as_of: datetime,
        entity_ids: Sequence[str],
    ) -> Mapping[str, object]: ...


class TomlReferenceDataLoader:
    """Load only local TOML references; this implementation never writes."""

    def __init__(
        self,
        config_dir: str | Path = SPRINT3_CONFIG_DIR,
        *,
        mode: ValidationMode = ValidationMode.DEVELOPMENT,
    ) -> None:
        self.config_dir = Path(config_dir)
        try:
            self.mode = ValidationMode(mode)
        except ValueError as error:
            raise ValueError("mode must be development or operational.") from error

    def load_snapshot(
        self,
        *,
        as_of: datetime,
        entity_ids: Sequence[str] = (),
    ) -> Mapping[str, object]:
        if not isinstance(as_of, datetime):
            raise ValueError("as_of must be a datetime.")
        vessels = load_vessel_specs(self.config_dir / "vessel_specs.toml")
        ports = load_port_constraints(self.config_dir / "port_berth_constraints.toml")
        tide_windows = load_tide_windows(self.config_dir / "tide_windows.toml")

        requested = frozenset(entity_ids)
        if requested:
            vessels = tuple(v for v in vessels if v.vessel_id in requested)
            ports = tuple(
                p
                for p in ports
                if p.port_id in requested
                or (p.berth is not None and p.berth.berth_id in requested)
            )
            tide_windows = tuple(
                w for w in tide_windows if w.port_id in requested or w.window_id in requested
            )
            found = {
                *(v.vessel_id for v in vessels),
                *(p.port_id for p in ports),
                *(p.berth.berth_id for p in ports if p.berth is not None),
                *(w.window_id for w in tide_windows),
                *(w.port_id for w in tide_windows),
            }
            missing = tuple(sorted(requested - found))
            if missing:
                raise MissingRequiredDataError(tuple(f"entity:{item}" for item in missing))

        if self.mode is ValidationMode.OPERATIONAL:
            issues = self._operational_issues(
                vessels, ports, tide_windows, as_of.date()
            )
            if issues:
                raise MissingRequiredDataError(tuple(issues))

        return {
            "as_of": as_of,
            "validation_mode": self.mode,
            "vessels": vessels,
            "ports": ports,
            "tide_windows": tide_windows,
        }

    @staticmethod
    def _operational_issues(
        vessels, ports, tide_windows, as_of_date
    ) -> tuple[str, ...]:
        issues: list[str] = []
        for vessel in vessels:
            prefix = f"vessel:{vessel.vessel_id}"
            if (
                vessel.provenance.data_status is not DataStatus.VERIFIED
                or vessel.verification_status != "verified"
                or vessel.source_tag != "verified"
            ):
                issues.append(f"{prefix}:verified provenance")
            if vessel.provenance.effective_from is None or vessel.provenance.effective_to is None:
                issues.append(f"{prefix}:effective dates")
            elif not (
                vessel.provenance.effective_from
                <= as_of_date
                <= vessel.provenance.effective_to
            ):
                issues.append(f"{prefix}:not effective on as_of date")
            for field in (
                "dwt_tonnes",
                "usable_cargo_capacity_tonnes",
                "loa_m",
                "beam_m",
                "light_draft_m",
                "laden_draft_m",
                "speed_knots",
            ):
                if getattr(vessel, field) is None:
                    issues.append(f"{prefix}:{field}")

        for port in ports:
            prefix = f"port:{port.port_id}"
            if (
                port.provenance.data_status is not DataStatus.VERIFIED
                or port.verification_status != "verified"
                or port.source_tag != "verified"
            ):
                issues.append(f"{prefix}:verified provenance")
            if port.provenance.effective_from is None or port.provenance.effective_to is None:
                issues.append(f"{prefix}:effective dates")
            elif not (
                port.provenance.effective_from
                <= as_of_date
                <= port.provenance.effective_to
            ):
                issues.append(f"{prefix}:not effective on as_of date")
            if port.requires_tide_window is None:
                issues.append(f"{prefix}:requires_tide_window")
            elif port.requires_tide_window and not any(
                window.port_id == port.port_id
                and window.starts_at.date() <= as_of_date <= window.ends_at.date()
                for window in tide_windows
            ):
                issues.append(f"{prefix}:effective tide window")
            if port.max_draft_m is None and not port.requires_tide_window:
                issues.append(f"{prefix}:max_draft_m")
            if port.berth is None:
                issues.append(f"{prefix}:berth")
                continue
            berth = port.berth
            if (
                berth.provenance.data_status is not DataStatus.VERIFIED
                or berth.verification_status != "verified"
                or berth.source_tag != "verified"
            ):
                issues.append(f"berth:{berth.berth_id}:verified provenance")
            if berth.provenance.effective_from is None or berth.provenance.effective_to is None:
                issues.append(f"berth:{berth.berth_id}:effective dates")
            elif not (
                berth.provenance.effective_from
                <= as_of_date
                <= berth.provenance.effective_to
            ):
                issues.append(f"berth:{berth.berth_id}:not effective on as_of date")
            for field in ("max_loa_m", "max_beam_m", "allowed_commodities"):
                if getattr(berth, field) is None:
                    issues.append(f"berth:{berth.berth_id}:{field}")
        for window in tide_windows:
            if (
                window.provenance.data_status is not DataStatus.VERIFIED
                or window.verification_status != "verified"
                or window.source_tag != "verified"
            ):
                issues.append(f"tide:{window.window_id}:verified provenance")
            if window.allowable_draft_m is None:
                issues.append(f"tide:{window.window_id}:allowable_draft_m")
            if window.provenance.effective_from is None or window.provenance.effective_to is None:
                issues.append(f"tide:{window.window_id}:effective dates")
        return tuple(issues)


class ResearchDatasetLoader:
    """Explicit read-only access; research rows never become solver VesselSpecs."""

    def __init__(self, directory: str | Path, *, mode: ValidationMode) -> None:
        self.directory = Path(directory)
        self.mode = ValidationMode(mode)

    def load_vessels(self) -> tuple[Mapping[str, str], ...]:
        return self._load("vessels_bulk_cleaned.csv", "imo")

    def load_demurrage_rates(self) -> tuple[Mapping[str, str], ...]:
        return self._load("demurrage_rates_derived.csv", "demurrage_id")

    def load_lighterage_references(self) -> tuple[Mapping[str, str], ...]:
        """Inspect published components, not eligible cost parameters."""
        self._require_development()
        with (self.directory / "lighterage_costs_reference.csv").open(newline="", encoding="utf-8") as stream:
            rows = tuple(csv.DictReader(stream, strict=True))
        required = ("port", "service_type", "rate", "rate_unit", "currency", "source_url", "verification_status")
        for row in rows:
            if (None in row or None in row.values() or not all(row.get(field) for field in required)
                    or row.get("data_classification") != "research_only"
                    or row["verification_status"] != "publication_checked_applicability_unverified"):
                raise ValueError("Malformed lighterage research reference or missing provenance.")
        return rows

    def _require_development(self) -> None:
        if self.mode is not ValidationMode.DEVELOPMENT:
            raise ValueError("Unverified research datasets are unavailable in operational mode.")

    def _load(self, filename: str, identifier: str) -> tuple[Mapping[str, str], ...]:
        self._require_development()
        with (self.directory / filename).open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream, strict=True)
            required = {identifier, "source_reference", *METADATA}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError(f"{filename}: missing research identifiers or provenance fields.")
            rows = tuple(reader)
        for row in rows:
            if (
                None in row or None in row.values() or not row[identifier] or not row["source_reference"]
                or any(row[key] != value for key, value in METADATA.items())
            ):
                raise ValueError(f"{filename}: malformed row or invalid research provenance.")
        return rows
