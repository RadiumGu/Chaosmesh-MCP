"""NetworkChaos faults."""

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import ExperimentService

_TARGET_DOC = """
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            direction: to (default), from or both. from/both need target_service, except for partition,
                and also inject the fault into ALL pods of target_service.
            external_targets: IPs or domains outside the cluster, for example ["api.example.com"].
            target_service: Limit the fault to traffic with this service.
            target_namespace: Namespace of target_service. Defaults to namespace.
            namespace: Namespace of the service.
        Without external_targets and target_service, all traffic of the selected pods is affected.
        """


def register(tool, service_: ExperimentService) -> None:
    def inject(action: str, detail: dict, *, service: str, namespace: str, duration: str, mode: str,
               value: str, direction: str, external_targets: list[str] | None,
               target_service: str | None, target_namespace: str | None) -> dict:
        v.one_of(direction, v.DIRECTIONS, "direction")
        if action != "partition" and direction != "to" and (external_targets or not target_service):
            raise v.ValidationError(
                f"direction '{direction}' needs target_service and cannot be used with external_targets."
            )
        if action == "partition" and direction != "to" and not (external_targets or target_service):
            raise v.ValidationError(f"direction '{direction}' needs external_targets or target_service.")

        spec: dict = {"action": action, "direction": direction, **detail}
        if external_targets:
            spec["externalTargets"] = external_targets
        if target_service:
            selector, _ = service_.selector(target_service, target_namespace or namespace)
            spec["target"] = {"mode": "all", "selector": selector}
        return service_.inject_pods("NetworkChaos", f"net-{action}", service=service, namespace=namespace,
                                    duration=duration, mode=mode, value=value, spec=spec)

    def documented(summary: str, own_args: str = ""):
        """Share the argument descriptions that all network tools have in common."""
        def wrap(fn):
            fn.__doc__ = (f"{summary}\n\n        Args:\n            service: Service name."
                          f"\n            duration: For example \"30s\" or \"5m\".{own_args}{_TARGET_DOC}")
            return tool(fn)
        return wrap

    @documented("Add latency to the traffic of a service.", """
            latency: Delay, for example "100ms".
            jitter: Variation of the delay.
            correlation: Correlation with the previous packet, 0 to 100.""")
    def network_delay(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                      latency: str = "100ms", jitter: str = "0ms", correlation: str = "0",
                      direction: str = "to", external_targets: list[str] | None = None,
                      target_service: str | None = None, target_namespace: str | None = None,
                      namespace: str = "default") -> dict:
        v.parse_duration(latency, "latency")
        v.parse_duration(jitter, "jitter")
        detail = {"latency": latency, "jitter": jitter, "correlation": v.percent(correlation, "correlation")}
        return inject("delay", {"delay": detail}, service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, direction=direction, external_targets=external_targets,
                      target_service=target_service, target_namespace=target_namespace)

    @documented("Drop a percentage of the packets of a service.", """
            loss: Percentage of packets to drop.
            correlation: Correlation with the previous packet, 0 to 100.""")
    def network_loss(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                     loss: str = "50", correlation: str = "0", direction: str = "to",
                     external_targets: list[str] | None = None, target_service: str | None = None,
                     target_namespace: str | None = None, namespace: str = "default") -> dict:
        detail = {"loss": v.percent(loss, "loss"), "correlation": v.percent(correlation, "correlation")}
        return inject("loss", {"loss": detail}, service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, direction=direction, external_targets=external_targets,
                      target_service=target_service, target_namespace=target_namespace)

    @documented("Corrupt a percentage of the packets of a service.", """
            corrupt: Percentage of packets to corrupt.
            correlation: Correlation with the previous packet, 0 to 100.""")
    def network_corrupt(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                        corrupt: str = "50", correlation: str = "0", direction: str = "to",
                        external_targets: list[str] | None = None, target_service: str | None = None,
                        target_namespace: str | None = None, namespace: str = "default") -> dict:
        detail = {"corrupt": v.percent(corrupt, "corrupt"), "correlation": v.percent(correlation, "correlation")}
        return inject("corrupt", {"corrupt": detail}, service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, direction=direction, external_targets=external_targets,
                      target_service=target_service, target_namespace=target_namespace)

    @documented("Duplicate a percentage of the packets of a service.", """
            duplicate: Percentage of packets to duplicate.
            correlation: Correlation with the previous packet, 0 to 100.""")
    def network_duplicate(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                          duplicate: str = "50", correlation: str = "0", direction: str = "to",
                          external_targets: list[str] | None = None, target_service: str | None = None,
                          target_namespace: str | None = None, namespace: str = "default") -> dict:
        detail = {"duplicate": v.percent(duplicate, "duplicate"),
                  "correlation": v.percent(correlation, "correlation")}
        return inject("duplicate", {"duplicate": detail}, service=service, namespace=namespace,
                      duration=duration, mode=mode, value=value, direction=direction,
                      external_targets=external_targets, target_service=target_service,
                      target_namespace=target_namespace)

    @documented("Limit the bandwidth of a service.", """
            rate: Bandwidth limit, for example "1mbps". bps means bytes per second, bit means bits per second.
            limit: Bytes that can wait in the queue.
            buffer: Bytes that can be sent instantaneously.""")
    def network_bandwidth(service: str, rate: str, duration: str = "1m", mode: str = "one", value: str = "",
                          limit: int = 20971520, buffer: int = 10000, direction: str = "to",
                          external_targets: list[str] | None = None, target_service: str | None = None,
                          target_namespace: str | None = None, namespace: str = "default") -> dict:
        detail = {"rate": rate, "limit": v.positive(limit, "limit"), "buffer": v.positive(buffer, "buffer")}
        return inject("bandwidth", {"bandwidth": detail}, service=service, namespace=namespace,
                      duration=duration, mode=mode, value=value, direction=direction,
                      external_targets=external_targets, target_service=target_service,
                      target_namespace=target_namespace)

    @documented("Block the traffic of a service completely for the duration.")
    def network_partition(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                          direction: str = "to", external_targets: list[str] | None = None,
                          target_service: str | None = None, target_namespace: str | None = None,
                          namespace: str = "default") -> dict:
        return inject("partition", {}, service=service, namespace=namespace, duration=duration, mode=mode,
                      value=value, direction=direction, external_targets=external_targets,
                      target_service=target_service, target_namespace=target_namespace)
