# Setup

## Chaos Mesh

If Chaos Mesh is missing, `scripts/setup.sh --install-chaos-mesh` installs it with Helm. On EKS the
runtime must be containerd:

```bash
helm upgrade --install chaos-mesh chaos-mesh --repo https://charts.chaos-mesh.org \
  --namespace chaos-mesh --create-namespace \
  --set chaosDaemon.runtime=containerd \
  --set chaosDaemon.socketPath=/run/containerd/containerd.sock
```

## Authentication

| | Service account (`scripts/setup.sh`) | Your own kubeconfig |
|---|---|---|
| Permissions | Selected namespaces only | Everything your user can do |
| Credential | Token in a file, 8 hours by default | Short-lived, from `aws eks get-token` |
| Renewal | Run the script again | Automatic |
| Use for | Shared or long sessions | Quick tests |

```bash
./scripts/setup.sh --namespaces app-a,app-b --token-duration 4h
chaosmesh-mcp --kubeconfig ./chaos-mesh-mcp-kubeconfig
```

The kubeconfig contains a credential. It is readable by your user only and ignored by git.

`health_check` shows the cluster endpoint in use. Check it before the first experiment.

## Permissions

`deploy/rbac-base.yaml` allows listing namespaces and reading the Chaos Mesh pods.
`deploy/rbac-namespace.yaml` is applied per target namespace: it allows creating and deleting
experiments, and reading pods, services and logs. The server never needs write access to pods.

These need extra permissions on purpose, because they reach beyond a namespace or need other products:

- **Kernel faults** can affect the whole node: add `kernelchaos` to the role.
- **Host faults**: a ClusterRole for `physicalmachinechaos` with `get`, `list`, `create`, `delete`
  and `use`.
- **Istio delay**: `virtualservices` in `networking.istio.io` with `get`, `create`, `delete`.

## Transports

`stdio` is the default. `sse` and `streamable-http` have no authentication and only listen on
127.0.0.1. To use them from another machine, forward the port over SSH.

## Upgrading from 0.1

Tool names are unchanged. Behavior that changed:

- `mode` defaults to `one`. Some network and application faults used `all` before.
- `network_partition` and `network_bandwidth` have a `duration` (default `1m`). They used to run until deleted.
- `io_chaos` requires `volume_path`, and `kernel_chaos` requires `fail_kern_request`.
- Arguments that never had an effect are gone: `scope` (DNS), `time` (host memory) and
  `payload_process_num` (disk fill).
- The `service://all` resource is gone. It returned an MCP configuration, not services.
- `setup-eks-permissions.sh` and `setup-uvx.sh` are replaced by `scripts/setup.sh`.

Version 0.1 granted cluster-wide permissions and a one-year token. Remove them after you switch.
Deleting the service account also invalidates its tokens:

```bash
kubectl delete clusterrolebinding chaos-mesh-mcp-binding chaos-mesh-mcp-cross-namespace-binding
kubectl delete clusterrole chaos-mesh-mcp-role chaos-mesh-mcp-cross-namespace-role
kubectl delete serviceaccount chaos-mesh-mcp -n default
```

## Troubleshooting

| Problem | Check |
|---|---|
| `Environment check failed` | `kubectl get pods -n chaos-mesh` |
| `Kubernetes API error 401` | The token expired. Run `scripts/setup.sh` again |
| `Kubernetes API error 403` | Run `scripts/setup.sh` for that namespace |
| `No running pods found` | `kubectl get pods -n <namespace> --show-labels` |
| Stays in `injecting` | The `errors` field, then the chaos-controller-manager logs |
