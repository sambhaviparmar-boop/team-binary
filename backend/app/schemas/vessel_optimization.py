from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator

from sprint3.optimization.cargo_request.schemas import WeightBasis

RequestId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
VesselId = Literal["synthetic-supramax", "synthetic-panamax", "synthetic-capesize", "synthetic-handymax"]
Commodity = Literal["coking_coal", "thermal_coal"]
PortId = Literal["synthetic-paradip", "synthetic-haldia", "synthetic-dhamra", "synthetic-visakhapatnam"]
BerthId = Literal[
    "synthetic-paradip-coal", "synthetic-haldia-coal", "synthetic-dhamra-coal", "synthetic-visakhapatnam-coal"
]
PORT_BERTH = {
    "synthetic-paradip": "synthetic-paradip-coal",
    "synthetic-haldia": "synthetic-haldia-coal",
    "synthetic-dhamra": "synthetic-dhamra-coal",
    "synthetic-visakhapatnam": "synthetic-visakhapatnam-coal",
}
DEFAULT_VESSEL_IDS: tuple[VesselId, ...] = (
    "synthetic-supramax", "synthetic-panamax", "synthetic-capesize"
)
BookingOffset = Literal[0, 30, 60]


def calendar_date(value: object) -> date:
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if parsed.isoformat() == value:
                return parsed
    raise ValueError("Enter a calendar date as YYYY-MM-DD.")


CalendarDate = Annotated[date, BeforeValidator(calendar_date)]


class BookingSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_offsets: list[BookingOffset] = Field(default_factory=lambda: [0, 30, 60], min_length=1)
    use_synthetic_haldia_tides: bool = Field(default=False, strict=True)

    @field_validator("booking_offsets", mode="before")
    @classmethod
    def distinct_offsets(cls, values):
        if isinstance(values, list) and any(type(value) is not int or value not in (0, 30, 60) for value in values):
            raise ValueError("Select only 0, 30 or 60 days.")
        if isinstance(values, list) and len(values) != len(set(values)):
            raise ValueError("Booking options must be unique.")
        return values

class CargoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cargo_request_id: RequestId
    quantity_tonnes: float = Field(gt=0, strict=True, allow_inf_nan=False)
    commodity: Commodity
    weight_basis: WeightBasis
    moisture_percent: float = Field(
        ge=0, lt=100, strict=True, allow_inf_nan=False,
        description="Required for both bases: capacity uses WMT and freight uses DMT.",
    )


class PlanningOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transportation_context: Literal["haldia-lighterage", "dhamra-transshipment"] | None = None
    destination_port_id: PortId = "synthetic-paradip"
    vessel_ids: list[VesselId] = Field(
        default_factory=lambda: list(DEFAULT_VESSEL_IDS), min_length=1
    )
    berth_ids: list[BerthId] | None = Field(default=None, min_length=1, max_length=1)

    @model_validator(mode="after")
    def matching_berth(self):
        if self.berth_ids is not None and any(
            berth != PORT_BERTH.get(self.destination_port_id) for berth in self.berth_ids
        ):
            raise ValueError("Selected berth does not belong to the destination port.")
        return self

    @field_validator("vessel_ids")
    @classmethod
    def unique_ids(cls, ids: list[str]) -> list[str]:
        if len(ids) != len(set(ids)):
            raise ValueError("Candidate IDs must be unique.")
        return ids


class VesselOptimizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: RequestId
    as_of: CalendarDate
    cargo: CargoInput
    mode: Literal["deterministic", "transportation", "stochastic"] = "deterministic"
    booking_schedule: BookingSchedule | None = None
    delivery_deadline: CalendarDate | None = None
    planning: PlanningOptions = Field(default_factory=PlanningOptions)

    @model_validator(mode="after")
    def supported_context(self):
        if self.booking_schedule is not None and self.mode != "stochastic":
            raise ValueError("Booking options apply only to stochastic booking.")
        if (self.booking_schedule and self.booking_schedule.use_synthetic_haldia_tides
                and self.planning.destination_port_id != "synthetic-haldia"):
            raise ValueError("The synthetic Haldia tide option applies only to Haldia.")
        if self.planning.transportation_context and self.mode != "transportation":
            raise ValueError("Transportation contexts require deterministic transportation.")
        if self.planning.transportation_context and self.planning.destination_port_id != "synthetic-haldia":
            raise ValueError("Transportation contexts require final destination Haldia.")
        return self
