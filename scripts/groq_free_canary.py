"""Explicitly armed, single-use Groq canary with a local mock transport only."""

import argparse
import json
import logging
import os
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Event, Lock

import httpx
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.graph import END, START, StateGraph
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.agent.evidence import collect_tool_evidence
from app.agent.graph import route_grounded_diagnosis_to_proposal
from app.agent.postgres_checkpoint import PostgresAgentGraph, postgres_checkpoint_is_ready
from app.agent.state import AgentState, create_initial_state
from app.agent.synthesis import bind_diagnosis_output, create_synthesize_diagnosis_node
from app.agent.tool_binding import bind_investigation_tools
from app.core.config import Settings
from app.core.privacy import minimize_payload
from app.llm.groq_wire import GROQ_CHAT_URL, GROQ_MODEL, GROQ_TIER, diagnosis_response_format
from app.llm.provider import create_chat_model
from app.llm.usage import capture_response
from app.models.agent_log import AgentRun
from app.models.inference_budget import InferenceBudgetReservation
from app.models.model_usage import ModelCallAttempt
from app.models.principal import Principal
from app.models.work_order import WorkOrder
from app.schemas.asset import AssetDetailsInput
from app.schemas.diagnosis import InvestigationOutcome
from app.schemas.inference_budget import (
    CANARY_ASSET_CODE,
    CANARY_TOOL_NAME,
    BudgetPolicy,
    GuardedInferenceProfile,
    SyntheticCanaryPermit,
)
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.schemas.observability import ToolCallRecordInput
from app.services.guarded_inference import GuardedInference
from app.services.observability import record_tool_call
from app.tools.asset import get_asset_details

MAX_SENDS = 2
INPUT_BOUND = 3072
OUTPUT_CAP = 512
TOTAL_RESERVED_TOKENS = 7168
MOCK_FRAMING_TOKENS = 256
MAX_BODY_BYTES = 3 * (INPUT_BOUND - MOCK_FRAMING_TOKENS)
ASSET_CODE = CANARY_ASSET_CODE
TOOL_NAME = CANARY_TOOL_NAME
QUESTION = "Check the synthetic pump's identity."
PRICE_VERSION = "synthetic-groq-canary-v1"
POLICY = BudgetPolicy(
    scope=PRICE_VERSION,
    version=PRICE_VERSION,
    per_run_usd=Decimal("0.01"),
    daily_usd=Decimal("0.01"),
    lease_seconds=60,
)


class CanaryDenied(RuntimeError):
    """A local canary proof or boundary check failed."""


class CanaryFixture:
    """Final mock boundary. Each stage can consume one slot in this process."""

    def __init__(self, *, armed: bool = False):
        self.armed = Event()
        if armed:
            self.armed.set()
        self.lock = Lock()
        self.receipts: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if not self.lock.acquire(blocking=False):
            raise CanaryDenied("Concurrent canary dispatch denied.")
        try:
            return self._reply(request)
        finally:
            self.lock.release()

    def _reply(self, request: httpx.Request) -> httpx.Response:
        slot = len(self.receipts)
        if (
            not self.armed.is_set()
            or slot >= MAX_SENDS
            or (slot + 1) * (INPUT_BOUND + OUTPUT_CAP) > TOTAL_RESERVED_TOKENS
            or request.method != "POST"
            or str(request.url) != GROQ_CHAT_URL
            or len(request.content) > MAX_BODY_BYTES
        ):
            raise CanaryDenied("Final canary dispatch denied.")
        payload = json.loads(request.content)
        if (
            payload.get("model") != GROQ_MODEL
            or payload.get("service_tier") != GROQ_TIER
            or payload.get("reasoning_effort") != "low"
            or payload.get("include_reasoning") is not False
            or payload.get("stream") is not False
            or payload.get("max_completion_tokens") != OUTPUT_CAP
        ):
            raise CanaryDenied("Canary wire request differs from the approved fixture.")

        if slot == 0:
            tools = payload.get("tools", [])
            if (
                [tool.get("function", {}).get("name") for tool in tools] != [TOOL_NAME]
                or payload.get("parallel_tool_calls") is not False
                or "response_format" in payload
            ):
                raise CanaryDenied("Stage A requires one local tool declaration.")
            finish_reason = "tool_calls"
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "canary-tool",
                        "type": "function",
                        "function": {
                            "name": TOOL_NAME,
                            "arguments": json.dumps({"asset_code": ASSET_CODE}),
                        },
                    }
                ],
            }
        else:
            if "tools" in payload or payload.get("response_format") != diagnosis_response_format():
                raise CanaryDenied("Stage B requires the exact strict diagnosis schema.")
            finish_reason = "stop"
            message = {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "asset_code": ASSET_CODE,
                        "outcome": "insufficient_evidence",
                        "summary": "Asset identity alone cannot support a diagnosis.",
                        "confidence": "low",
                        "confidence_rationale": "Only asset details were retrieved.",
                        "likely_causes": [],
                        "evidence": [],
                        "recommended_actions": [],
                        "safety_notes": ["Obtain engineering and sensor evidence."],
                        "abstention_reason": "Engineering and sensor evidence is missing.",
                    }
                ),
            }
        # This deterministic simulator counts the complete serialized body plus mock framing.
        # The conversion is specific to the fixture and provides no provider token guarantee.
        mock_input = (len(request.content) + 2) // 3 + MOCK_FRAMING_TOKENS
        mock_output = 64
        self.receipts.append(
            {
                "stage": "tool_call" if slot == 0 else "strict_diagnosis",
                "request_bytes": len(request.content),
                "mock_input_tokens": mock_input,
                "mock_completion_tokens": mock_output,
            }
        )
        return httpx.Response(
            200,
            json={
                "id": f"synthetic-canary-{slot + 1}",
                "created": 0,
                "object": "chat.completion",
                "model": GROQ_MODEL,
                "service_tier": GROQ_TIER,
                "choices": [{"index": 0, "finish_reason": finish_reason, "message": message}],
                "usage": {
                    "prompt_tokens": mock_input,
                    "completion_tokens": mock_output,
                    "total_tokens": mock_input + mock_output,
                },
            },
        )


def _verified_scratch_identity() -> Engine:
    url = make_url(os.environ["GROQ_CANARY_SCRATCH_URL"])
    fingerprint = tuple(
        os.environ[f"GROQ_CANARY_{field}"] for field in ("CLUSTER", "OID", "MARKER")
    )
    cluster, oid, marker = fingerprint
    if (
        (url.drivername, url.host, url.port, url.username)
        != ("postgresql+psycopg", "127.0.0.1", 15432, "maintenance_v2_canary")
        or url.query
        or not url.password
        or not re.fullmatch(r"maintenance_copilot_v2_canary_[0-9a-f]{8}", url.database or "")
        or not re.fullmatch(r"[0-9]+", cluster)
        or not re.fullmatch(r"[0-9]+", oid)
        or not re.fullmatch(r"groq-canary:[0-9a-f]{32}", marker)
    ):
        raise CanaryDenied("Disposable PostgreSQL target required.")
    engine = create_engine(url, connect_args={"connect_timeout": 3}, hide_parameters=True)
    try:
        with engine.connect() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            actual = db.execute(
                text(
                    "SELECT current_database(), current_user, host(inet_server_addr()),"
                    "inet_server_port(), "
                    "system_identifier::text,oid::text,shobj_description(oid,'pg_database') "
                    "FROM pg_control_system() CROSS JOIN pg_database "
                    "WHERE datname=current_database()"
                )
            ).one()
            if actual != (url.database, url.username, url.host, url.port, *fingerprint):
                raise CanaryDenied("Disposable PostgreSQL identity mismatch.")
    except BaseException:
        engine.dispose()
        raise
    return engine


def verified_engine() -> Engine:
    engine = _verified_scratch_identity()
    try:
        with engine.connect() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            revisions = db.execute(text("SELECT version_num FROM alembic_version")).all()
            if revisions != [("2ad6f90ce481",)]:
                raise CanaryDenied("Expected scratch schema is unavailable.")
        if not postgres_checkpoint_is_ready(engine.url.render_as_string(hide_password=False)):
            raise CanaryDenied("Scratch checkpoint storage is unavailable.")
    except BaseException:
        engine.dispose()
        raise
    return engine


def _settings(today: date, scope: str) -> Settings:
    price = PriceProfile(
        version=PRICE_VERSION,
        effective_on=today,
        source="https://console.groq.com/docs/models",
        provider="groq",
        model=GROQ_MODEL,
        tier=GROQ_TIER,
        input_usd_per_million=Decimal(1),
        output_usd_per_million=Decimal(1),
        cache_read_usd_per_million=Decimal(1),
        cache_write_usd_per_million=Decimal(0),
        cache_write_mode="surcharge",
    )
    return Settings(
        _env_file=None,
        app_env="test",
        llm_provider="groq",
        llm_model=GROQ_MODEL,
        llm_reasoning_effort="low",
        groq_api_key=SecretStr("offline-canary-placeholder"),
        llm_price_profiles=[price],
        llm_budget_policy=POLICY.model_copy(update={"scope": scope}),
        llm_guarded_profile=GuardedInferenceProfile(
            price_version=PRICE_VERSION,
            approval_through=today,
            input_token_ceiling=INPUT_BOUND,
            output_token_cap=OUTPUT_CAP,
            max_request_bytes=MAX_BODY_BYTES,
            inference_deadline_seconds=60,
        ),
    )


def run_canary(*, synthetic: bool = False) -> dict:
    if not synthetic:
        raise CanaryDenied("Explicit synthetic enablement is required.")
    if "GROQ_API_KEY" in os.environ:
        raise CanaryDenied("Remove GROQ_API_KEY from the offline runner environment.")
    raw_permit = os.getenv("GROQ_CANARY_PERMIT_JSON")
    if not raw_permit:
        raise CanaryDenied("A pre-provisioned synthetic canary permit is required.")
    permit = SyntheticCanaryPermit.model_validate_json(raw_permit)
    if not permit.enabled or datetime.now(UTC) >= min(
        permit.expires_at, permit.quota_window_ends_at
    ):
        raise CanaryDenied("Synthetic canary permit is disabled or expired.")
    engine = verified_engine()
    try:
        return _run_verified(engine, permit)
    finally:
        engine.dispose()


def _run_verified(engine: Engine, permit: SyntheticCanaryPermit) -> dict:
    sessions = sessionmaker(engine)
    today = datetime.now(UTC).date()
    settings = _settings(today, permit.scope)
    run_id = permit.run_id
    state = create_initial_state(QUESTION, ASSET_CODE, max_iterations=2, run_id=run_id)
    with sessions() as db:
        owners = db.scalars(
            select(Principal.id).where(
                Principal.issuer == "synthetic-canary",
                Principal.role == "operator",
                Principal.active.is_(True),
            )
        ).all()
        if len(owners) != 1 or db.scalar(select(WorkOrder.id).limit(1)) is not None:
            raise CanaryDenied("Expected a pre-provisioned synthetic owner and no work orders.")

    def lookup(asset_code: str) -> dict:
        if asset_code != ASSET_CODE:
            raise CanaryDenied("Canary asset scope mismatch.")
        with sessions() as db:
            return minimize_payload(
                get_asset_details(db, AssetDetailsInput(asset_code=asset_code)).model_dump(
                    mode="json"
                )
            )

    tool = canary_tool(lookup)
    fixture = CanaryFixture(armed=True)
    guard = GuardedInference(
        settings,
        sessions,
        httpx.MockTransport(fixture),
        groq_tools=(convert_to_openai_tool(tool),),
        canary_permit=permit,
    )
    guard.budget.claim_canary_run(
        AgentRun(
            id=run_id,
            thread_id=run_id,
            owner_id=owners[0],
            checkpoint_backend="postgres",
            usage_accounting_version=COUNTER_VERSION,
            user_query=QUESTION,
        )
    )
    try:
        with httpx.Client(
            transport=guard,
            follow_redirects=False,
            trust_env=False,
            event_hooks={"response": [capture_response]},
        ) as client:
            model = create_chat_model(settings, http_client=client, guarded=guard.approved())
            tool_model = bind_investigation_tools(model, [tool])

            def investigate(current: AgentState) -> dict:
                reply = guard.invoke(run_id, "investigation", tool_model, current["messages"])
                if not isinstance(reply, AIMessage) or len(reply.tool_calls) != 1:
                    raise CanaryDenied("Expected exactly one local tool call.")
                call = reply.tool_calls[0]
                args = call["args"]
                if (
                    call["name"] != TOOL_NAME
                    or args != {"asset_code": ASSET_CODE}
                    or not call["id"]
                ):
                    raise CanaryDenied("Canary tool arguments were not authorized.")
                started = datetime.now(UTC)
                payload = tool.invoke(args)
                result = ToolMessage(
                    name=TOOL_NAME, tool_call_id=call["id"], content=json.dumps(payload)
                )
                evidence = collect_tool_evidence(result)
                if len(evidence) != 1 or evidence[0].asset_code != ASSET_CODE:
                    raise CanaryDenied("Canary did not collect the expected local evidence.")
                with sessions() as db:
                    record_tool_call(
                        db,
                        ToolCallRecordInput(
                            run_id=run_id,
                            tool_name=TOOL_NAME,
                            arguments_json=args,
                            result_json=payload,
                            status="succeeded",
                            started_at=started,
                            completed_at=datetime.now(UTC),
                            latency_ms=0,
                        ),
                    )
                # Groq rejects messages[].name on the wire. The evidence ledger keeps the tool name.
                return {
                    "messages": [reply, result.model_copy(update={"name": None})],
                    "evidence_ledger": evidence,
                }

            graph = StateGraph(AgentState)
            graph.add_node("tool_call", investigate)
            graph.add_node(
                "diagnosis",
                create_synthesize_diagnosis_node(
                    bind_diagnosis_output(model),
                    model_invoker=guard.invoke,
                ),
            )
            graph.add_edge(START, "tool_call")
            graph.add_edge("tool_call", "diagnosis")
            graph.add_edge("diagnosis", END)
            landed = PostgresAgentGraph(
                graph.compile(), engine.url.render_as_string(hide_password=False)
            ).invoke(state, config={"configurable": {"thread_id": run_id}, "max_concurrency": 1})
    finally:
        fixture.armed.clear()
    diagnosis = landed["diagnosis"]
    if (
        diagnosis is None
        or diagnosis.outcome != InvestigationOutcome.INSUFFICIENT_EVIDENCE
        or route_grounded_diagnosis_to_proposal(landed) != END
        or landed["work_order_proposal"] is not None
        or len(fixture.receipts) != MAX_SENDS
    ):
        raise CanaryDenied("Canary abstention or exact send count could not be verified.")
    with sessions.begin() as db:
        attempts = db.scalars(
            select(ModelCallAttempt).where(ModelCallAttempt.run_id == run_id)
        ).all()
        holds = db.scalars(
            select(InferenceBudgetReservation).where(InferenceBudgetReservation.run_id == run_id)
        ).all()
        if (
            len(attempts) != MAX_SENDS
            or {attempt.purpose for attempt in attempts} != {"investigation", "synthesis"}
            or any(
                attempt.provider_attempts != 1 or attempt.usage_status != "complete"
                for attempt in attempts
            )
            or len(holds) != MAX_SENDS
            or any(hold.state != "settled" or hold.reserved_usd <= 0 for hold in holds)
            or sum(hold.input_token_bound + hold.output_token_cap for hold in holds)
            != TOTAL_RESERVED_TOKENS
            or db.scalar(select(func.count()).select_from(WorkOrder)) != 0
        ):
            raise CanaryDenied("Canary ledger or proposal verification failed.")
        run = db.get(AgentRun, run_id)
        run.status = "abstained"
        run.completed_at = datetime.now(UTC)
    return {
        "mode": "synthetic_only",
        "model": GROQ_MODEL,
        "tier": GROQ_TIER,
        "sends": fixture.receipts,
        "reserved_tokens": TOTAL_RESERVED_TOKENS,
        "outcome": diagnosis.outcome,
        "settled": len(holds),
        "work_orders": 0,
    }


def canary_tool(lookup) -> StructuredTool:
    return StructuredTool.from_function(
        lookup,
        name=TOOL_NAME,
        description="Read details for the synthetic canary pump.",
        args_schema=AssetDetailsInput,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--synthetic", action="store_true", help="Enable exactly two local mock stages."
    )
    if not parser.parse_args(argv).synthetic:
        print("Canary disabled. Explicit --synthetic is required.")
        return 2
    # SDK debugging and exception payloads must not surface in the CLI.
    logging.disable(logging.CRITICAL)
    try:
        result = run_canary(synthetic=True)
    except Exception:
        print("Offline canary stopped. Check the scratch database and synthetic configuration.")
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
