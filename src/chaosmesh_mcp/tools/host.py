"""PhysicalMachineChaos faults. The hosts must run chaosd."""

from chaosmesh_mcp import validation as v
from chaosmesh_mcp.experiments import ExperimentService


def register(tool, service_: ExperimentService) -> None:
    inject = service_.inject_hosts

    @tool
    def host_cpu_stress(address: list[str], duration: str = "1m", workers: int = 1, load: int = 50) -> dict:
        """
        Apply CPU stress to hosts.

        Args:
            address: Hosts that run chaosd, as host:port. Every host is affected.
            duration: For example "30s" or "5m".
            workers: Number of stress workers.
            load: CPU percentage per worker.
        """
        v.percent(load, "load")
        return inject("host-cpu", address=address, duration=duration,
                      spec={"action": "stress-cpu",
                            "stress-cpu": {"workers": v.positive(workers, "workers"), "load": load}})

    @tool
    def host_memory_stress(address: list[str], size: str, duration: str = "1m") -> dict:
        """
        Apply memory stress to hosts.

        Args:
            address: Hosts that run chaosd, as host:port. Every host is affected.
            size: Memory to occupy, for example "256MB".
            duration: For example "30s" or "5m".
        """
        return inject("host-memory", address=address, duration=duration,
                      spec={"action": "stress-mem", "stress-mem": {"size": size}})

    @tool
    def host_disk_fill(address: list[str], size: str, path: str, duration: str = "1m",
                       fill_by_fallocate: bool = True) -> dict:
        """
        Fill the disk of hosts.

        Args:
            address: Hosts that run chaosd, as host:port. Every host is affected.
            size: Size of the file, for example "1024K".
            path: File to create. It should not exist yet.
            duration: For example "30s" or "5m".
            fill_by_fallocate: Use fallocate, which is faster.
        """
        return inject("host-disk-fill", address=address, duration=duration,
                      spec={"action": "disk-fill",
                            "disk-fill": {"size": size, "path": path, "fill-by-fallocate": fill_by_fallocate}})

    def payload(action: str, address: list[str], duration: str, size: str, path: str, processes: int) -> dict:
        return inject(f"host-{action}", address=address, duration=duration,
                      spec={"action": action, action: {
                          "size": size, "path": path,
                          "payload-process-num": v.positive(processes, "payload_process_num")}})

    @tool
    def host_read_payload(address: list[str], size: str, path: str, duration: str = "1m",
                          payload_process_num: int = 1) -> dict:
        """
        Create disk read load on hosts.

        Args:
            address: Hosts that run chaosd, as host:port. Every host is affected.
            size: Amount of data to read, for example "1024K".
            path: File or device to read from.
            duration: For example "30s" or "5m".
            payload_process_num: Number of parallel processes.
        """
        return payload("disk-read-payload", address, duration, size, path, payload_process_num)

    @tool
    def host_write_payload(address: list[str], size: str, path: str, duration: str = "1m",
                           payload_process_num: int = 1) -> dict:
        """
        Create disk write load on hosts.

        Args:
            address: Hosts that run chaosd, as host:port. Every host is affected.
            size: Amount of data to write, for example "1024K".
            path: File to write to. Its content is overwritten.
            duration: For example "30s" or "5m".
            payload_process_num: Number of parallel processes.
        """
        return payload("disk-write-payload", address, duration, size, path, payload_process_num)
