import asyncio
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI

from app import main
from app.agent.postgres_checkpoint import PostgresAgentGraph


def test_empty_queue_waits_for_new_work_and_stops_without_another_read(monkeypatch):
    async def exercise():
        wake = asyncio.Event()
        stop = asyncio.Event()
        first_read = asyncio.Event()
        settled = asyncio.Event()
        calls = []
        now = datetime.now(UTC)
        pending = []

        async def invoke(function, *args):
            return function(*args)

        def schedule(_session):
            calls.append("read")
            first_read.set()
            return list(pending)

        def reconcile(_session, _graph, run_id):
            calls.append(run_id)
            settled.set()

        monkeypatch.setattr(main, "approval_schedule", schedule)
        monkeypatch.setattr(main, "run_in_threadpool", invoke)
        monkeypatch.setattr(main, "get_application_graph", lambda _: PostgresAgentGraph(None, ""))
        monkeypatch.setattr(main, "reconcile_one", reconcile)

        worker = asyncio.create_task(main.reconcile_offline_approvals(FastAPI(), stop, wake))
        try:
            await asyncio.wait_for(first_read.wait(), 1)
            await asyncio.sleep(0.03)
            assert calls == ["read"]
            pending.append(("run", now - timedelta(seconds=1)))
            wake.set()
            await asyncio.wait_for(settled.wait(), 1)
            assert calls == ["read", "read", "run"]
        finally:
            stop.set()
            wake.set()
            await asyncio.wait_for(worker, 1)
        assert calls == ["read", "read", "run"]

    asyncio.run(exercise())
