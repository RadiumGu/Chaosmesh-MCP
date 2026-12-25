"""Pod lifecycle and resource stress faults."""

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import ExperimentService


def register(tool, service_: ExperimentService) -> None:
    inject = service_.inject_pods

    @tool
    def pod_kill(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                 namespace: str = "default") -> dict:
        """
        Kill pods of a service. This happens once; the workload controller recreates the pods.

        Args:
            service: Service name, matched against the pod labels app, app.kubernetes.io/name or k8s-app.
            duration: Kept for consistency; killing is a one-time action.
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count for fixed, or percentage for the percent modes.
            namespace: Namespace of the service.
        """
        return inject("PodChaos", "pod-kill", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec={"action": "pod-kill"})

    @tool
    def pod_failure(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                    namespace: str = "default") -> dict:
        """
        Make pods of a service unavailable for the duration.
        Always confirm the effect with get_experiment_status and an independent probe.

        Args:
            service: Service name.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            namespace: Namespace of the service.
        """
        return inject("PodChaos", "pod-failure", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec={"action": "pod-failure"})

    @tool
    def container_kill(service: str, container_names: list[str], duration: str = "1m", mode: str = "one",
                       value: str = "", namespace: str = "default") -> dict:
        """
        Kill named containers in the pods of a service. This happens once.

        Args:
            service: Service name.
            container_names: Containers to kill.
            duration: Kept for consistency; killing is a one-time action.
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            namespace: Namespace of the service.
        """
        if not container_names:
            raise v.ValidationError("container_names must not be empty.")
        return inject("PodChaos", "container-kill", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value,
                      spec={"action": "container-kill", "containerNames": container_names})

    def stress(prefix: str, stressors: dict, container_names: list[str] | None, **target) -> dict:
        spec: dict = {"stressors": stressors}
        if container_names:
            spec["containerNames"] = container_names
        return inject("StressChaos", prefix, spec=spec, **target)

    @tool
    def pod_cpu_stress(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                       container_names: list[str] | None = None, workers: int = 1, load: int = 50,
                       namespace: str = "default") -> dict:
        """
        Apply CPU stress to pods.

        Args:
            service: Service name.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            container_names: Containers to stress. Defaults to the first container.
            workers: Number of stress workers.
            load: CPU percentage per worker, 0 to 100. Total load is workers * load.
            namespace: Namespace of the service.
        """
        v.percent(load, "load")
        return stress("pod-cpu", {"cpu": {"workers": v.positive(workers, "workers"), "load": load}},
                      container_names, service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value)

    @tool
    def pod_memory_stress(service: str, size: str, duration: str = "1m", mode: str = "one", value: str = "",
                          container_names: list[str] | None = None, namespace: str = "default") -> dict:
        """
        Apply memory stress to pods.

        Args:
            service: Service name.
            size: Memory to occupy, for example "256MB" or "50%".
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            container_names: Containers to stress. Defaults to the first container.
            namespace: Namespace of the service.
        """
        return stress("pod-memory", {"memory": {"workers": 1, "size": size}}, container_names,
                      service=service, namespace=namespace, duration=duration, mode=mode, value=value)
