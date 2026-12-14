"""Explicit local F3.1 entry point. The standard application starts independently."""

import asyncio
import ipaddress
import os
import re
import signal
import sys
from pathlib import Path
from urllib.parse import urlsplit

NEXT_PORT = 13147
API_PORT = 18047
SWITCH = Path("/run/f31/start-enabled")


def verify_environment() -> None:
    if os.environ.get("F31_OFFLINE_DEMO") != "1":
        raise ValueError("Offline recruiter runtime was not enabled.")
    if any(Path(name).exists() for name in ("/app/.env", "/web/.env", "/web/.env.local")):
        raise ValueError("Unexpected environment file.")
    if any(
        value
        for name, value in os.environ.items()
        if name.upper().startswith(("OPENAI_", "GROQ_", "AZURE_OPENAI_", "LLM_", "HF_TOKEN"))
    ):
        raise ValueError("Unexpected model provider configuration.")
    if (
        os.environ.get("APP_ENV") != "test"
        or os.environ.get("LANGGRAPH_CHECKPOINT_BACKEND") != "postgres"
        or os.environ.get("HF_HUB_OFFLINE") != "1"
        or os.environ.get("TRANSFORMERS_OFFLINE") != "1"
        or os.environ.get("ENGINEERING_DOCS_COLLECTION") != "f31_p101"
    ):
        raise ValueError("Unexpected local demo settings.")
    isolated = os.environ.get("F32_LOCAL_HTTPS") == "1"
    web_origin = f"http://127.0.0.1:{NEXT_PORT}"
    if isolated:
        from rehearsal_runtime import verify_isolation

        web_origin = verify_isolation()
    jwks_origin = f"http://127.0.0.1:{NEXT_PORT}" if isolated else web_origin
    if (
        os.environ.get("BETTER_AUTH_URL") != web_origin
        or os.environ.get("AUTH_ISSUER") != web_origin
        or os.environ.get("AUTH_JWKS_URL") != f"{jwks_origin}/api/auth/jwks"
        or os.environ.get("MAINTENANCE_API_ORIGIN") != f"http://127.0.0.1:{API_PORT}"
        or len(os.environ.get("BETTER_AUTH_SECRET", "")) < 32
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", os.environ.get("APPROVAL_TOTP_REPLAY_KEY", ""))
        or not re.fullmatch(r"[a-f0-9]{32}", os.environ.get("APPROVAL_TOTP_REPLAY_KEY_ID", ""))
    ):
        raise ValueError("Missing or invalid local authentication configuration.")
    database = urlsplit(os.environ["DATABASE_URL"])
    auth = urlsplit(os.environ["AUTH_DATABASE_URL"])
    if isolated:
        valid_target = (
            database.hostname is None
            and database.port is None
            and database.query == "host=/run/f32-db"
        )
    else:
        address = ipaddress.IPv4Address(os.environ["F31_DB_IP"])
        valid_target = (
            address.is_private
            and database.hostname == str(address)
            and database.port == 5432
            and not database.query
        )
    if (
        not valid_target
        or database.scheme != "postgresql+psycopg"
        or database.username != "gate_f31_owner"
        or not database.password
        or database.fragment
        or not re.fullmatch(r"/maintenance_copilot_v2_f31_[0-9a-f]{8}", database.path)
        or auth.scheme != "postgresql"
        or auth.hostname != database.hostname
        or auth.port != database.port
        or auth.username != database.username
        or auth.password != database.password
        or auth.path != database.path
        or auth.query != database.query
        or auth.fragment
        or not re.fullmatch(r"f31:[a-f0-9]{32}", os.environ["F31_MARKER"])
    ):
        raise ValueError("Unexpected scratch PostgreSQL destination.")


def verify_database() -> None:
    import psycopg

    with psycopg.connect(
        os.environ["AUTH_DATABASE_URL"],
        options="-c default_transaction_read_only=on -c statement_timeout=5000",
        connect_timeout=5,
    ) as conn:
        actual = conn.execute(
            "SELECT current_user, pg_get_userbyid(datdba), oid::text, "
            "shobj_description(oid,'pg_database'), "
            "(SELECT system_identifier::text FROM pg_control_system()) "
            "FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    if actual != (
        "gate_f31_owner",
        "gate_f31_owner",
        os.environ["F31_OID"],
        os.environ["F31_MARKER"],
        os.environ["F31_CLUSTER"],
    ):
        raise ValueError("Scratch PostgreSQL identity mismatch.")


def create_application():
    from fastapi.responses import JSONResponse

    from app.api.auth import RecruiterRunLimits
    from app.main import create_app

    verify_environment()
    verify_database()
    api = create_app(
        recruiter_run_limits=RecruiterRunLimits(
            per_session=int(os.environ["F31_SESSION_LIMIT"]),
            per_utc_day=int(os.environ["F31_DAILY_LIMIT"]),
        )
    )

    @api.middleware("http")
    async def check_start_switch(request, call_next):
        if request.method == "POST" and request.url.path == "/agent/investigations":
            try:
                allowed = SWITCH.read_text(encoding="ascii").strip() == os.environ["F31_MARKER"]
            except (OSError, UnicodeError):
                allowed = False
            if not allowed:
                return JSONResponse({"detail": "Investigation starts are disabled."}, 503)
        return await call_next(request)

    return api


async def supervise() -> int:
    stopping = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stopping.set)
    children = []
    watchers = []
    isolated = os.environ.get("F32_LOCAL_HTTPS") == "1"
    bridge = None
    try:
        if isolated:
            from rehearsal_runtime import listen_ingress

            bridge = await listen_ingress(NEXT_PORT)
        children.append(
            await asyncio.create_subprocess_exec(
                sys.executable,
                "-B",
                "-m",
                "uvicorn",
                "entrypoint:create_application",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(API_PORT),
                "--no-access-log",
            )
        )
        children.append(
            await asyncio.create_subprocess_exec(
                "node",
                "--max-old-space-size=136",
                "/web/server.js",
                cwd="/web",
                env={
                    **os.environ,
                    "HOSTNAME": "127.0.0.1" if isolated else "0.0.0.0",
                    "PORT": str(NEXT_PORT),
                },
            )
        )
        watchers = [asyncio.create_task(child.wait()) for child in children]
        watchers.append(asyncio.create_task(stopping.wait()))
        await asyncio.wait(watchers, return_when=asyncio.FIRST_COMPLETED)
        return 0 if stopping.is_set() else 1
    finally:
        if bridge is not None:
            bridge.close()
            await bridge.wait_closed()
        for watcher in watchers:
            watcher.cancel()
        for child in children:
            if child.returncode is None:
                child.terminate()
        try:
            await asyncio.wait_for(asyncio.gather(*(child.wait() for child in children)), 8)
        except TimeoutError:
            for child in children:
                if child.returncode is None:
                    child.kill()
            await asyncio.gather(*(child.wait() for child in children))


if __name__ == "__main__":
    try:
        verify_environment()
        verify_database()
        if os.environ.get("F32_LOCAL_HTTPS") != "1" and not SWITCH.is_file():
            raise ValueError("Missing investigation cutoff file.")
        raise SystemExit(asyncio.run(supervise()))
    except Exception:
        print("F3.1 startup rejected the configuration or a child failed.", file=sys.stderr)
        raise SystemExit(1) from None
