from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.seed import EXPECTED_COUNTS, SeedSummary, seed_database
from app.models import Approval, Asset, WorkOrder
from app.models.enums import ApprovalDecision, WorkOrderPriority, WorkOrderStatus


def test_seed_database_is_complete_and_idempotent() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    reference_time = datetime(2026, 8, 19, tzinfo=UTC)

    with Session(engine, expire_on_commit=False) as database_session:
        first_result = seed_database(
            database_session,
            reference_time,
        )
        second_result = seed_database(
            database_session,
            reference_time,
        )

    assert first_result.seeded is True
    assert second_result.seeded is False

    assert first_result.assets == EXPECTED_COUNTS["assets"]
    assert first_result.maintenance_records == EXPECTED_COUNTS["maintenance_records"]
    assert first_result.sensor_readings == EXPECTED_COUNTS["sensor_readings"]
    assert first_result.work_orders == EXPECTED_COUNTS["work_orders"]
    assert first_result.approvals == EXPECTED_COUNTS["approvals"]

    assert second_result == SeedSummary(
        seeded=False,
        assets=EXPECTED_COUNTS["assets"],
        maintenance_records=EXPECTED_COUNTS["maintenance_records"],
        sensor_readings=EXPECTED_COUNTS["sensor_readings"],
        work_orders=EXPECTED_COUNTS["work_orders"],
        approvals=EXPECTED_COUNTS["approvals"],
    )


def test_seed_rerun_preserves_added_work_order_and_approval() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    reference_time = datetime(2026, 8, 19, tzinfo=UTC)

    with Session(engine) as database_session:
        seed_database(database_session, reference_time)
        asset = database_session.scalar(select(Asset).where(Asset.asset_code == "P-101"))
        work_order = WorkOrder(
            asset=asset,
            work_order_number="WO-EXTRA-01",
            title="Additional inspection",
            description="Inspect the synthetic pump.",
            priority=WorkOrderPriority.HIGH,
            status=WorkOrderStatus.PENDING_APPROVAL,
            proposed_by="synthetic-supervisor",
            idempotency_key="new-synthetic-work-order",
        )
        approval = Approval(
            work_order=work_order,
            request_version=1,
            decision=ApprovalDecision.PENDING,
            requested_by="synthetic-supervisor",
        )
        database_session.add(approval)
        database_session.commit()
        approval_id = approval.id

    with Session(engine) as database_session:
        summary = seed_database(database_session, reference_time)

        assert summary.seeded is False
        assert summary.work_orders == EXPECTED_COUNTS["work_orders"] + 1
        assert summary.approvals == EXPECTED_COUNTS["approvals"] + 1
        assert (
            database_session.get(Approval, approval_id).work_order.title == "Additional inspection"
        )


def test_seed_rejects_incomplete_reference_data_without_overwriting() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    reference_time = datetime(2026, 8, 19, tzinfo=UTC)

    with Session(engine) as database_session:
        seed_database(database_session, reference_time)
        asset = database_session.scalar(select(Asset).where(Asset.asset_code == "M-101"))
        asset.asset_code = "M-199"
        database_session.delete(asset.maintenance_records[0])
        database_session.commit()

        with pytest.raises(RuntimeError, match="incomplete reference data"):
            seed_database(database_session, reference_time)
        assert database_session.get(Asset, asset.id).asset_code == "M-199"
