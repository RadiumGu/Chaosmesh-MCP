"""Experiment lifecycle: create, list, inspect and delete Chaos Mesh resources."""

import uuid

from kubernetes.client.exceptions import ApiException

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.config import Settings
from chaosmesh_mcp.kube import KubeGateway

GROUP, VERSION = "chaos-mesh.org", "v1alpha1"
MANAGED_BY = {"app.kubernetes.io/managed-by": "chaosmesh-mcp"}

KINDS = (
    "PodChaos", "StressChaos", "NetworkChaos", "DNSChaos", "HTTPChaos",
    "IOChaos", "TimeChaos", "KernelChaos", "PhysicalMachineChaos",
)

# Experiment types accepted by delete_experiment / get_experiment_status, by prefix.
_TYPE_PREFIXES = {
    "POD_STRESS": "StressChaos", "POD_": "PodChaos", "CONTAINER_": "PodChaos",
    "NETWORK_": "NetworkChaos", "DNS_": "DNSChaos", "HTTP_": "HTTPChaos", "IO_": "IOChaos",
    "TIME_": "TimeChaos", "KERNEL_": "KernelChaos", "HOST_": "PhysicalMachineChaos",
}


def resolve_kind(type_or_kind: str) -> str:
    """Accept a kind ('DNSChaos'), a plural ('dnschaos') or a type ('DNS_CHAOS', 'POD_KILL')."""
    for kind in KINDS:
        if type_or_kind.lower() == kind.lower():
            return kind
    for prefix, kind in _TYPE_PREFIXES.items():
        if type_or_kind.upper().startswith(prefix):
            return kind
    raise v.ValidationError(f"Unknown experiment type: {type_or_kind!r}. Use one of: {', '.join(KINDS)}.")


def summarize(resource: dict) -> dict:
    """Reduce a resource to what is needed to judge whether the fault is active."""
    status = resource.get("status") or {}
    conditions = {c["type"]: c["status"] == "True" for c in status.get("conditions") or []}
    experiment = status.get("experiment") or {}
    records = experiment.get("containerRecords") or []
    stopping = experiment.get("desiredPhase") == "Stop"

    if stopping:
        phase = "recovered" if conditions.get("AllRecovered") else "recovering"
    elif conditions.get("AllInjected") and records:
        phase = "injected"
    else:
        phase = "injecting"

    errors = []
    for record in records:
        failed = [e.get("message", "") for e in record.get("events") or [] if e.get("type") == "Failed"]
        if failed:
            errors.append({"target": record.get("id"), "message": failed[-1]})

    spec = resource.get("spec", {})
    return {
        "name": resource["metadata"]["name"],
        "namespace": resource["metadata"].get("namespace"),
        "kind": resource.get("kind"),
        "action": spec.get("action"),
        "duration": spec.get("duration"),
        "created_at": resource["metadata"].get("creationTimestamp"),
        "phase": phase,
        "targets": [
            {
                "id": r.get("id"),
                "phase": r.get("phase"),
                "injected_count": r.get("injectedCount", 0),
                "recovered_count": r.get("recoveredCount", 0),
            }
            for r in records
        ],
        "errors": errors,
    }


class ExperimentService:
    def __init__(self, kube: KubeGateway, settings: Settings):
        self.kube = kube
        self.settings = settings

    def check_namespace(self, namespace: str) -> str:
        v.namespace(namespace)
        if namespace in self.settings.protected_namespaces:
            raise v.ValidationError(f"Namespace '{namespace}' is protected from fault injection.")
        allowed = self.settings.allowed_namespaces
        if allowed and namespace not in allowed:
            raise v.ValidationError(
                f"Namespace '{namespace}' is not in CHAOS_ALLOWED_NAMESPACES ({', '.join(sorted(allowed))})."
            )
        return namespace

    def selector(self, service: str, namespace: str) -> tuple[dict, int]:
        """Build a selector that is known to match running pods."""
        v.label_value(service)
        self.check_namespace(namespace)
        label, pods = self.kube.find_service_pods(service, namespace)
        return {"namespaces": [namespace], "labelSelectors": {label: service}}, len(pods)

    def inject_pods(
        self, kind: str, prefix: str, *, service: str, namespace: str,
        duration: str, mode: str, value: str, spec: dict,
    ) -> dict:
        """Create an experiment that targets the pods of a service."""
        v.experiment_duration(duration, self.settings.max_duration)
        target = v.mode_spec(mode, value)
        selector, matching = self.selector(service, namespace)
        result = self.create(kind, prefix, namespace, {"selector": selector, **target, "duration": duration, **spec})
        return {**result, "matching_pods": matching}

    def inject_hosts(self, prefix: str, *, address: list[str], duration: str, spec: dict) -> dict:
        """Create an experiment on hosts that run chaosd. Every address is affected."""
        if not address or not all(isinstance(a, str) and a.strip() for a in address):
            raise v.ValidationError("address must contain at least one host.")
        v.experiment_duration(duration, self.settings.max_duration)
        return self.create(
            "PhysicalMachineChaos", prefix, "default",
            {"mode": "all", "address": address, "duration": duration, **spec},
        )

    def create(self, kind: str, prefix: str, namespace: str, spec: dict) -> dict:
        body = {
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": kind,
            "metadata": {
                "name": f"{prefix}-{uuid.uuid4().hex[:8]}",
                "namespace": namespace,
                "labels": dict(MANAGED_BY),
            },
            "spec": spec,
        }
        # No retry: a timed-out request may still have created the experiment.
        self.kube.create(GROUP, VERSION, kind.lower(), namespace, body)
        return {**body, "next_step": "Call get_experiment_status to confirm that the fault is injected."}

    def status(self, type: str, name: str, namespace: str) -> dict:
        kind = resolve_kind(type)
        v.name(name)
        v.namespace(namespace)
        return summarize(self.kube.get(GROUP, VERSION, kind.lower(), namespace, name))

    def list(self, namespace: str, type: str | None = None) -> dict:
        v.namespace(namespace)
        kinds = [resolve_kind(type)] if type else KINDS
        experiments, unavailable = [], {}
        for kind in kinds:
            try:
                items = self.kube.list(GROUP, VERSION, kind.lower(), namespace)
            except ApiException as e:
                if e.status not in (403, 404):
                    raise
                # Say so, otherwise "no access" would look like "no experiments".
                unavailable[kind] = e.reason
                continue
            experiments += [summarize({"kind": kind, **item}) for item in items]
        result = {"namespace": namespace, "experiments": experiments, "total_count": len(experiments)}
        if unavailable:
            result["unavailable_kinds"] = unavailable
        return result

    def delete(self, type: str, name: str, namespace: str) -> dict:
        kind = resolve_kind(type)
        v.name(name)
        v.namespace(namespace)
        self.kube.delete(GROUP, VERSION, kind.lower(), namespace, name)
        return {
            "status": "deleting", "kind": kind, "name": name, "namespace": namespace,
            "next_step": "Chaos Mesh removes the resource only after recovery. "
                         "Call list_experiments until it is gone.",
        }
