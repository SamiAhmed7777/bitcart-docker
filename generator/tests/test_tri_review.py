import pytest

from generator.generator import generate_config, generate_metadata
from generator.utils import ConfigError


def test_tri_review_component(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "btc,tri")
    config = generate_config()
    services = config["services"]
    assert generate_metadata()["cryptos"] == ["btc", "tri"]
    assert services["bitcoin"]
    assert services["triangles"]["image"].startswith("${TRI_NODE_IMAGE:?")
    node = services["triangles"]
    assert node["user"] == "10002:10002"
    assert node["read_only"] is True
    assert node["tmpfs"] == ["/tmp"]
    assert node["cap_drop"] == ["ALL"]
    assert node["security_opt"] == ["no-new-privileges:true"]
    adapter = services["triangles-receive"]
    assert adapter["image"].startswith("${TRI_RECEIVE_IMAGE:?")
    assert adapter["network_mode"] == "service:triangles"
    assert adapter["user"] == "10001:10001"
    assert adapter["read_only"] is True
    assert adapter["cap_drop"] == ["ALL"]
    assert adapter["security_opt"] == ["no-new-privileges:true"]
    for service in (services["triangles"], adapter):
        assert "ports" not in service
        assert "expose" not in service
    assert config["secrets"].keys() == {"tri-native-login", "tri-native-password", "tri-node-config"}
    for name in ("tri-native-login", "tri-native-password", "tri-node-config"):
        assert config["secrets"][name]["file"].startswith("${TRI_")
    assert adapter["environment"]["TRI_NATIVE_PASSWORD_FILE"] == "/run/secrets/tri-native-password"
    for name in ("backend", "worker"):
        service = services[name]
        assert "triangles-receive" in service["depends_on"]
        assert service["image"].startswith("${TRI_BITCART_IMAGE:?")
        for key in ("TRI_LOGIN", "TRI_PASSWORD", "TRI_PORT", "TRI_NETWORK"):
            assert service["environment"][key] == adapter["environment"][key]
        assert service["environment"]["TRI_HOST"] == "triangles"
        assert service["environment"]["TRI_LIGHTNING"] == "false"


def test_tri_not_enabled_by_default():
    config = generate_config()
    assert "triangles" not in config["services"]
    assert "triangles-receive" not in config["services"]
    assert "secrets" not in config
    assert config["services"]["backend"]["image"].startswith("bitcart/bitcart:")


def test_tri_no_rpc_exposure_even_with_generator_flag(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "tri")
    monkeypatch.setenv("BITCART_TRIANGLES_EXPOSE", "true")
    config = generate_config()
    assert "ports" not in config["services"]["triangles"]


def test_tri_multiple_node_replicas_rejected(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "tri")
    monkeypatch.setenv("BITCART_TRIANGLES_SCALE", "2")
    with pytest.raises(ConfigError, match="must not be scaled"):
        generate_config()


def test_tri_dedicated_rpc_network(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "tri")
    config = generate_config()
    services = config["services"]
    assert config["networks"]["tri-rpc"]["ipam"]["config"] == [
        {"subnet": "${TRI_RPC_CIDR:?dedicated private Bitcart IPv4 CIDR}"}
    ]
    assert services["triangles"]["networks"] == ["tri-rpc"]
    assert services["triangles-receive"]["network_mode"] == "service:triangles"
    assert {name for name, service in services.items() if "tri-rpc" in service.get("networks", [])} == {
        "triangles",
        "backend",
        "worker",
    }
    for name in ("backend", "worker"):
        assert "default" in services[name]["networks"]
