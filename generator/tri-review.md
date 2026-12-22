# TRI Docker component — source review only

This candidate adds opt-in `BITCART_CRYPTOS=tri` generation, not released
images or production approval. A node image, the receive adapter image, and
a TRI-enabled Bitcart backend/worker image must be supplied by the operator
as independently reviewed immutable OCI image references (digest pins).
The generator leaves required Compose interpolation expressions; the
Compose engine refuses missing/empty values. It does not check image
provenance or validate the digest itself.

Required image references: `TRI_NODE_IMAGE`, `TRI_RECEIVE_IMAGE`, and
`TRI_BITCART_IMAGE`. The node image contract is an independently administered
Classic node using /data and reading its configuration from
`TRI_NODE_CONFIG_FILE` (container path /run/secrets/tri-node-config). No
officially released image satisfying that contract exists yet. The node
runs as UID/GID 10002 with a read-only root filesystem, dropped
capabilities, and a /tmp tmpfs for Classic's owner-only temporary RPC
configuration. The mounted config must be readable by UID 10002; the
review candidate launcher accepts only RPC user, password and port.
Bind its
native RPC to loopback in its container namespace. The adapter shares this
network namespace; nothing publishes either RPC port to the host. The
application connects to triangles:5012 only. An explicit non-overlapping private `TRI_RPC_CIDR` is required; the
component configures a dedicated bridge from that operator-selected subnet.

Required other settings: `TRI_NATIVE_RPC_PORT`, `TRI_WALLET_ALIAS`,
`TRI_LOGIN`, `TRI_PASSWORD`, `TRI_NODE_CONFIG_FILE`,
`TRI_NATIVE_LOGIN_FILE`, and `TRI_NATIVE_PASSWORD_FILE`.
Use distinct native credentials; native password files must be readable by
the adapter UID 10001 and inaccessible to unrelated users. Configure the
node with the same native credentials as the two native secret files.
The application-facing credentials use environment variables because the
candidate backend does; those values are shared with the adapter and
must be protected from Docker inspection by unrelated users. No default
password, seed, wallet import, spending RPC or host port is configured.
The adapter rejects short passwords and unavailable chain evidence.

This component is for review of the connected-mainnet topology only:
network-none isolated funding is tested separately in the Bitcart
repository. Production node provisioning, mainnet sync, Docker Compose
validation with real reviewed image digests and secrets, and the released
TRI SDK package are all still prerequisites. The adapter handles only
one dedicated native wallet alias and requires merchant reconciliation
after a completed invoice loses canonical confirmation.

Do not run the generated configuration against mainnet or actual funds as
part of the review. Run generator tests from the upstream repository;
the tests exercise selection, optional top-level secret merging, missing
credential placeholders, no host exposure even with an exposure flag,
independent image override, default BTC regression, and single-instance
node restrictions.

### Network isolation

This successor explicitly allocates a dedicated `tri-rpc` bridge network
from the required `TRI_RPC_CIDR` subnet, attaching the node and only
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
