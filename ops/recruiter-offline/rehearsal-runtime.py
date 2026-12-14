"""Local rehearsal isolation and fixed Unix-to-loopback ingress bridge."""

import asyncio
import os
import socket
from pathlib import Path
from urllib.parse import urlsplit

INGRESS = Path("/run/f32-ingress/next.sock")


def verify_isolation() -> str:
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise ValueError("Rehearsal requires a loopback-only network namespace.")
    if any(Path(path).exists() for path in ("/var/run/docker.sock", "/run/docker.sock")):
        raise ValueError("Docker socket must not be present.")
    origin = os.environ["BETTER_AUTH_URL"]
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "127.0.0.1"
        or parsed.port is None
        or origin != f"https://127.0.0.1:{parsed.port}"
    ):
        raise ValueError("Expected an exact HTTPS loopback origin.")
    return origin


async def listen_ingress(next_port: int) -> asyncio.AbstractServer:
    async def forward(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = None
        tasks = []

        async def copy(source: asyncio.StreamReader, target: asyncio.StreamWriter) -> None:
            while data := await source.read(65536):
                target.write(data)
                await target.drain()
            target.write_eof()

        try:
            upstream, peer = await asyncio.open_connection("127.0.0.1", next_port)
            tasks = [
                asyncio.create_task(copy(reader, peer)),
                asyncio.create_task(copy(upstream, writer)),
            ]
            await asyncio.gather(*tasks)
        except ConnectionError:
            pass
        finally:
            for task in tasks:
                task.cancel()
            writer.close()
            if peer is not None:
                peer.close()

    if INGRESS.is_socket():
        INGRESS.unlink()
    listener = await asyncio.start_unix_server(forward, INGRESS)
    INGRESS.chmod(0o600)
    return listener
