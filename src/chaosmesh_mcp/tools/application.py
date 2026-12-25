"""Faults seen from inside the application: DNS, HTTP, file I/O, clock and kernel."""

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import ExperimentService

HTTP_METHODS = ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "TRACE", "CONNECT")


def register(tool, service_: ExperimentService) -> None:
    inject = service_.inject_pods

    @tool
    def dns_chaos(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                  action: str = "error", patterns: list[str] | None = None,
                  namespace: str = "default") -> dict:
        """
        Make DNS lookups of a service fail or return random IPs. Needs the Chaos Mesh DNS server.

        Args:
            service: Service name.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            action: error or random.
            patterns: Domains to affect, for example ["example.com", "api.*"]. Defaults to all domains.
            namespace: Namespace of the service.
        """
        spec: dict = {"action": v.one_of(action, ("error", "random"), "action")}
        if patterns:
            spec["patterns"] = patterns
        return inject("DNSChaos", "dns", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec=spec)

    @tool
    def http_chaos(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                   target: str = "Request", port: int = 80, action: str = "delay", delay: str = "1s",
                   replace: dict | None = None, patch: dict | None = None, path: str = "*",
                   method: str | None = None, code: int | None = None, namespace: str = "default") -> dict:
        """
        Delay, abort or modify the HTTP traffic of a service.

        Args:
            service: Service name.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            target: Request or Response.
            port: Port the application listens on in the pod.
            action: delay, abort, replace or patch.
            delay: Delay for action=delay.
            replace: Content for action=replace, for example {"code": 503}.
            patch: Content for action=patch.
            path: Only match this path. Wildcards are allowed.
            method: Only match this HTTP method.
            code: Only match this status code (target=Response).
            namespace: Namespace of the service.
        """
        v.one_of(target, ("Request", "Response"), "target")
        v.one_of(action, ("delay", "abort", "replace", "patch"), "action")
        if not 1 <= port <= 65535:
            raise v.ValidationError("port must be between 1 and 65535.")
        spec: dict = {"target": target, "port": port, "path": path}
        if method:
            spec["method"] = v.one_of(method.upper(), HTTP_METHODS, "method")
        if code:
            spec["code"] = code
        if action == "delay":
            v.parse_duration(delay, "delay")
            spec["delay"] = delay
        elif action == "abort":
            spec["abort"] = True
        else:
            content = replace if action == "replace" else patch
            if not content:
                raise v.ValidationError(f"action '{action}' needs the '{action}' argument.")
            spec[action] = content
        return inject("HTTPChaos", "http", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec=spec)

    @tool
    def io_chaos(service: str, volume_path: str, duration: str = "1m", mode: str = "one", value: str = "",
                 action: str = "latency", path: str | None = None, delay: str = "100ms",
                 errno: int | None = None, percent: int = 100, container_names: list[str] | None = None,
                 attr: dict | None = None, mistake: dict | None = None, namespace: str = "default") -> dict:
        """
        Slow down or break file I/O on a mounted volume.

        Args:
            service: Service name.
            volume_path: Mount point of the volume in the container. It must be a real mount point.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            action: latency, fault, attrOverride or mistake.
            path: Only match these files, for example "/data/**/*". Defaults to all files.
            delay: Delay for action=latency.
            errno: Error number for action=fault, for example 5 (I/O error) or 28 (disk full).
            percent: Percentage of operations to affect.
            container_names: Containers to affect.
            attr: Attributes for action=attrOverride.
            mistake: Settings for action=mistake.
            namespace: Namespace of the service.
        """
        v.one_of(action, ("latency", "fault", "attrOverride", "mistake"), "action")
        v.percent(percent, "percent")
        if not volume_path.startswith("/"):
            raise v.ValidationError("volume_path must be an absolute path.")
        spec: dict = {"action": action, "volumePath": volume_path, "percent": percent}
        if path:
            spec["path"] = path
        if container_names:
            spec["containerNames"] = container_names
        if action == "latency":
            v.parse_duration(delay, "delay")
            spec["delay"] = delay
        else:
            field, content = {"fault": ("errno", errno), "attrOverride": ("attr", attr),
                              "mistake": ("mistake", mistake)}[action]
            if not content:
                raise v.ValidationError(f"action '{action}' needs the '{field}' argument.")
            spec[field] = content
        return inject("IOChaos", "io", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec=spec)

    @tool
    def time_chaos(service: str, duration: str = "1m", mode: str = "one", value: str = "",
                   time_offset: str = "-5m", container_names: list[str] | None = None,
                   namespace: str = "default") -> dict:
        """
        Shift the clock seen by the processes that are running when the fault starts.
        Processes started later, for example with kubectl exec, see the real time.

        Args:
            service: Service name.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            time_offset: For example "-5m" or "1h30m".
            container_names: Containers to affect.
            namespace: Namespace of the service.
        """
        v.parse_duration(time_offset[1:] if time_offset[:1] in "+-" else time_offset, "time_offset")
        spec: dict = {"timeOffset": time_offset}
        if container_names:
            spec["containerNames"] = container_names
        return inject("TimeChaos", "time", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec=spec)

    @tool
    def kernel_chaos(service: str, fail_kern_request: dict, duration: str = "1m", mode: str = "one",
                     value: str = "", namespace: str = "default") -> dict:
        """
        Inject kernel faults. This can affect the whole node, so use a dedicated test node.
        Chaos Mesh must be installed with bpfki enabled.

        Args:
            service: Service name.
            fail_kern_request: For example {"callchain": [{"funcname": "__x64_sys_mount"}], "failtype": 0,
                "probability": 1, "times": 1}. failtype: 0=slab, 1=page, 2=bio.
            duration: For example "30s" or "5m".
            mode: one (default), all, fixed, fixed-percent or random-max-percent.
            value: Pod count or percentage, depending on mode.
            namespace: Namespace of the service.
        """
        if fail_kern_request.get("failtype") not in (0, 1, 2):
            raise v.ValidationError("fail_kern_request needs a failtype of 0, 1 or 2.")
        return inject("KernelChaos", "kernel", service=service, namespace=namespace, duration=duration,
                      mode=mode, value=value, spec={"failKernRequest": fail_kern_request})
