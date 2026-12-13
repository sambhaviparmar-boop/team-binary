import pytest

from sprint3.optimization.cost_and_uncertainty.cost_calculator import (
    ExpectedValuePolicyRequiredError,
    require_expected_value_policy,
)
from sprint3.optimization.cargo_request.schemas import MissingRequiredDataError
from sprint3.optimization.physical_feasibility.vessel_intake import require_fields


def test_vessel_intake_reports_missing_mandatory_fields():
    with pytest.raises(MissingRequiredDataError) as error:
        require_fields({"vessel_class": "Panamax"}, ("loa_m", "max_draft_m"))
    assert error.value.missing_fields == ("loa_m", "max_draft_m")


def test_empty_expected_value_policy_is_rejected():
    with pytest.raises(ExpectedValuePolicyRequiredError):
        require_expected_value_policy(None)
