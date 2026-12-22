from generator.utils import config_error


def rule(services, settings):
    if not services.get("triangles"):
        return
    if not services.get("triangles-receive"):
        config_error("TRI requires its receive adapter")
    for name in ("triangles", "triangles-receive"):
        service = services[name]
        if service.get("ports") or service.get("deploy", {}).get("replicas", 1) != 1:
            config_error("TRI RPC must remain private and the dedicated wallet must not be scaled")
        service.pop("ports", None)
    for name in ("backend", "worker"):
        if name in services:
            # Force the reviewed TRI-enabled application rather than the ordinary stable image.
            services[name]["image"] = "${TRI_BITCART_IMAGE:?provide reviewed TRI-enabled Bitcart image}"
