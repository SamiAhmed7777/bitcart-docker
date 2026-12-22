import json
import os
import shutil
import subprocess

import oyaml as yaml
import pytest

from generator.generator import generate_config


def test_tri_compose_config(monkeypatch, tmp_path):
    if not shutil.which("docker"):
        assert os.getenv("REQUIRE_COMPOSE_VALIDATION") != "1", "Docker Compose is required in this CI job"
        pytest.skip("Docker is not installed")
    version = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True, check=False)
    if version.returncode:
        assert os.getenv("REQUIRE_COMPOSE_VALIDATION") != "1", "Docker Compose is required in this CI job"
        pytest.skip("Docker Compose is not installed")
    monkeypatch.setenv("BITCART_CRYPTOS", "tri")
    monkeypatch.setenv("BITCART_HOST", "example.invalid")
    # No image is downloaded or run. These references are intentionally fictitious.
    env = {
        **os.environ,
        "TRI_NODE_IMAGE": "example.invalid/tri-node:fixture",
        "TRI_RECEIVE_IMAGE": "example.invalid/tri-receive:fixture",
        "TRI_BITCART_IMAGE": "example.invalid/tri-app:fixture",
        "TRI_RPC_CIDR": "172.30.230.0/24",
        "TRI_NATIVE_RPC_PORT": "12345",
        "TRI_WALLET_ALIAS": "native:fixture",
        "TRI_LOGIN": "fixture",
        "TRI_PASSWORD": "x" * 32,
    }
    for key in ("NODE_CONFIG_FILE", "NATIVE_LOGIN_FILE", "NATIVE_PASSWORD_FILE"):
        secret = tmp_path / key
        secret.write_text("fixture-only", encoding="utf-8")
        secret.chmod(0o600)
        env[f"TRI_{key}"] = str(secret)
    compose = tmp_path / "compose.yaml"
    compose.write_text(yaml.dump(generate_config()), encoding="utf-8")
    cmd = ["docker", "compose", "-f", str(compose), "config", "--format", "json"]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    config = json.loads(result.stdout)
    services = config["services"]
    node = services["triangles"]
    assert not node.get("ports")
    assert node["user"] == "10002:10002"
    assert node["read_only"] is True
    assert "/tmp" in node["tmpfs"]
    assert node["cap_drop"] == ["ALL"]
    assert node["security_opt"] == ["no-new-privileges:true"]
    assert not services["triangles-receive"].get("ports")
    assert services["triangles-receive"]["network_mode"] == "service:triangles"
    assert {n for n, s in services.items() if "tri-rpc" in s.get("networks", {})} == {"triangles", "backend", "worker"}
    assert config["networks"]["tri-rpc"]["ipam"]["config"][0]["subnet"] == env["TRI_RPC_CIDR"]
    assert services["backend"]["environment"]["TRI_HOST"] == "triangles"
    assert services["worker"]["environment"]["TRI_PASSWORD"] == services["triangles-receive"]["environment"]["TRI_PASSWORD"]
    assert len(config["secrets"]) == 3
    for key in ("TRI_PASSWORD", "TRI_NODE_IMAGE", "TRI_RPC_CIDR"):
        missing = env.copy()
        missing.pop(key)
        failure = subprocess.run(cmd, env=missing, capture_output=True, text=True, check=False)
        assert failure.returncode != 0
