from collections.abc import Iterator
from contextlib import contextmanager
from copy import copy
from hashlib import sha256
from typing import TYPE_CHECKING, Any

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url

from app.agent.checkpoint import _ALLOWED_MSGPACK_MODULES
from app.services.exceptions import AgentWorkflowPersistenceError

if TYPE_CHECKING:
    from langgraph.graph.state import CompiledStateGraph

CHECKPOINT_SCHEMA = "langgraph_checkpoints"


def connect_checkpoint(database_url: str, *, read_only: bool = False) -> psycopg.Connection:
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        raise ValueError("PostgreSQL checkpoint storage requires PostgreSQL application data.")
    options = f"-c search_path={CHECKPOINT_SCHEMA} -c statement_timeout=5000"
    if read_only:
        options += " -c default_transaction_read_only=on"
    return psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False),
        autocommit=True,
        connect_timeout=3,
        row_factory=dict_row,
        options=options,
    )


def checkpoint_saver(connection: psycopg.Connection) -> PostgresSaver:
    return PostgresSaver(
        connection,
        serde=JsonPlusSerializer(allowed_msgpack_modules=_ALLOWED_MSGPACK_MODULES),
    )


def postgres_checkpoint_is_ready(database_url: str) -> bool:
    with connect_checkpoint(database_url, read_only=True) as connection:
        row = connection.execute(
            """SELECT max(v) AS version FROM checkpoint_migrations"""
        ).fetchone()
        present = connection.execute(
            """SELECT count(*) AS tables FROM information_schema.tables
            WHERE table_schema = %s AND table_name IN
            ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes')""",
            (CHECKPOINT_SCHEMA,),
        ).fetchone()
        return row == {"version": len(PostgresSaver.MIGRATIONS) - 1} and present == {"tables": 3}


class PostgresAgentGraph:
    def __init__(self, graph: "CompiledStateGraph", database_url: str) -> None:
        self.graph = graph
        self.database_url = database_url

    def bind_claimed(self, connection: psycopg.Connection) -> "CompiledStateGraph":
        graph = copy(self.graph)
        graph.checkpointer = checkpoint_saver(connection)
        return graph

    @contextmanager
    def claim(self, run_id: str) -> Iterator["CompiledStateGraph | None"]:
        with claim_checkpoint(self.database_url, run_id) as connection:
            yield self.bind_claimed(connection) if connection is not None else None

    def invoke(self, input: Any, *, config: dict[str, Any]) -> Any:
        with self.claim(config["configurable"]["thread_id"]) as graph:
            if graph is None:
                raise AgentWorkflowPersistenceError("Checkpoint thread is already in use.")
            return graph.invoke(input, config=config, durability="sync")

    def get_state(self, config: dict[str, Any]) -> Any:
        with connect_checkpoint(self.database_url, read_only=True) as connection:
            return self.bind_claimed(connection).get_state(config)


@contextmanager
def claim_checkpoint(database_url: str, run_id: str) -> Iterator[psycopg.Connection | None]:
    key = int.from_bytes(
        sha256(f"maintenance:run:{run_id}".encode()).digest()[:8], "big", signed=True
    )
    # Losing the connection also prevents further checkpoint writes under this claim.
    with connect_checkpoint(database_url) as connection:
        row = connection.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (key,)).fetchone()
        yield connection if row and row["acquired"] else None
