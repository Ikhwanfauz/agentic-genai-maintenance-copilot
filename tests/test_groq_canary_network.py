"""Opt-in Docker Desktop rehearsal using a local fake provider and a separate relay."""

import ipaddress
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app.schemas.inference_budget import SyntheticStageAPermit
from scripts.groq_stage_a_offline_pilot import STAGE_A_TLS_NAME, stage_a_body
from tests.test_groq_stage_a_offline_pilot import WORKER, permit_data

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

    def container(self, role, network, code, *args, options=(), image=None):
        name = f"{self.name}-{role}"
        hosts = (
            ()
            if network.startswith("container:")
            else ("--add-host", "fixture-host-gateway:host-gateway")
        )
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
            *hosts,
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            *options,
            "--entrypoint",
            "python",
            image or self.image,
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

    def verify_container(self, role, *networks, mounts=frozenset()):
        item = self.owned("container", *self.containers[role])
        host = item["HostConfig"]
        assert not host["PortBindings"] and not host["Privileged"]
        assert {mount["Destination"] for mount in item["Mounts"]} == mounts
        assert all(not mount["RW"] for mount in item["Mounts"])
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


TLS_PROVIDER = r"""
import json, ssl, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

def mode():
    return Path('/tmp/fault').read_text() if Path('/tmp/fault').exists() else 'ok'

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get('Content-Length', '0'))
        if self.path != '/openai/v1/chat/completions' or length > 8192:
            self.send_error(403)
            return
        body = self.rfile.read(length)
        if body != bytes.fromhex(sys.argv[1]) or self.headers.get('Authorization'):
            self.send_error(403)
            return
        print('ACCEPTED', flush=True)
        fault = mode()
        if fault == 'drop':
            return
        if fault == 'timeout':
            time.sleep(3)
            return
        calls = [{'id':'synthetic', 'type':'function','function':{
            'name':'get_asset_details','arguments':json.dumps({'asset_code':'MCV7-001'})}}]
        if fault == 'tool':
            calls[0]['function']['arguments'] = '{}'
        result = {'model':'openai/gpt-oss-20b','service_tier':'on_demand',
            'object':'chat.completion',
            'choices':[{'finish_reason':'tool_calls','message':{'role':'assistant','tool_calls':calls}}],
            'usage':{'prompt_tokens':(length + 2)//3 + 256,'completion_tokens':64,
                     'total_tokens':(length + 2)//3 + 320}}
        if fault == 'missing':
            del result['usage']
        if fault == 'inconsistent':
            result['usage']['total_tokens'] += 1
        encoded = b'not JSON' if fault == 'malformed' else json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

def context(name):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(f'/fixture/{name}.pem', f'/fixture/{name}.key')
    return ctx

good, wrong_name, wrong_ca = map(context, ('good','wrong-name','wrong-ca'))
def select_cert(sock, name, _):
    if mode() == 'wrong_name':
        sock.context = wrong_name
    elif mode() == 'wrong_ca':
        sock.context = wrong_ca
good.set_servername_callback(select_cert)
server = ThreadingHTTPServer(('0.0.0.0', 18444), Handler)
server.socket = good.wrap_socket(server.socket, server_side=True)
print('READY', flush=True)
server.serve_forever()
"""

TLS_RELAY = r"""
import select, socket, socketserver, sys

class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection((sys.argv[1], 18444), timeout=3) as upstream:
            self.request.settimeout(3)
            peers = {self.request: upstream, upstream: self.request}
            while readable := select.select(list(peers), [], [], 4)[0]:
                for peer in readable:
                    data = peer.recv(16384)
                    if not data:
                        return
                    peers[peer].sendall(data)

server = socketserver.ThreadingTCPServer(('0.0.0.0', 18443), Relay)
print('READY', flush=True)
server.serve_forever()
"""


def fixture_certificates(directory):
    def certificate(host, key, authority=None):
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
        now = datetime.now(UTC)
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(authority[0].subject if authority else subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(
                x509.BasicConstraints(ca=authority is None, path_length=None), critical=True
            )
        )
        if authority:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName(host)]), critical=False
            )
        return builder.sign(authority[1] if authority else key, hashes.SHA256())

    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_cert = certificate("Offline Stage A fixture CA", ca_key)
    rogue_key = ec.generate_private_key(ec.SECP256R1())
    rogue_ca = certificate("Untrusted test CA", rogue_key)
    ca = ca_cert.public_bytes(serialization.Encoding.PEM)
    (directory / "ca.pem").write_bytes(ca)
    for label, host, authority in (
        ("good", STAGE_A_TLS_NAME, (ca_cert, ca_key)),
        ("wrong-name", "wrong-fixture.invalid", (ca_cert, ca_key)),
        ("wrong-ca", STAGE_A_TLS_NAME, (rogue_ca, rogue_key)),
    ):
        key = ec.generate_private_key(ec.SECP256R1())
        cert = certificate(host, key, authority)
        (directory / f"{label}.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (directory / f"{label}.key").write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    return ca


class StageALab(Rehearsal):
    role = "maintenance_v2_canary"

    def __init__(self):
        super().__init__()
        self.volume = None
        self.databases = {}
        self.password = uuid4().hex + uuid4().hex

    def preflight(self):
        super().preflight()
        pg = self.inspect("image", "pgvector/pgvector:0.8.7-pg17-trixie")
        runner = self.inspect("image", "maintenance-copilot-v2:dev-auth-m3-recovery")
        assert pg["Os"] == runner["Os"] == "linux"
        assert set(pg["Config"]["Volumes"]) == {"/var/lib/postgresql/data"}
        assert not runner["Config"].get("Volumes")
        self.pg_image, self.runner_image = pg["Id"], runner["Id"]

    def postgres(self, front):
        name = f"{self.name}-pg"
        self.volume = f"{name}-data"
        assert docker("volume", "create", "--label", self.labels, self.volume) == self.volume
        created = subprocess.run(
            [
                "docker",
                "create",
                "--pull",
                "never",
                "--name",
                name,
                "--label",
                self.labels,
                "--network",
                front,
                "--add-host",
                "fixture-host-gateway:host-gateway",
                "--mount",
                f"source={self.volume},target=/var/lib/postgresql/data",
                "-e",
                "POSTGRES_PASSWORD",
                "-e",
                f"POSTGRES_USER={self.role}",
                "-e",
                "POSTGRES_DB=postgres",
                self.pg_image,
                "postgres",
                "-c",
                "listen_addresses=127.0.0.1",
                "-p",
                "15432",
            ],
            env=os.environ | {"POSTGRES_PASSWORD": self.password},
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        identity = created.stdout.strip()
        self.containers["pg"] = (identity, name)
        item = self.owned("container", identity, name)
        assert item["Image"] == self.pg_image and not item["HostConfig"]["PortBindings"]
        assert set(item["NetworkSettings"]["Networks"]) == {front}
        self.verify_volume()
        docker("start", identity)
        for _ in range(30):
            try:
                docker(
                    "exec",
                    identity,
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-p",
                    "15432",
                    "-U",
                    self.role,
                )
                break
            except subprocess.CalledProcessError:
                time.sleep(0.3)
        self.cluster = self.sql("SELECT system_identifier::text FROM pg_control_system()")
        assert self.cluster.isdecimal() and not self.catalog()
        print(f"Verified private PostgreSQL role {self.role}, loopback port 15432, fresh catalog")
        return identity

    def verify_volume(self):
        volume = self.inspect("volume", self.volume)
        assert volume["Name"] == self.volume and volume["Labels"][OWNER_LABEL] == self.name
        identity, name = self.containers["pg"]
        owned = self.owned("container", identity, name)
        assert [(mount["Name"], mount["Destination"]) for mount in owned["Mounts"]] == [
            (self.volume, "/var/lib/postgresql/data")
        ]
        assert docker("ps", "-aq", "--no-trunc", "--filter", f"volume={self.volume}") == identity

    def sql(self, statement):
        return docker(
            "exec",
            self.containers["pg"][0],
            "psql",
            "-XqAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-p",
            "15432",
            "-U",
            self.role,
            "-d",
            "postgres",
            "-c",
            f"BEGIN READ ONLY; {statement}; COMMIT;",
        )

    def catalog(self):
        return self.sql(
            "SELECT datname||':'||oid::text||':'||"
            "coalesce(shobj_description(oid,'pg_database'),'') "
            "FROM pg_database WHERE datname NOT IN ('postgres','template0','template1')"
        ).splitlines()

    def run(self, mode, record, *, expected=0):
        result = subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                "--workdir",
                "/pilot",
                "-e",
                "PYTHONPATH=/pilot",
                self.containers["stage-client"][0],
                "python",
                "-B",
                "-c",
                WORKER,
            ],
            input=json.dumps(
                record | {"mode": mode, "cluster": self.cluster, "password": self.password}
            ),
            capture_output=True,
            text=True,
            timeout=30,
        )
        formatted = (result.stdout + result.stderr).replace(self.password, "[redacted]")
        assert result.returncode in (expected if isinstance(expected, tuple) else (expected,)), (
            formatted
        )
        return result.returncode, formatted.strip()

    def fresh(self, relay_ip, ca):
        suffix = uuid4().hex[:8]
        record = {"suffix": suffix, "marker": f"groq-canary:{uuid4().hex}"}
        created = json.loads(self.run("create", record)[1])
        record["oid"] = created["oid"]
        self.databases[created["name"]] = f"{created['name']}:{record['oid']}:{record['marker']}"
        record["permit"] = SyntheticStageAPermit(
            **permit_data(f"synthetic-stage-a-{suffix}", relay_ip, ca)
        ).model_dump(mode="json")
        self.run("provision", record)
        return record

    def cleanup(self):
        if self.volume:
            self.verify_volume()
            assert (
                self.sql("SELECT system_identifier::text FROM pg_control_system()") == self.cluster
            )
            assert set(self.catalog()) == set(self.databases.values())
        super().cleanup()
        if self.volume:
            volume = self.inspect("volume", self.volume)
            assert volume["Name"] == self.volume and volume["Labels"][OWNER_LABEL] == self.name
            assert not docker("ps", "-aq", "--filter", f"volume={self.volume}")
            docker("volume", "rm", self.volume)
            assert not docker("volume", "ls", "-q", "--filter", f"label={self.labels}")
            print(
                f"Verified removal of scratch volume and {len(self.databases)} database identities"
            )


def bind_mount(source, target):
    return ("--mount", f"type=bind,source={source},target={target},readonly")


@pytest.mark.skipif(
    os.environ.get("RUN_GROQ_STAGE_A_TLS_TESTS") != "1",
    reason="Requires explicit opt-in to isolated Docker TLS and scratch PostgreSQL",
)
def test_stage_a_tls_cutoff_and_durable_dispatch(tmp_path):
    # Only the public test CA is mounted in the client. Private keys stay with the fake server.
    server_files = tmp_path / "server"
    server_files.mkdir()
    ca = fixture_certificates(server_files)
    ca_file = tmp_path / "ca.pem"
    ca_file.write_bytes(ca)
    lab = StageALab()
    lab.preflight()
    try:
        front, rear = lab.network("front"), lab.network("rear")
        pg = lab.postgres(front)
        root = Path(__file__).resolve().parents[1]
        client = lab.container(
            "stage-client",
            f"container:{pg}",
            "import time; time.sleep(600)",
            options=bind_mount(root / "app", "/pilot/app")
            + bind_mount(root / "scripts", "/pilot/scripts")
            + bind_mount(ca_file, "/fixture/ca.pem"),
            image=lab.runner_image,
        )
        client_info = lab.owned("container", client, lab.containers["stage-client"][1])
        assert client_info["HostConfig"]["NetworkMode"] == f"container:{pg}"
        assert (
            not client_info["HostConfig"]["PortBindings"]
            and not client_info["HostConfig"]["Privileged"]
        )
        assert all(not mount["RW"] for mount in client_info["Mounts"])
        docker("start", client)
        provider = lab.container(
            "provider",
            rear,
            TLS_PROVIDER,
            stage_a_body().hex(),
            options=bind_mount(server_files, "/fixture") + ("--tmpfs", "/tmp"),
        )
        docker("start", provider)
        lab.ready("provider")
        provider_ip = lab.verify_container("provider", rear, mounts={"/fixture"})[rear]["IPAddress"]
        relay = lab.container("relay", front, TLS_RELAY, provider_ip)
        docker("network", "connect", rear, relay)
        lab.verify_container("relay", front, rear)
        docker("start", relay)
        lab.ready("relay")
        relay_ip = lab.verify_container("relay", front, rear)[front]["IPAddress"]

        def provider_receipts():
            return docker("logs", provider).splitlines().count("ACCEPTED")

        def probe(host, port):
            return lab.exec_python("stage-client", PROBE, "tcp", host, str(port), "/")

        def status(record, state, *, exposure):
            body = json.loads(lab.run("status", record)[1])
            assert body == {
                "runs": 1,
                "attempts": 1,
                "holds": [state],
                "positive_exposure": exposure,
            }

        # The namespace owner, relay and provider have no external route; check the actual client.
        assert probe(provider_ip, 18444) == "DENIED"
        gateways = {
            line.split()[0]
            for line in docker("exec", pg, "cat", "/etc/hosts").splitlines()
            if line.split()[1:] == ["fixture-host-gateway"]
        }
        assert gateways
        for gateway in sorted(gateways):
            assert probe(gateway, 18443) == "DENIED"
        print(f"Mapped host-gateway probes denied at {len(gateways)} addresses")
        assert probe(relay_ip, 18444) == "DENIED"
        assert provider_receipts() == 0
        docker("stop", "--timeout", "1", relay)
        before = lab.fresh(relay_ip, ca)
        lab.run("run", before, expected=2)
        status(before, "unresolved", exposure=True)
        assert provider_receipts() == 0
        docker("start", relay)
        lab.ready("relay", starts=2)
        assert lab.verify_container("relay", front, rear)[front]["IPAddress"] == relay_ip

        race = lab.fresh(relay_ip, ca)
        for change in (
            {"run_id": str(uuid4())},
            {"scope": "synthetic-stage-a-00000000"},
            {"remaining_day_tokens": 3585},
        ):
            lab.run("run", race | {"permit": race["permit"] | change}, expected=2)
        assert provider_receipts() == 0
        with ThreadPoolExecutor(2) as processes:
            results = list(
                processes.map(lambda _: lab.run("run", race, expected=(0, 2))[0], range(2))
            )
        assert sorted(results) == [0, 2]
        status(race, "settled", exposure=False)
        assert provider_receipts() == 1

        for mode, expected, state, sends in (
            ("crash_before", 71, "dispatch_authorized", 0),
            ("crash_after", 72, "dispatch_authorized", 1),
            ("expire_after", 2, "unresolved", 0),
            ("expire_during_tls", 2, "unresolved", 0),
            ("fail_settlement", 2, "unresolved", 1),
        ):
            record = lab.fresh(relay_ip, ca)
            baseline = provider_receipts()
            lab.run(mode, record, expected=expected)
            lab.run("run", record, expected=2)
            status(record, state, exposure=True)
            assert provider_receipts() == baseline + sends

        for fault in (
            "missing",
            "inconsistent",
            "timeout",
            "drop",
            "malformed",
            "tool",
            "wrong_name",
            "wrong_ca",
        ):
            lab.exec_python(
                "provider",
                "from pathlib import Path; import sys; Path('/tmp/fault').write_text(sys.argv[1])",
                fault,
            )
            record = lab.fresh(relay_ip, ca)
            baseline = provider_receipts()
            lab.run("run", record, expected=1 if fault in {"missing", "inconsistent"} else 2)
            lab.run("run", record, expected=2)
            status(record, "unresolved", exposure=True)
            assert provider_receipts() == baseline + int(fault not in {"wrong_name", "wrong_ca"})

        record = lab.fresh(relay_ip, ca)
        baseline = provider_receipts()
        lab.run("cancel", record)
        lab.run("run", record, expected=2)
        status(record, "cancelled", exposure=False)
        assert provider_receipts() == baseline

        after = lab.fresh(relay_ip, ca)
        assert provider_receipts() == baseline
        docker("kill", "--signal", "KILL", relay)
        assert lab.owned("container", client, lab.containers["stage-client"][1])["State"]["Running"]
        lab.run("run", after, expected=2)
        status(after, "unresolved", exposure=True)
        assert provider_receipts() == baseline
        print(
            f"Stage A TLS receipts: 0 before relay, 1 in race, {baseline} before cutoff, "
            "0 additional after cutoff"
        )
    finally:
        lab.cleanup()
