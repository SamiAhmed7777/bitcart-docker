from generator.utils import config_error


def rule(services, settings):
    if not services.get("mazacoin"):
        return
    if not services.get("mazacoin-receive"):
        config_error("MAZA requires its receive adapter")
    for name in ("mazacoin", "mazacoin-receive"):
        service = services[name]
        if service.get("ports") or service.get("deploy", {}).get("replicas", 1) != 1:
            config_error("MAZA RPC must remain private and the dedicated wallet must not be scaled")
        service.pop("ports", None)
    for name in ("backend", "worker"):
        if name in services:
            # Force the reviewed MAZA-enabled application rather than the ordinary stable image.
            services[name]["image"] = "${MAZA_BITCART_IMAGE:?provide reviewed MAZA-enabled Bitcart image}"
