English | [中文](README_zh.md)

# Chaos Mesh MCP Server

An MCP server that lets an AI assistant run Chaos Mesh experiments, tuned for Amazon EKS.

> Use it for interactive exploration in **non-production** clusters. For scheduled or production
> experiments, use a pipeline with approvals and automatic stop conditions.

## Quick start

You need `kubectl` access to a cluster with Chaos Mesh, and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/RadiumGu/Chaosmesh-MCP.git && cd Chaosmesh-MCP
./scripts/setup.sh --namespaces my-app
```

Then add the server to your MCP client:

```json
{
  "mcpServers": {
    "chaosmesh-mcp": {
      "command": "uvx",
      "args": [
        "--from", "git+https://github.com/RadiumGu/Chaosmesh-MCP.git",
        "chaosmesh-mcp",
        "--kubeconfig", "/path/to/Chaosmesh-MCP/chaos-mesh-mcp-kubeconfig"
      ],
      "env": {"CHAOS_ALLOWED_NAMESPACES": "my-app"}
    }
  }
}
```

See [docs/setup.md](docs/setup.md) for authentication, permissions and upgrading.

## Tools

| Group | Tools |
|---|---|
| Pod | `pod_kill` `pod_failure` `container_kill` `pod_cpu_stress` `pod_memory_stress` |
| Network | `network_delay` `network_loss` `network_corrupt` `network_duplicate` `network_bandwidth` `network_partition` |
| Application | `dns_chaos` `http_chaos` `io_chaos` `time_chaos` `kernel_chaos` |
| Host (needs chaosd) | `host_cpu_stress` `host_memory_stress` `host_disk_fill` `host_read_payload` `host_write_payload` |
| Istio | `inject_delay_fault` `remove_delay_fault` |
| Experiments | `list_experiments` `get_experiment_status` `delete_experiment` |
| Cluster | `health_check` `list_namespaces` `list_services_in_namespace` `get_logs` `load_generate` `get_load_test_results` |

A typical session: `health_check` → `network_delay` → `get_experiment_status` until `injected` →
observe the application → `delete_experiment` or wait for `recovered`.

## Safe defaults

- Pod faults affect **one pod** unless `mode` says otherwise. Network faults with `direction` `from` or
  `both` also affect all pods of `target_service`.
- Every Chaos Mesh fault has a duration, at most `CHAOS_MAX_DURATION`. The Istio delay is the
  exception and must be removed by hand.
- A fault is refused when the service has no running pods.
- `kube-system`, `kube-public`, `kube-node-lease` and `chaos-mesh` cannot be targeted.
- Creating an experiment does not prove that it works. Use `get_experiment_status`.

| Variable | Default | Purpose |
|---|---|---|
| `CHAOS_ALLOWED_NAMESPACES` | empty (all but protected) | Comma-separated target namespaces |
| `CHAOS_MAX_DURATION` | `1h` | Longest allowed duration |
| `CHAOS_MESH_NAMESPACE` | `chaos-mesh` | Where Chaos Mesh is installed |

## Code structure

```
src/chaosmesh_mcp/
├── server.py        entry point, error reporting
├── config.py        settings from environment variables
├── validation.py    input rules, same as the Chaos Mesh webhooks
├── kube.py          the only module that talks to Kubernetes
├── experiments.py   create, list, inspect, delete
└── tools/           one module per fault domain
deploy/              RBAC
scripts/             setup, CRD schema update
tests/               offline tests against the official CRD schemas
```

To add a fault, add a function to a module in `tools/` and a case to `INJECTIONS` in
`tests/test_tools.py`.

```bash
uv run --group dev pytest
```

## License

MIT
