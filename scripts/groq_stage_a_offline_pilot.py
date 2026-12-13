"""One synthetic Stage A exchange against a disposable, isolated TLS fixture."""

import argparse
import ipaddress
import json
import os
import socket
import ssl
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from uuid import uuid4

import httpx
from langchain_core.utils.function_calling import convert_to_openai_tool
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.llm.groq_wire import GROQ_MODEL, GROQ_TIER
from app.llm.usage import MILLION, ProviderUsage, read_provider_usage
from app.models.agent_log import AgentRun
from app.models.principal import Principal
from app.schemas.inference_budget import (
    CANARY_ASSET_CODE,
    STAGE_A_TLS_NAME,
    BudgetPolicy,
    ReservationRequest,
    SyntheticStageAPermit,
)
from app.schemas.model_usage import COUNTER_VERSION, PriceProfile
from app.services.guarded_inference import _valid_groq_reply
from app.services.inference_budget import BudgetDenied, BudgetReservations
from scripts.groq_free_canary import QUESTION, _verified_scratch_identity, canary_tool

REQUEST_PATH = "/openai/v1/chat/completions"
RELAY_PORT = 18443
TIMEOUT = 2
VERSION = "synthetic-stage-a-v1"
PRIVATE_BRIDGES = tuple(
    ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
MAX_REPLY = 16384


def _never_execute_tool(asset_code: str):
    raise AssertionError("Stage A only validates the tool call")


TOOL = convert_to_openai_tool(canary_tool(_never_execute_tool))


def stage_a_body() -> bytes:
    return json.dumps(
        {
            "model": GROQ_MODEL,
            "service_tier": GROQ_TIER,
            "messages": [{"role": "user", "content": QUESTION}],
            "tools": [TOOL],
            "parallel_tool_calls": False,
            "reasoning_effort": "low",
            "include_reasoning": False,
            "stream": False,
            "max_completion_tokens": 512,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def policy_for(scope: str) -> BudgetPolicy:
    return BudgetPolicy(
        scope=scope,
        version=VERSION,
        per_run_usd=Decimal("0.01"),
        daily_usd=Decimal("0.01"),
        lease_seconds=15,
    )


def configuration_digest(scope: str) -> str:
    configuration = {
        "policy": policy_for(scope).model_dump(mode="json"),
        "model": GROQ_MODEL,
        "tier": GROQ_TIER,
        "method": "POST",
        "path": REQUEST_PATH,
        "tls_name": STAGE_A_TLS_NAME,
        "port": RELAY_PORT,
        "timeout": TIMEOUT,
        "synthetic_usd_per_million": "1",
        "transport": "fixture-tls-no-credentials-no-retry-v1",
    }
    return sha256(json.dumps(configuration, sort_keys=True).encode()).hexdigest()


def verify_request(permit: SyntheticStageAPermit, body: bytes, ca: bytes, now: datetime) -> None:
    # Byte conversion is a deliberately synthetic fixture convention, not a Groq tokenizer bound.
    synthetic_input = (len(body) + 2) // 3 + 256
    if (
        not permit.admits_at(now)
        or not any(permit.relay_ip in network for network in PRIVATE_BRIDGES)
        or permit.relay_port != RELAY_PORT
        or permit.tls_name != STAGE_A_TLS_NAME
        or permit.method != "POST"
        or permit.path != REQUEST_PATH
        or permit.model != GROQ_MODEL
        or permit.tier != GROQ_TIER
        or permit.stage != "investigation"
        or permit.attempts != 1
        or permit.output_token_cap != 512
        or synthetic_input > permit.input_token_bound
        or body != stage_a_body()
        or sha256(body).hexdigest() != permit.body_digest
        or sha256(ca).hexdigest() != permit.ca_digest
        or configuration_digest(permit.scope) != permit.configuration_digest
    ):
        raise BudgetDenied("Synthetic Stage A request or quota evidence was denied.")


def verify_network_namespace() -> None:
    # This runner is only supported inside the internal Linux fixture namespace.
    ipv4 = [line.split() for line in Path("/proc/net/route").read_text().splitlines()[1:]]
    ipv6 = [line.split() for line in Path("/proc/net/ipv6_route").read_text().splitlines()]
    if (
        not ipv4
        or any(row[1] == "00000000" or row[2] != "00000000" for row in ipv4)
        or any(row[1] == "00" and not int(row[8], 16) & 0x200 for row in ipv6)
    ):
        raise BudgetDenied("The Stage A fixture requires an internal network namespace.")


class FixtureConnection(HTTPSConnection):
    def __init__(self, permit: SyntheticStageAPermit, context: ssl.SSLContext):
        super().__init__(permit.tls_name, permit.relay_port, timeout=TIMEOUT, context=context)
        self.permit = permit
        self.fixture_context = context

    def connect(self) -> None:
        # Pin the numeric peer and use the distinct fixture hostname for SNI and verification.
        raw = socket.create_connection((str(self.permit.relay_ip), self.permit.relay_port), TIMEOUT)
        try:
            self.sock = self.fixture_context.wrap_socket(raw, server_hostname=self.permit.tls_name)
        except BaseException:
            raw.close()
            raise


def send_once(
    connection: FixtureConnection, permit: SyntheticStageAPermit, body: bytes
) -> ProviderUsage:
    connection.request(
        permit.method,
        permit.path,
        body,
        {"Content-Type": "application/json", "Connection": "close"},
    )
    with connection.getresponse() as response:
        payload = response.read(MAX_REPLY + 1)
        if response.status != 200 or len(payload) > MAX_REPLY:
            raise BudgetDenied("The synthetic TLS provider did not return a usable response.")
    reply = httpx.Response(200, content=payload)
    if not _valid_groq_reply(reply, "investigation", (TOOL,)):
        raise BudgetDenied("The synthetic Stage A tool call was invalid.")
    result = reply.json()
    choice = result["choices"][0]
    if choice["finish_reason"] != "tool_calls" or json.loads(
        choice["message"]["tool_calls"][0]["function"]["arguments"]
    ) != {"asset_code": CANARY_ASSET_CODE}:
        raise BudgetDenied("The synthetic Stage A tool arguments were invalid.")
    return read_provider_usage(result, groq=True)


def execute(sessions, permit: SyntheticStageAPermit, ca: bytes) -> dict:
    body = stage_a_body()
    now = datetime.now(UTC)
    verify_request(permit, body, ca, now)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=ca.decode("ascii"))
    policy = policy_for(permit.scope)
    settings = Settings.model_construct(app_env="test", llm_provider="groq", llm_model=GROQ_MODEL)
    price = PriceProfile(
        version=VERSION,
        effective_on=now.date(),
        # The existing price schema requires provider provenance metadata. No URL is fetched,
        # and the version and tariff below are explicitly synthetic.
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
    budget = BudgetReservations(sessions, policy, settings, canary_permit=permit)
    with sessions() as database:
        owner = database.get(Principal, permit.run_id)
        if (
            owner is None
            or not owner.active
            or owner.role != "operator"
            or owner.issuer != VERSION
            or owner.subject != permit.run_id
        ):
            raise BudgetDenied("Stage A requires its pre-provisioned synthetic owner.")
    budget.claim_canary_run(
        AgentRun(
            id=permit.run_id,
            thread_id=permit.run_id,
            owner_id=permit.run_id,
            checkpoint_backend="postgres",
            usage_accounting_version=COUNTER_VERSION,
            user_query=QUESTION,
        )
    )
    reservation = ReservationRequest(
        run_id=permit.run_id,
        task_id=str(uuid4()),
        profile_version=price.version,
        amount_usd=Decimal(permit.input_token_bound + permit.output_token_cap) / MILLION,
        input_token_bound=permit.input_token_bound,
        output_token_cap=permit.output_token_cap,
    )
    budget.reserve(reservation, "investigation")
    budget.authorize_dispatch(
        reservation.run_id,
        reservation.task_id,
        request=reservation,
        pricing_window=(now.date(), now.date()),
        run_deadline_seconds=60,
    )
    connection = FixtureConnection(permit, context)
    try:
        verify_request(permit, body, ca, datetime.now(UTC))
        connection.connect()
        connection.auto_open = 0
        # A TLS handshake can consume the final seconds of a permit. The HTTP body
        # must still be authorized when the verified connection is ready to send.
        verify_request(permit, body, ca, datetime.now(UTC))
        usage = send_once(connection, permit, body)
        attention = budget.complete_dispatch(
            reservation.run_id, reservation.task_id, [usage], returned=True, price=price
        )
    except Exception:
        try:
            budget.mark_unresolved(reservation.run_id, reservation.task_id)
        except RuntimeError:
            # The committed dispatch state continues to hold exposure if storage is unavailable.
            pass
        raise
    finally:
        connection.close()
    return {"mode": "synthetic-stage-a", "accounting_requires_attention": attention}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    if not parser.parse_args(argv).offline:
        print("Stage A offline pilot is disabled. Explicit --offline is required.")
        return 2
    if "GROQ_API_KEY" in os.environ:
        print("Stage A offline pilot refuses a configured Groq credential.")
        return 2
    try:
        permit = SyntheticStageAPermit.model_validate_json(os.environ["GROQ_STAGE_A_PERMIT_JSON"])
        with Path(os.environ["GROQ_STAGE_A_FIXTURE_CA"]).open("rb") as cert_file:
            ca = cert_file.read(8193)
        if len(ca) > 8192:
            raise BudgetDenied("Unexpected fixture certificate size.")
        verify_request(permit, stage_a_body(), ca, datetime.now(UTC))
        verify_network_namespace()
        engine = _verified_scratch_identity()
        try:
            if engine.url.database.rsplit("_", 1)[-1] != permit.scope.rsplit("-", 1)[-1]:
                raise BudgetDenied("Stage A permit does not match the scratch database name.")
            result = execute(sessionmaker(engine), permit, ca)
        finally:
            engine.dispose()
    except (KeyError, ValueError, RuntimeError, OSError, HTTPException, SQLAlchemyError):
        print("Stage A offline pilot denied or interrupted. Inspect synthetic accounting locally.")
        return 2
    print(json.dumps(result))
    return 1 if result["accounting_requires_attention"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
