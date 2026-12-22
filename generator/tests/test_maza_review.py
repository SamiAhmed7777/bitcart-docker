import pytest

from generator.generator import generate_config, generate_metadata
from generator.utils import ConfigError


def test_maza_review_component(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "btc,maza")
    config = generate_config()
    services = config["services"]
    assert generate_metadata()["cryptos"] == ["btc", "maza"]
    assert services["bitcoin"]
    assert "triangles" not in services
    assert "triangles-receive" not in services
    assert services["mazacoin"]["image"].startswith("${MAZA_NODE_IMAGE:?")
    node = services["mazacoin"]
    assert node["user"] == "10002:10002"
    assert node["read_only"] is True
    assert node["tmpfs"] == ["/tmp"]
    assert node["cap_drop"] == ["ALL"]
    assert node["security_opt"] == ["no-new-privileges:true"]
    adapter = services["mazacoin-receive"]
    assert adapter["image"].startswith("${MAZA_RECEIVE_IMAGE:?")
    assert adapter["environment"]["MAZA_NETWORK"] == "mainnet"
    assert adapter["environment"]["MAZA_PORT"] == "5013"
    assert adapter["environment"]["MAZA_RPC_CIDR"].startswith("${MAZA_RPC_CIDR:?")
    assert adapter["environment"]["MAZA_NATIVE_RPC_PORT"].startswith("${MAZA_NATIVE_RPC_PORT:?")
    assert adapter["environment"]["MAZA_WALLET_ALIAS"].startswith("${MAZA_WALLET_ALIAS:?")
    assert adapter["network_mode"] == "service:mazacoin"
    assert adapter["user"] == "10001:10001"
    assert adapter["read_only"] is True
    assert adapter["cap_drop"] == ["ALL"]
    assert adapter["security_opt"] == ["no-new-privileges:true"]
    for service in (services["mazacoin"], adapter):
        assert "ports" not in service
        assert "expose" not in service
    assert config["secrets"].keys() == {"maza-native-login", "maza-native-password", "maza-node-config"}
    for name in ("maza-native-login", "maza-native-password", "maza-node-config"):
        assert config["secrets"][name]["file"].startswith("${MAZA_")
    assert services["mazacoin"]["environment"]["MAZA_NODE_CONFIG_FILE"] == "/run/secrets/maza-node-config"
    assert services["mazacoin"]["secrets"] == ["maza-node-config"]
    assert adapter["secrets"] == ["maza-native-login", "maza-native-password"]
    assert adapter["environment"]["MAZA_NATIVE_LOGIN_FILE"] == "/run/secrets/maza-native-login"
    assert adapter["environment"]["MAZA_NATIVE_PASSWORD_FILE"] == "/run/secrets/maza-native-password"
    for name in ("backend", "worker"):
        service = services[name]
        assert "mazacoin-receive" in service["depends_on"]
        assert service["image"].startswith("${MAZA_BITCART_IMAGE:?")
        for key in ("MAZA_LOGIN", "MAZA_PASSWORD", "MAZA_PORT", "MAZA_NETWORK"):
            assert service["environment"][key] == adapter["environment"][key]
        assert service["environment"]["MAZA_HOST"] == "mazacoin"
        assert service["environment"]["MAZA_LOGIN"].startswith("${MAZA_LOGIN:?")
        assert service["environment"]["MAZA_PASSWORD"].startswith("${MAZA_PASSWORD:?")
        assert service["environment"]["MAZA_LIGHTNING"] == "false"


def test_maza_not_enabled_by_default():
    config = generate_config()
    assert "mazacoin" not in config["services"]
    assert "mazacoin-receive" not in config["services"]
    assert "secrets" not in config
    assert config["services"]["backend"]["image"].startswith("bitcart/bitcart:")


def test_maza_no_rpc_exposure_even_with_generator_flag(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    monkeypatch.setenv("BITCART_MAZACOIN_EXPOSE", "true")
    config = generate_config()
    assert "ports" not in config["services"]["mazacoin"]


def test_maza_multiple_node_replicas_rejected(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    monkeypatch.setenv("BITCART_MAZACOIN_SCALE", "2")
    with pytest.raises(ConfigError, match="must not be scaled"):
        generate_config()


def test_maza_selected_without_btc(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    config = generate_config()
    assert generate_metadata()["cryptos"] == ["maza"]
    assert "mazacoin" in config["services"]
    assert "bitcoin" not in config["services"]
    assert "triangles" not in config["services"]


def test_maza_adapter_multiple_replicas_rejected(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    monkeypatch.setenv("BITCART_MAZACOIN-RECEIVE_SCALE", "2")
    with pytest.raises(ConfigError, match="must not be scaled"):
        generate_config()


def test_maza_dedicated_rpc_network(monkeypatch):
    monkeypatch.setenv("BITCART_CRYPTOS", "maza")
    config = generate_config()
    services = config["services"]
    assert config["networks"]["maza-rpc"]["ipam"]["config"] == [
        {"subnet": "${MAZA_RPC_CIDR:?dedicated private Bitcart IPv4 CIDR}"}
    ]
    assert services["mazacoin"]["networks"] == ["maza-rpc"]
    assert services["mazacoin-receive"]["network_mode"] == "service:mazacoin"
    assert {name for name, service in services.items() if "maza-rpc" in service.get("networks", [])} == {
        "mazacoin",
        "backend",
        "worker",
    }
    for name in ("backend", "worker"):
        assert "default" in services[name]["networks"]
