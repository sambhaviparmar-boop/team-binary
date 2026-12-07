import pytest

from optimization.cost_calculator import (
    ExpectedValuePolicyRequiredError,
    require_expected_value_policy,
)
from optimization.schemas import MissingRequiredDataError
from optimization.vessel_intake import require_fields


def test_vessel_intake_reports_missing_mandatory_fields():
    with pytest.raises(MissingRequiredDataError) as error:
        require_fields({"vessel_class": "Panamax"}, ("loa_m", "max_draft_m"))
    assert error.value.missing_fields == ("loa_m", "max_draft_m")


def test_empty_expected_value_policy_is_rejected():
    with pytest.raises(ExpectedValuePolicyRequiredError):
        require_expected_value_policy(None)
