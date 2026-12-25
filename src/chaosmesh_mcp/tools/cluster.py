"""Read-only cluster information, plus helpers for the demo load generator."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import urlopen

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import ExperimentService
from chaosmesh_mcp.kube import TIMEOUT

MAX_REQUESTS = 1000


def health(service_: ExperimentService) -> dict:
    kube, namespace = service_.kube, service_.settings.chaos_mesh_namespace
    status = {"kubernetes": "unknown", "chaos_mesh": "unknown",
              "timestamp": datetime.now(timezone.utc).isoformat()}
    try:
        status["cluster"] = kube.server
        pods = kube.pods(namespace, "app.kubernetes.io/component=controller-manager")
        status["kubernetes"] = "healthy"
        ready = sum(all(c.ready for c in p.status.container_statuses or [])
                    for p in pods if p.status.phase == "Running")
        status["chaos_mesh_controllers"] = ready
        status["chaos_mesh"] = "healthy" if ready else "unhealthy - no ready controllers"
    except Exception as e:
        status["error"] = str(e)
    return status


def register(tool, service_: ExperimentService) -> None:
    kube = service_.kube

    @tool
    def health_check() -> dict:
        """Check the connection, show which cluster is used, and check the Chaos Mesh controllers."""
        return health(service_)

    @tool
    def list_namespaces() -> dict:
        """List the namespaces in the cluster."""
        items = kube.core.list_namespace(_request_timeout=TIMEOUT).items
        return {
            "namespaces": [{"name": n.metadata.name, "status": n.status.phase,
                            "labels": n.metadata.labels or {}} for n in items],
            "total_count": len(items),
        }

    @tool
    def list_services_in_namespace(namespace: str = "default") -> dict:
        """
        List the services in a namespace.

        Args:
            namespace: Namespace to read.
        """
        items = kube.core.list_namespaced_service(v.namespace(namespace), _request_timeout=TIMEOUT).items
        return {
            "namespace": namespace,
            "services": [{
                "name": s.metadata.name, "type": s.spec.type, "cluster_ip": s.spec.cluster_ip,
                "ports": [{"port": p.port, "target_port": p.target_port, "protocol": p.protocol}
                          for p in s.spec.ports or []],
                "selector": s.spec.selector or {},
            } for s in items],
            "total_count": len(items),
        }

    def service_logs(service_name: str, namespace: str, container: str | None, lines: int) -> dict:
        v.label_value(service_name, "service_name")
        _, pods = kube.find_service_pods(service_name, v.namespace(namespace))
        return {p.metadata.name: kube.logs(p.metadata.name, namespace, container, lines) for p in pods}

    @tool
    def get_logs(service_name: str, namespace: str = "default", container_name: str | None = None,
                 tail_lines: int = 50) -> dict:
        """
        Read the latest log lines of all pods of a service.

        Args:
            service_name: Service name.
            namespace: Namespace of the service.
            container_name: Needed when the pods have more than one container.
            tail_lines: Number of lines per pod.
        """
        return service_logs(service_name, namespace, container_name, v.positive(tail_lines, "tail_lines"))

    @tool
    def get_load_test_results() -> str:
        """Read the output of the 'loadgenerator' demo deployment in the default namespace."""
        return next(iter(service_logs("loadgenerator", "default", "main", 20).values()))

    @tool
    def load_generate(rate: int) -> dict:
        """
        Send requests to http://localhost:80, for example a port-forwarded demo application.

        Args:
            rate: Number of requests to send, up to 1000.
        """
        if not 1 <= rate <= MAX_REQUESTS:
            raise v.ValidationError(f"rate must be between 1 and {MAX_REQUESTS}.")

        def request(_: int) -> str:
            try:
                with urlopen("http://localhost:80", timeout=5) as response:
                    return str(response.status)
            except HTTPError as e:
                return str(e.code)
            except Exception as e:
                return type(e).__name__

        with ThreadPoolExecutor(max_workers=min(rate, 100)) as pool:
            return {"requests": rate, "results": dict(Counter(pool.map(request, range(rate))))}
