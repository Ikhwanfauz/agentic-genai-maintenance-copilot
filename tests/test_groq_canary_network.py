"""Opt-in Docker Desktop rehearsal using a local fake provider and a separate relay."""

import ipaddress
import json
import os
import subprocess
import time
from contextlib import contextmanager
from uuid import uuid4

import pytest

IMAGE = "python:3.11-slim-bookworm"
OWNER_LABEL = "maintenance-copilot.groq-cutoff-test"
BRIDGE_OPTION = "com.docker.network.bridge.gateway_mode_ipv4"
PORT = 18081
FORBIDDEN_PORT = 18082

# The relay has one fixed upstream and path. It cannot proxy caller-supplied URLs.
SERVER = """
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from sys import argv
from threading import Thread

role, upstream = argv[1:]

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != '/synthetic':
            self.send_error(403)
            return
        if role == 'provider':
            print('ACCEPTED', self.server.server_port, flush=True)
        else:
            connection = HTTPConnection(upstream, 18081, timeout=2)
            try:
                connection.request('POST', '/synthetic')
                with connection.getresponse() as response:
                    if response.status != 204:
                        raise OSError('Fake provider rejected the request')
            except OSError:
                self.send_error(503)
                return
            finally:
                connection.close()
        self.send_response(204)
        self.end_headers()

server = ThreadingHTTPServer(('0.0.0.0', 18081), Handler)
if role == 'provider':
    forbidden = ThreadingHTTPServer(('0.0.0.0', 18082), Handler)
    Thread(target=forbidden.serve_forever, daemon=True).start()
print('READY', flush=True)
server.serve_forever()
"""

PROBE = """
from http.client import HTTPConnection
import socket
from sys import argv

mode, host, port, path = argv[1:]
try:
    if mode == 'tcp':
        with socket.create_connection((host, int(port)), timeout=1):
            print('CONNECTED')
    else:
        connection = HTTPConnection(host, int(port), timeout=2)
        try:
            connection.request('POST', path)
            with connection.getresponse() as response:
                print(response.status)
        finally:
            connection.close()
except OSError:
    print('DENIED')
"""


def docker(*args):
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True, check=True, timeout=20
    ).stdout.strip()


class Rehearsal:
    def __init__(self):
        self.name = f"mcv2-groq-cutoff-{uuid4().hex[:12]}"
        self.containers = {}
        self.networks = {}
        self.labels = f"{OWNER_LABEL}={self.name}"

    def inspect(self, kind, identity):
        return json.loads(docker(kind, "inspect", identity))[0]

    def preflight(self):
        assert docker("context", "show") == "desktop-linux"
        assert docker("info", "--format", "{{.OSType}}") == "linux"
        image = self.inspect("image", IMAGE)
        assert image["Os"] == "linux" and not image["Config"].get("Volumes")
        names = set(docker("ps", "-a", "--format", "{{.Names}}").splitlines())
        names.update(docker("network", "ls", "--format", "{{.Name}}").splitlines())
        names.update(docker("volume", "ls", "--format", "{{.Name}}").splitlines())
        assert not any(name.startswith(self.name) for name in names)
        self.image = image["Id"]
        print(f"Fixture {self.name}, cached image {self.image}")

    def network(self, role):
        name = f"{self.name}-{role}"
        identity = docker(
            "network",
            "create",
            "--driver",
            "bridge",
            "--internal",
            "--ipv6=false",
            "--opt",
            f"{BRIDGE_OPTION}=isolated",
            "--label",
            self.labels,
            name,
        )
        self.networks[role] = (identity, name)
        network = self.owned("network", identity, name)
        assert network["Internal"] and not network["EnableIPv6"]
        assert network["Driver"] == "bridge" and network["Options"][BRIDGE_OPTION] == "isolated"
        return name

    def container(self, role, network, code, *args):
        name = f"{self.name}-{role}"
        identity = docker(
            "create",
            "--name",
            name,
            "--label",
            self.labels,
            "--pull",
            "never",
            "--network",
            network,
            "--add-host",
            "fixture-host-gateway:host-gateway",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            "--entrypoint",
            "python",
            self.image,
            "-B",
            "-u",
            "-c",
            code,
            *args,
        )
        self.containers[role] = (identity, name)
        return identity

    def owned(self, kind, identity, name):
        item = self.inspect(kind, identity)
        assert item["Id"] == identity and item["Name"].removeprefix("/") == name
        labels = item["Config"]["Labels"] if kind == "container" else item["Labels"]
        assert labels[OWNER_LABEL] == self.name
        return item

    def verify_container(self, role, *networks):
        item = self.owned("container", *self.containers[role])
        host = item["HostConfig"]
        assert not host["PortBindings"] and not item["Mounts"] and not host["Privileged"]
        assert not host["PublishAllPorts"] and item["Image"] == self.image
        attached = item["NetworkSettings"]["Networks"]
        assert set(attached) == set(networks)
        for identity, name in self.networks.values():
            if name in attached:
                self.owned("network", identity, name)
                actual = attached[name]["NetworkID"]
                assert actual == identity or (not actual and not item["State"]["Running"])
        return attached

    def ready(self, role, starts=1):
        for _ in range(20):
            if docker("logs", self.containers[role][0]).splitlines().count("READY") == starts:
                return
            time.sleep(0.1)
        pytest.fail(f"Disposable {role} did not become ready")

    def exec_python(self, role, code, *args):
        return docker("exec", self.containers[role][0], "python", "-B", "-c", code, *args)

    def cleanup(self):
        # Validate every resource first so an ambiguous identity stops all deletion.
        for identity, name in self.containers.values():
            self.owned("container", identity, name)
        for identity, name in self.networks.values():
            network = self.owned("network", identity, name)
            assert set(network.get("Containers") or {}) <= {
                container_id for container_id, _ in self.containers.values()
            }
        for identity, _ in reversed(list(self.containers.values())):
            docker("rm", "-f", identity)
        for identity, _ in reversed(list(self.networks.values())):
            docker("network", "rm", identity)
        assert not docker("ps", "-aq", "--filter", f"label={self.labels}")
        assert not docker("network", "ls", "-q", "--filter", f"label={self.labels}")
        print(f"Verified cleanup for {self.name}")


@contextmanager
def disposable_rehearsal():
    rehearsal = Rehearsal()
    rehearsal.preflight()
    try:
        yield rehearsal
    finally:
        rehearsal.cleanup()


def relay_destination(configured_host, approved_host):
    if configured_host != approved_host:
        raise ValueError("Missing or unapproved fixture relay address")
    return ipaddress.IPv4Address(configured_host).compressed


@pytest.mark.parametrize("host", [None, "", "127.0.0.1", "not-an-address"])
def test_missing_or_invalid_relay_configuration_is_denied(host):
    with pytest.raises(ValueError, match="unapproved fixture relay"):
        relay_destination(host, "172.31.200.2")


@pytest.mark.skipif(
    os.environ.get("RUN_GROQ_CANARY_NETWORK_TESTS") != "1",
    reason="Requires explicit opt-in to disposable Docker Desktop networking",
)
def test_isolated_relay_and_emergency_cutoff():
    with disposable_rehearsal() as lab:
        front = lab.network("front")
        rear = lab.network("rear")
        provider = lab.container("provider", rear, SERVER, "provider", "")
        lab.verify_container("provider", rear)
        docker("start", provider)
        lab.ready("provider")
        provider_ip = lab.verify_container("provider", rear)[rear]["IPAddress"]
        ipaddress.IPv4Address(provider_ip)

        relay = lab.container("relay", front, SERVER, "relay", provider_ip)
        docker("network", "connect", rear, relay)
        lab.verify_container("relay", front, rear)
        client = lab.container("client", front, "import time; time.sleep(240)")
        lab.verify_container("client", front)
        docker("start", client)
        lab.verify_container("client", front)

        def probe(role, mode, host, port=PORT, path="/synthetic"):
            return lab.exec_python(role, PROBE, mode, host, str(port), path)

        def receipts():
            return [
                line
                for line in docker("logs", provider).splitlines()
                if line.startswith("ACCEPTED")
            ]

        def isolated_routes(role):
            ipv4 = lab.exec_python(role, "print(open('/proc/net/route').read())")
            ipv6 = lab.exec_python(role, "print(open('/proc/net/ipv6_route').read())")
            rows = [row.split() for row in ipv4.splitlines()[1:]]
            assert rows and all(row[1] != "00000000" and row[2] == "00000000" for row in rows)
            for row in map(str.split, ipv6.splitlines()):
                # Linux may include a rejected IPv6 default in a namespace with no IPv6 egress.
                assert row[1] != "00" or int(row[8], 16) & 0x200

        isolated_routes("client")
        isolated_routes("provider")
        assert probe("client", "tcp", provider_ip) == "DENIED"
        assert not receipts()
        gateway, *desktop_aliases = lab.exec_python(
            "client",
            "import socket\n"
            "print(socket.gethostbyname('fixture-host-gateway'))\n"
            "try:\n"
            "    print(*socket.gethostbyname_ex('host.docker.internal')[2], sep='\\n')\n"
            "except socket.gaierror:\n"
            "    print('UNRESOLVED')\n",
        ).splitlines()
        addresses = {gateway, *desktop_aliases} - {"UNRESOLVED", ""}
        for address in sorted(addresses):
            assert not ipaddress.IPv4Address(address).is_global
            assert probe("client", "tcp", address, FORBIDDEN_PORT) == "DENIED"
        alias_status = "unresolved" if desktop_aliases == ["UNRESOLVED"] else "probed"
        print(
            f"Host-gateway TCP denied at {len(addresses)} address(es); Desktop alias {alias_status}"
        )

        docker("start", relay)
        lab.ready("relay")
        relay_ip = lab.verify_container("relay", front, rear)[front]["IPAddress"]
        target = relay_destination(relay_ip, relay_ip)
        isolated_routes("relay")
        assert probe("relay", "tcp", provider_ip, FORBIDDEN_PORT) == "CONNECTED"
        assert probe("client", "tcp", provider_ip, FORBIDDEN_PORT) == "DENIED"
        wrong_destination = f"http://{provider_ip}:{FORBIDDEN_PORT}/synthetic"
        assert probe("client", "http", target, path=wrong_destination) == "403"
        assert probe("client", "tcp", target, FORBIDDEN_PORT) == "DENIED"
        assert not receipts()

        # Stop the independently controlled relay before the first permitted dispatch.
        docker("stop", "--timeout", "1", relay)
        assert probe("client", "http", target) == "DENIED"
        assert not receipts()

        docker("start", relay)
        lab.ready("relay", starts=2)
        assert lab.verify_container("relay", front, rear)[front]["IPAddress"] == target
        assert probe("client", "http", target) == "204"
        assert receipts() == [f"ACCEPTED {PORT}"]

        docker("kill", "--signal", "KILL", relay)
        assert lab.owned("container", relay, lab.containers["relay"][1])["State"]["ExitCode"] == 137
        assert lab.owned("container", client, lab.containers["client"][1])["State"]["Running"]
        assert probe("client", "http", target) == "DENIED"
        assert probe("client", "http", target) == "DENIED"
        assert probe("client", "tcp", provider_ip) == "DENIED"
        assert receipts() == [f"ACCEPTED {PORT}"]
        print("Provider receipts: 0 before relay, 1 with relay, 0 additional after cutoff")
