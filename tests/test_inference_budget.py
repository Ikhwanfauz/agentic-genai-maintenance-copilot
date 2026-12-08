from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.schemas.inference_budget import BudgetPolicy, ReservationRequest
from app.services.inference_budget import BudgetReservations, BudgetUnavailable


def synthetic_policy():
    return BudgetPolicy(
        scope="synthetic-budget",
        version="synthetic-v1",
        per_run_usd=Decimal("0.25"),
        daily_usd=Decimal("1.00"),
        lease_seconds=30,
    )


def synthetic_request(amount):
    return ReservationRequest(
        run_id=str(uuid4()),
        task_id=str(uuid4()),
        profile_version="synthetic-price-v1",
        amount_usd=amount,
        input_token_bound=200,
        output_token_cap=100,
    )


@pytest.mark.parametrize(
    "amount", [Decimal(0), Decimal("-0.01"), Decimal("NaN"), Decimal("1e-13"), 0.25]
)
def test_budget_amount_rejects_invalid_or_implicitly_rounded_values(amount):
    with pytest.raises(ValidationError):
        synthetic_request(amount)


def test_missing_policy_does_not_open_a_database_session():
    factory = Mock()
    service = BudgetReservations(factory, None, Settings(_env_file=None))
    with pytest.raises(BudgetUnavailable, match="explicit inference budget policy"):
        service.reserve(synthetic_request(Decimal("0.10")), "investigation")
    factory.assert_not_called()


def test_connection_failure_returns_no_dispatch_authorization():
    unavailable = OperationalError("unavailable", {}, RuntimeError("synthetic outage"))
    service = BudgetReservations(
        Mock(side_effect=unavailable), synthetic_policy(), Settings(_env_file=None)
    )
    with pytest.raises(BudgetUnavailable, match="could not be confirmed"):
        service.authorize_dispatch(str(uuid4()), str(uuid4()))
