"""Opt-in Docker runtime probe of the generated MAZA bridge/secret contract.

The probe substitutes inert Python socket listeners for all application and
currency images. Both bridges are internal and no ports are published. This
does not start a blockchain, wallet or Bitcart production process.
"""

import os
import subprocess
import uuid

import oyaml as yaml
import pytest

from generator.generator import generate_config

CURRENCY = "maza"
PREFIX = "MAZA"
NODE = "mazacoin"
ADAPTER = NODE + "-receive"
PRIVATE = CURRENCY + "-rpc"
ADAPTER_PORT = "5013"
NATIVE_PORT = "12345"
SUBNET = "172.30.231.0/24"
PROBE_IMAGE = "python:3.12-slim"

# The native probe accepts only loopback. The adapter first proves that the
# two services share a namespace and that the UID can read its own secrets.
LISTENER = """
import socketserver
class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(b"review-only")
with socketserver.TCPServer((HOST, PORT), Handler) as server:
    server.serve_forever()
"""

NODE_PROBE = (
    """
import os
from pathlib import Path
assert os.getuid() == 10002
assert os.statvfs("/").f_flag & os.ST_RDONLY
config = Path("/run/secrets/maza-node-config")
assert config.read_text() == "fixture-config"
assert config.stat().st_uid == 10002 and config.stat().st_mode & 0o777 == 0o400
assert not Path("/run/secrets/maza-native-password").exists()
Path("/tmp/owner-test").write_text("disposable")
HOST, PORT = "127.0.0.1", 12345
"""
    + LISTENER
)

ADAPTER_PROBE = (
    """
import os
import socket
import time
from pathlib import Path
assert os.getuid() == 10001
assert os.statvfs("/").f_flag & os.ST_RDONLY
for filename, expected in (("maza-native-login", "fixture-login"), ("maza-native-password", "fixture-password")):
    secret = Path("/run/secrets") / filename
    assert secret.read_text() == expected
    assert secret.stat().st_uid == 10001 and secret.stat().st_mode & 0o777 == 0o400
assert not Path("/run/secrets/maza-node-config").exists()
for _ in range(30):
    try:
        with socket.create_connection(("127.0.0.1", 12345), timeout=1) as sock:
            assert sock.recv(64) == b"review-only"
        break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError("No native loopback listener in adapter namespace")
HOST, PORT = "0.0.0.0", int(os.environ["MAZA_PORT"])
"""
    + LISTENER
)

APP_PROBE = """
import ipaddress
import os
import socket
import time
host = os.environ["MAZA_HOST"]
port = int(os.environ["MAZA_PORT"])
assert os.environ["MAZA_LOGIN"] == "fixture"
assert os.environ["MAZA_PASSWORD"] == "x" * 32
for _ in range(30):
    try:
        with socket.create_connection((host, port), timeout=1) as sock:
            assert ipaddress.ip_address(sock.getsockname()[0]) in ipaddress.ip_network("172.30.231.0/24")
            assert sock.recv(64) == b"review-only"
        break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError("Application-facing listener unreachable")
try:
    with socket.create_connection((host, 12345), timeout=2):
        pass
except OSError:
    pass
else:
    raise AssertionError("Native loopback listener reachable from application")
print(socket.gethostbyname(host))
"""

OUTSIDE_PROBE = """
import socket
import sys
try:
    with socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=2):
        pass
except OSError:
    pass
else:
    raise AssertionError("Default-only service reached private adapter listener")
"""

IDLE = "import time; time.sleep(600)"


@pytest.mark.skipif(os.getenv("REQUIRE_RUNTIME_TOPOLOGY") != "1", reason="explicit disconnected Docker probe only")
def test_maza_runtime_topology(monkeypatch, tmp_path):
    monkeypatch.setenv("BITCART_CRYPTOS", CURRENCY)
    monkeypatch.setenv("BITCART_HOST", "example.invalid")
    env = {
        **os.environ,
        f"{PREFIX}_NODE_IMAGE": PROBE_IMAGE,
        f"{PREFIX}_RECEIVE_IMAGE": PROBE_IMAGE,
        f"{PREFIX}_BITCART_IMAGE": PROBE_IMAGE,
        f"{PREFIX}_RPC_CIDR": SUBNET,
        f"{PREFIX}_NATIVE_RPC_PORT": NATIVE_PORT,
        f"{PREFIX}_WALLET_ALIAS": "native:fixture",
        f"{PREFIX}_LOGIN": "fixture",
        f"{PREFIX}_PASSWORD": "x" * 32,
    }
    for key, contents, uid in (
        ("NODE_CONFIG_FILE", "fixture-config", 10002),
        ("NATIVE_LOGIN_FILE", "fixture-login", 10001),
        ("NATIVE_PASSWORD_FILE", "fixture-password", 10001),
    ):
        secret = tmp_path / key
        secret.write_text(contents, encoding="utf-8")
        secret.chmod(0o400)
        subprocess.run(["sudo", "-n", "chown", f"{uid}:{uid}", str(secret)], check=True, timeout=15)
        env[f"{PREFIX}_{key}"] = str(secret)

    generated = generate_config()
    services = generated["services"]
    # Keep the actual generated node/adapter networks, users, volume mounts
    # and secret paths. Remove unrelated application services and substitute
    # inert executable probes, never production entrypoints.
    assert services[NODE]["networks"] == [PRIVATE]
    assert services[ADAPTER]["network_mode"] == f"service:{NODE}"
    assert services[ADAPTER]["depends_on"] == [NODE]
    assert services[NODE]["volumes"] == [f"{NODE}_datadir:/data"]
    assert services[ADAPTER]["volumes"] == [f"{NODE}_receipts:/data"]
    assert generated["networks"][PRIVATE] == {
        "driver": "bridge",
        "ipam": {"config": [{"subnet": "${" + PREFIX + "_RPC_CIDR:?dedicated private Bitcart IPv4 CIDR}"}]},
    }
    selected = {}
    # Copy only the relevant generated keys, never a privileged/host-network
    # option or bind mount accidentally introduced by another component.
    allowed = {
        "image",
        "user",
        "read_only",
        "tmpfs",
        "cap_drop",
        "security_opt",
        "networks",
        "network_mode",
        "depends_on",
        "environment",
        "volumes",
        "secrets",
    }
    for name, command in ((NODE, NODE_PROBE), (ADAPTER, ADAPTER_PROBE)):
        service = services[name]
        assert not service.get("ports")
        assert service["image"].startswith("${" + PREFIX + "_")
        assert service["cap_drop"] == ["ALL"] and service["read_only"] is True
        selected[name] = {key: service[key] for key in allowed if key in service}
        selected[name].update(entrypoint=["python3", "-c"], command=[command], restart="no")
    for name in ("backend", "worker"):
        app = services[name]
        assert set(app["networks"]) == {"default", PRIVATE}
        assert app["image"].startswith("${" + PREFIX + "_BITCART_IMAGE:")
        selected[name] = {
            "image": app["image"],
            "networks": app["networks"],
            "environment": {key: value for key, value in app["environment"].items() if key.startswith(PREFIX + "_")},
            "entrypoint": ["python3", "-c"],
            "command": [IDLE],
            "user": "10001:10001",
            "read_only": True,
            "cap_drop": ["ALL"],
            "security_opt": ["no-new-privileges:true"],
        }
    selected["outside"] = {
        "image": PROBE_IMAGE,
        "networks": ["default"],
        "entrypoint": ["python3", "-c"],
        "command": [IDLE],
        "user": "10001:10001",
        "read_only": True,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges:true"],
    }
    volume_names = {f"{NODE}_datadir", f"{NODE}_receipts"}
    assert all(generated["volumes"][name] is None for name in volume_names)
    assert generated["secrets"].keys() == {
        f"{CURRENCY}-node-config",
        f"{CURRENCY}-native-login",
        f"{CURRENCY}-native-password",
    }
    cfg = {
        "services": selected,
        "networks": {
            "default": {"internal": True},
            PRIVATE: {**generated["networks"][PRIVATE], "internal": True},
        },
        "volumes": {name: generated["volumes"][name] for name in volume_names},
        "secrets": generated["secrets"],
    }
    compose = tmp_path / "compose.yaml"
    compose.write_text(yaml.dump(cfg), encoding="utf-8")
    project = f"{CURRENCY}-probe-{uuid.uuid4().hex[:12]}"
    base = ["docker", "compose", "-p", project, "-f", str(compose)]

    def run(*args, timeout=60):
        return subprocess.run(
            [*base, *args], env=env, text=True, capture_output=True, check=True, timeout=timeout
        ).stdout.strip()

    try:
        # Pull once outside the networks; none of the probes can reach mainnet.
        subprocess.run(["docker", "pull", PROBE_IMAGE], check=True, timeout=120)
        run("up", "-d", "--no-build", "--pull", "never", timeout=90)
        node_ns = run("exec", "-T", NODE, "python3", "-c", "import os; print(os.readlink('/proc/self/ns/net'))")
        adapter_ns = run("exec", "-T", ADAPTER, "python3", "-c", "import os; print(os.readlink('/proc/self/ns/net'))")
        assert node_ns == adapter_ns
        addresses = [run("exec", "-T", name, "python3", "-c", APP_PROBE) for name in ("backend", "worker")]
        assert addresses[0] == addresses[1]
        run("exec", "-T", "outside", "python3", "-c", OUTSIDE_PROBE, addresses[0], ADAPTER_PORT)
        for name in (NODE, ADAPTER, "backend", "worker", "outside"):
            container = run("ps", "-q", name)
            bindings = subprocess.run(
                ["docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", container],
                capture_output=True,
                text=True,
                check=True,
                timeout=15,
            ).stdout.strip()
            assert bindings in ("{}", "null")
    except Exception:
        # These are fixture-only messages, never actual node/wallet secrets.
        subprocess.run([*base, "logs", "--tail", "40"], env=env, check=False, timeout=20)
        raise
    finally:
        subprocess.run([*base, "down", "-v", "--remove-orphans"], env=env, check=True, timeout=90)
