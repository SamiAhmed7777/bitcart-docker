# MAZA Docker component — independent source review

This opt-in component adds `BITCART_CRYPTOS=maza` generation only; no
released images or production approval are implied. It does not register
TRI. Supply three independently reviewed immutable OCI image references
(digest pins): `MAZA_NODE_IMAGE`, `MAZA_RECEIVE_IMAGE`, and
`MAZA_BITCART_IMAGE`. The generator leaves required Compose interpolation
expressions, so the Compose engine refuses missing/empty values. Neither
image provenance nor the digest syntax is verified by the generator.

## Node and adapter contract

The node image must be an independently administered Maza Core node with
persistent /data, a dedicated wallet that can allocate legacy P2PKH
addresses, and configuration loaded from `MAZA_NODE_CONFIG_FILE`
(container path /run/secrets/maza-node-config). This environment variable
is implemented by the unpublished Bitcart MAZA node review image, not an
officially released image. The node runs as UID/GID 10002 with a read-only
root filesystem, dropped capabilities and a /tmp tmpfs; the node config
must be readable by UID 10002. The node must listen for native RPC only on loopback
within its container namespace; provide its explicit native RPC port.
The receive service shares that network namespace and the application
uses mazacoin:5013, not the native RPC. Neither port is published to the
host. Choose an explicit non-overlapping private `MAZA_RPC_CIDR`; the
component configures a dedicated bridge from that operator-selected subnet. The adapter runs as UID/GID
10001, without capabilities and with a read-only root filesystem and
dedicated /data receipt volume. No node or adapter replication.

Additional required settings: `MAZA_NATIVE_RPC_PORT`,
`MAZA_WALLET_ALIAS`, `MAZA_LOGIN`, `MAZA_PASSWORD`,
`MAZA_NODE_CONFIG_FILE`, `MAZA_NATIVE_LOGIN_FILE`, and
`MAZA_NATIVE_PASSWORD_FILE`. Use distinct native RPC credentials, with
the native credentials in the two secret files matching the node
configuration. Restrict file access; native secret files must be readable
by UID 10001. The application-facing login/password are shared via
environment variables because the candidate backend consumes them that
way. Protect Docker inspection privileges. No credential defaults,
wallet seed, wallet import, host RPC port, Lightning or spending
operation is configured.

## Testing and outstanding dependencies

The MAZA application candidate is independent of TRI (Bitcart branch
`integration/maza-sdk-prerequisite`). It uses a locally reviewed SDK
wheel (1.19.5.0+maza.1), port 5013, eight decimal places, and a receive-only
native ledger. The disposable native fixture uses Maza Core commit
03e8f72746757b603d9855d3130cbffcd5100430 with regtest-only initialization
and compiler portability fixes. Its network-none acceptance is not
production MAZA node approval: mainnet chain sync and Hive/MinotaurX
validation, release of a supported SDK, independently audited OCI
images including a node implementing this contract, and real Compose
validation against those reviewed images/secrets remain prerequisites.

The adapter requires mainnet genesis identity, a peer, matched independent
header/block heights, an explicit false initial-block-download flag and
a fresh tip. It is receive-only; completed invoice reorganization
requires merchant reconciliation rather than replaying fulfillment.

For this review, run the upstream generator tests. They cover MAZA-only
selection, BTC coexistence, secret merging, required credential
placeholders, no native or adapter host port, image overrides and
single-instance guards. Do not start this configuration against mainnet
or actual funds as part of review.

### Network isolation

This successor explicitly allocates a dedicated `maza-rpc` bridge network
from the required `MAZA_RPC_CIDR` subnet, attaching the node and only
the backend/worker. The receive adapter shares the node namespace. The
application retains its default network for ordinary services; node and
adapter have no host RPC publishing. The bridge is not marked internal
because the independently configured node needs outbound peer connections.
Choose a non-overlapping private IPv4 subnet.

### Disconnected network runtime probe

The fork-only push CI also runs the generated node/adapter and backend/worker
network declarations using inert Python socket probes substituted for every
image. Both networks are made internal for this test, no host ports are
published, and only fixture credentials are mounted. It verifies a shared
node/adapter network namespace, actual UID-owned mode-0400 file secrets,
read-only roots, both application service routes to the adapter, failure to
reach native loopback RPC from those services, and failure of a default-only
service to connect to the adapter by numeric private IP. Containers, networks
and volumes are removed afterward. The fixture uses an ordinary Python test
image, not released node, adapter or Bitcart images; no blockchain is started.
This proves a runtime network boundary, not actual payment checkout or
production deployment. A full integrated run still requires the reviewed
real images, mainnet sync evidence and the released SDK. Never weaken the
loopback-only native fixture guard to make the production bridge test pass.
