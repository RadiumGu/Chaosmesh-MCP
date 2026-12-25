"""HTTP delay through an Istio VirtualService, for clusters that use Istio."""

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import MANAGED_BY, ExperimentService

ISTIO = ("networking.istio.io", "v1", "virtualservices")


def register(tool, service_: ExperimentService) -> None:
    kube = service_.kube

    @tool
    def inject_delay_fault(service: str, delay: int, namespace: str = "default") -> dict:
        """
        Delay all requests to a service through Istio. This has NO automatic stop:
        call remove_delay_fault afterwards. Prefer http_chaos or network_delay.

        Args:
            service: Service name.
            delay: Delay in seconds.
            namespace: Namespace of the service.
        """
        v.name(service, "service")
        service_.check_namespace(namespace)
        v.positive(delay, "delay")
        created = kube.create(*ISTIO, namespace, {
            "apiVersion": "networking.istio.io/v1",
            "kind": "VirtualService",
            "metadata": {"name": f"{service}-delay", "namespace": namespace, "labels": dict(MANAGED_BY)},
            "spec": {"hosts": [service], "http": [{
                "fault": {"delay": {"fixedDelay": f"{delay}s", "percentage": {"value": 100}}},
                "route": [{"destination": {"host": service}}],
            }]},
        })
        return {**created, "warning": "This fault does not stop by itself. Call remove_delay_fault."}

    @tool
    def remove_delay_fault(service: str, namespace: str = "default") -> dict:
        """
        Remove a delay that was created by inject_delay_fault.

        Args:
            service: Service name.
            namespace: Namespace of the service.
        """
        v.name(service, "service")
        v.namespace(namespace)
        name = f"{service}-delay"
        labels = kube.get(*ISTIO, namespace, name)["metadata"].get("labels") or {}
        if not MANAGED_BY.items() <= labels.items():
            raise v.ValidationError(f"VirtualService '{name}' was not created by this server.")
        kube.delete(*ISTIO, namespace, name)
        return {"status": "deleted", "name": name, "namespace": namespace}
