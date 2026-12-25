[English](README.md) | 中文

# Chaos Mesh MCP Server

让 AI 助手执行 Chaos Mesh 混沌实验的 MCP 服务，针对 Amazon EKS 做了适配。

> 适合在**非生产**集群做交互式探索。定时执行或生产环境的实验，请使用带审批和自动停止条件的流水线。

## 快速开始

需要能用 `kubectl` 访问已安装 Chaos Mesh 的集群，并安装 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/RadiumGu/Chaosmesh-MCP.git && cd Chaosmesh-MCP
./scripts/setup.sh --namespaces my-app
```

然后在 MCP 客户端中添加：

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

认证、权限和升级说明见 [docs/setup.md](docs/setup.md)（英文）。

## 工具

| 分组 | 工具 |
|---|---|
| Pod | `pod_kill` `pod_failure` `container_kill` `pod_cpu_stress` `pod_memory_stress` |
| 网络 | `network_delay` `network_loss` `network_corrupt` `network_duplicate` `network_bandwidth` `network_partition` |
| 应用 | `dns_chaos` `http_chaos` `io_chaos` `time_chaos` `kernel_chaos` |
| 主机（需要 chaosd） | `host_cpu_stress` `host_memory_stress` `host_disk_fill` `host_read_payload` `host_write_payload` |
| Istio | `inject_delay_fault` `remove_delay_fault` |
| 实验管理 | `list_experiments` `get_experiment_status` `delete_experiment` |
| 集群 | `health_check` `list_namespaces` `list_services_in_namespace` `get_logs` `load_generate` `get_load_test_results` |

典型过程：`health_check` → `network_delay` → 用 `get_experiment_status` 查到 `injected` →
观察应用 → `delete_experiment`，或等到 `recovered`。

## 默认安全设置

- Pod 类故障默认只影响 **1 个 Pod**，除非用 `mode` 指定。网络故障的 `direction` 为 `from` 或
  `both` 时，还会影响 `target_service` 的全部 Pod。
- 所有 Chaos Mesh 故障都有时长，且不超过 `CHAOS_MAX_DURATION`。Istio 延迟例外，必须手动移除。
- 服务没有运行中的 Pod 时，拒绝注入。
- 不能对 `kube-system`、`kube-public`、`kube-node-lease`、`chaos-mesh` 注入故障。
- 实验创建成功不等于故障已生效，要用 `get_experiment_status` 确认。

| 环境变量 | 默认值 | 作用 |
|---|---|---|
| `CHAOS_ALLOWED_NAMESPACES` | 空（除受保护的以外都允许） | 允许注入的命名空间，逗号分隔 |
| `CHAOS_MAX_DURATION` | `1h` | 允许的最长时长 |
| `CHAOS_MESH_NAMESPACE` | `chaos-mesh` | Chaos Mesh 的安装位置 |

## 代码结构

```
src/chaosmesh_mcp/
├── server.py        入口，统一错误处理
├── config.py        环境变量配置
├── validation.py    输入校验，规则与 Chaos Mesh webhook 一致
├── kube.py          唯一访问 Kubernetes 的模块
├── experiments.py   创建、列出、查询、删除实验
└── tools/           每类故障一个模块
deploy/              RBAC 权限
scripts/             安装脚本、CRD schema 更新脚本
tests/               离线测试，对照官方 CRD schema
```

新增故障类型：在 `tools/` 的对应模块加一个函数，并在 `tests/test_tools.py` 的 `INJECTIONS` 加一条用例。

```bash
uv run --group dev pytest
```

## 许可证

MIT
