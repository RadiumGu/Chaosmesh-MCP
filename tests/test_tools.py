import asyncio
import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from chaosmesh_mcp.config import Settings

SCHEMAS = json.loads((Path(__file__).parent / "crd_schemas.json").read_text())["spec"]
WEB = {"service": "web", "namespace": "shop"}
HOST = {"address": ["10.0.0.1:31767"]}

INJECTIONS = [
    ("pod_kill", WEB),
    ("pod_failure", WEB),
    ("container_kill", {**WEB, "container_names": ["app"]}),
    ("pod_cpu_stress", {**WEB, "container_names": ["app"], "workers": 2, "load": 80}),
    ("pod_memory_stress", {**WEB, "size": "256MB"}),
    ("network_delay", {**WEB, "latency": "200ms", "jitter": "10ms"}),
    ("network_delay", {**WEB, "direction": "both", "target_service": "pay"}),
    ("network_loss", {**WEB, "external_targets": ["api.example.com"]}),
    ("network_corrupt", WEB),
    ("network_duplicate", WEB),
    ("network_bandwidth", {**WEB, "rate": "1mbps"}),
    ("network_partition", {**WEB, "direction": "both", "external_targets": ["1.1.1.1"]}),
    ("dns_chaos", {**WEB, "patterns": ["example.com"]}),
    ("http_chaos", {**WEB, "path": "/pay", "method": "get"}),
    ("http_chaos", {**WEB, "action": "abort"}),
    ("http_chaos", {**WEB, "target": "Response", "action": "replace", "replace": {"code": 503}}),
    ("io_chaos", {**WEB, "volume_path": "/data", "path": "/data/*"}),
    ("io_chaos", {**WEB, "volume_path": "/data", "action": "fault", "errno": 5}),
    ("time_chaos", {**WEB, "time_offset": "-10m"}),
    ("kernel_chaos", {**WEB, "fail_kern_request": {"failtype": 0, "callchain": [{"funcname": "x"}]}}),
    ("host_cpu_stress", HOST),
    ("host_memory_stress", {**HOST, "size": "1MB"}),
    ("host_disk_fill", {**HOST, "size": "1M", "path": "/tmp/x"}),
    ("host_read_payload", {**HOST, "size": "1M", "path": "/dev/zero"}),
    ("host_write_payload", {**HOST, "size": "1M", "path": "/tmp/x"}),
]


@pytest.mark.parametrize("tool,args", INJECTIONS, ids=lambda x: x if isinstance(x, str) else "")
def test_injection_matches_crd_and_can_be_managed(call, kube, tool, args):
    created = call(tool, **args)
    assert "error" not in created, created
    kind, name, namespace = created["kind"], created["metadata"]["name"], created["metadata"]["namespace"]

    errors = [e.message for e in Draft7Validator(SCHEMAS[kind]).iter_errors(created["spec"])]
    assert errors == []
    assert created["spec"]["duration"] == "1m", "every fault must stop by itself"

    assert [e["name"] for e in call("list_experiments", namespace=namespace)["experiments"]] == [name]
    assert call("get_experiment_status", type=kind, name=name, namespace=namespace)["phase"] == "injecting"
    assert call("delete_experiment", type=kind, name=name, namespace=namespace)["status"] == "deleting"
    assert kube.objects == {}


def test_every_injection_tool_is_covered(call):
    other = {"list_experiments", "get_experiment_status", "delete_experiment", "health_check",
             "list_namespaces", "list_services_in_namespace", "get_logs", "get_load_test_results",
             "load_generate", "inject_delay_fault", "remove_delay_fault"}
    tools = {t.name for t in asyncio.run(call.server.list_tools())}
    assert tools == other | {name for name, _ in INJECTIONS}


@pytest.mark.parametrize("tool,args", [i for i in INJECTIONS if "service" in i[1]],
                         ids=lambda x: x if isinstance(x, str) else "")
def test_pod_faults_default_to_one_pod(call, tool, args):
    assert call(tool, **args)["spec"]["mode"] == "one"


def test_selector_uses_the_label_that_matched(call):
    spec = call("pod_kill", service="helm-web", namespace="shop")["spec"]
    assert spec["selector"]["labelSelectors"] == {"app.kubernetes.io/name": "helm-web"}


@pytest.mark.parametrize("tool,args,message", [
    ("network_loss", {"service": "missing"}, "No running pods"),
    ("network_delay", {"service": "web", "direction": "to\n  mode: all"}, "direction"),
    ("network_delay", {"service": "web", "direction": "from"}, "needs target_service"),
    ("network_partition", {"service": "web", "direction": "both"}, "needs external_targets"),
    ("network_partition", {"service": "web", "duration": ""}, "duration"),
    ("pod_kill", {"service": "web", "duration": "0s"}, "greater than zero"),
    ("pod_kill", {"service": "web", "duration": "2h"}, "exceeds the limit"),
    ("pod_kill", {"service": "web", "mode": "fixed"}, "positive integer"),
    ("pod_kill", {"service": "web", "mode": "fixed-percent", "value": "101"}, "between 1 and 100"),
    ("pod_kill", {"service": "web", "namespace": "kube-system"}, "protected"),
    ("pod_kill", {"service": "web", "namespace": "chaos-mesh"}, "protected"),
    ("network_delay", {"service": "web", "target_service": "pay", "target_namespace": "kube-system"}, "protected"),
    ("http_chaos", {"service": "web", "action": "replace"}, "needs the 'replace'"),
    ("io_chaos", {"service": "web", "volume_path": "/data", "action": "fault"}, "errno"),
    ("host_cpu_stress", {"address": []}, "at least one host"),
])
def test_bad_input_is_rejected_before_the_cluster(call, kube, tool, args, message):
    assert message in call(tool, **args)["error"]
    assert kube.objects == {}


def test_allowed_namespaces(make_call):
    call = make_call(Settings(allowed_namespaces=frozenset({"shop"})))
    assert "error" not in call("pod_kill", service="web", namespace="shop")
    assert "CHAOS_ALLOWED_NAMESPACES" in call("pod_kill", service="web", namespace="other")["error"]


@pytest.mark.parametrize("type,kind", [
    ("POD_KILL", "PodChaos"), ("CONTAINER_KILL", "PodChaos"), ("POD_STRESS_CPU", "StressChaos"),
    ("NETWORK_PARTITION", "NetworkChaos"), ("DNS_CHAOS", "DNSChaos"), ("dnschaos", "DNSChaos"),
    ("HOST_DISK_FILL", "PhysicalMachineChaos"),
])
def test_old_and_new_type_names(type, kind):
    from chaosmesh_mcp.experiments import resolve_kind
    assert resolve_kind(type) == kind


@pytest.mark.parametrize("desired,conditions,records,phase", [
    ("Run", {}, [], "injecting"),
    ("Run", {"AllInjected": "True"}, [], "injecting"),
    ("Run", {"AllInjected": "True"}, [{"id": "a", "phase": "Injected"}], "injected"),
    ("Stop", {"AllRecovered": "False"}, [{"id": "a", "phase": "Injected"}], "recovering"),
    ("Stop", {"AllRecovered": "True"}, [{"id": "a", "phase": "Not Injected"}], "recovered"),
])
def test_phase(desired, conditions, records, phase):
    from chaosmesh_mcp.experiments import summarize
    resource = {"metadata": {"name": "x"}, "status": {
        "conditions": [{"type": t, "status": s} for t, s in conditions.items()],
        "experiment": {"desiredPhase": desired, "containerRecords": records}}}
    assert summarize(resource)["phase"] == phase


def test_list_reports_kinds_it_cannot_read(call, kube):
    kube.list_errors["dnschaos"] = 403
    assert call("list_experiments", namespace="shop")["unavailable_kinds"] == {"DNSChaos": "Forbidden"}


def test_istio_delay_removes_only_its_own_resource(call, kube):
    call("inject_delay_fault", service="web", delay=2, namespace="shop")
    assert call("remove_delay_fault", service="web", namespace="shop")["status"] == "deleted"
    kube.objects["virtualservices", "shop", "web-delay"] = {"metadata": {"name": "web-delay"}}
    assert "not created by this server" in call("remove_delay_fault", service="web", namespace="shop")["error"]
