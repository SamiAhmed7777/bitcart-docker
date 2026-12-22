import json
import os
import shutil
import subprocess

import oyaml as yaml
import pytest

from generator.generator import generate_config


def test_maza_compose_config(monkeypatch, tmp_path):
    if not shutil.which("docker"):
        assert os.getenv("REQUIRE_COMPOSE_VALIDATION") != "1", "Docker Compose is required in this CI job"
        pytest.skip("Docker is not installed")
    version = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True, check=False)
    if version.returncode:
        assert os.getenv("REQUIRE_COMPOSE_VALIDATION") != "1", "Docker Compose is required in this CI job"
        pytest.skip("Docker Compose is not installed")
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    monkeypatch.setenv("BITCART_HOST", "example.invalid")
    # No image is downloaded or run. These references are intentionally fictitious.
    env = {
        **os.environ,
        "MAZA_NODE_IMAGE": "example.invalid/maza-node:fixture",
        "MAZA_RECEIVE_IMAGE": "example.invalid/maza-receive:fixture",
        "MAZA_BITCART_IMAGE": "example.invalid/maza-app:fixture",
        "MAZA_RPC_CIDR": "172.30.230.0/24",
        "MAZA_NATIVE_RPC_PORT": "12345",
        "MAZA_WALLET_ALIAS": "native:fixture",
        "MAZA_LOGIN": "fixture",
        "MAZA_PASSWORD": "x" * 32,
    }
    for key in ("NODE_CONFIG_FILE", "NATIVE_LOGIN_FILE", "NATIVE_PASSWORD_FILE"):
        secret = tmp_path / key
        secret.write_text("fixture-only", encoding="utf-8")
        secret.chmod(0o600)
        env[f"MAZA_{key}"] = str(secret)
    compose = tmp_path / "compose.yaml"
    compose.write_text(yaml.dump(generate_config()), encoding="utf-8")
    cmd = ["docker", "compose", "-f", str(compose), "config", "--format", "json"]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    config = json.loads(result.stdout)
    services = config["services"]
    node = services["mazacoin"]
    assert not node.get("ports")
    assert node["user"] == "10002:10002"
    assert node["read_only"] is True
    assert "/tmp" in node["tmpfs"]
    assert node["cap_drop"] == ["ALL"]
    assert node["security_opt"] == ["no-new-privileges:true"]
    assert not services["mazacoin-receive"].get("ports")
    assert services["mazacoin-receive"]["network_mode"] == "service:mazacoin"
    assert {n for n, s in services.items() if "maza-rpc" in s.get("networks", {})} == {"mazacoin", "backend", "worker"}
    assert config["networks"]["maza-rpc"]["ipam"]["config"][0]["subnet"] == env["MAZA_RPC_CIDR"]
    assert services["backend"]["environment"]["MAZA_HOST"] == "mazacoin"
    assert services["worker"]["environment"]["MAZA_PASSWORD"] == services["mazacoin-receive"]["environment"]["MAZA_PASSWORD"]
    assert len(config["secrets"]) == 3
    for key in ("MAZA_PASSWORD", "MAZA_NODE_IMAGE", "MAZA_RPC_CIDR"):
        missing = env.copy()
        missing.pop(key)
        failure = subprocess.run(cmd, env=missing, capture_output=True, text=True, check=False)
        assert failure.returncode != 0
