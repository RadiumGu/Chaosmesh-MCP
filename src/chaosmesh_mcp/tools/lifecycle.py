"""Inspect and stop experiments."""

from chaosmesh_mcp.experiments import ExperimentService


def register(tool, service_: ExperimentService) -> None:
    @tool
    def list_experiments(namespace: str = "default", type: str | None = None) -> dict:
        """
        List the experiments in a namespace, including ones that were not created by this server.

        Args:
            namespace: Namespace of the experiments. Host experiments are in "default".
            type: Only list this type, for example "NetworkChaos" or "POD_KILL".
        """
        return service_.list(namespace, type)

    @tool
    def get_experiment_status(type: str, name: str, namespace: str = "default") -> dict:
        """
        Show whether a fault is really active or has recovered.
        phase is injecting, injected, recovering or recovered. "injecting" with no targets
        after a few seconds means that nothing was selected.

        Args:
            type: Kind or type of the experiment, for example "DNSChaos" or "POD_KILL".
            name: Name of the experiment.
            namespace: Namespace of the experiment.
        """
        return service_.status(type, name, namespace)

    @tool
    def delete_experiment(type: str, name: str, namespace: str = "default") -> dict:
        """
        Stop an experiment and recover its targets.

        Args:
            type: Kind or type of the experiment, for example "DNSChaos" or "POD_KILL".
            name: Name of the experiment.
            namespace: Namespace of the experiment.
        """
        return service_.delete(type, name, namespace)
