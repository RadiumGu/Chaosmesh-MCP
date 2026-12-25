"""The only module that talks to Kubernetes.

One gateway owns one API client, so every tool uses the same cluster."""

import logging
import os

from kubernetes import client, config

logger = logging.getLogger(__name__)

SERVICE_LABELS = ("app", "app.kubernetes.io/name", "k8s-app")
TIMEOUT = 30
_IN_CLUSTER_TOKEN = "/var/run/secrets/kubernetes.io/serviceaccount/token"


class KubeGateway:
    def __init__(self, kubeconfig: str | None = None, context: str | None = None):
        self._kubeconfig = kubeconfig
        self._context = context
        self._client: client.ApiClient | None = None

    @property
    def api_client(self) -> client.ApiClient:
        """Connect on first use: --kubeconfig, then KUBECONFIG, then in-cluster, then ~/.kube/config."""
        if self._client is None:
            path = self._kubeconfig or os.environ.get("KUBECONFIG")
            if not path and not self._context and os.path.exists(_IN_CLUSTER_TOKEN):
                settings = client.Configuration()
                config.load_incluster_config(client_configuration=settings)
                self._client = client.ApiClient(settings)
            else:
                self._client = config.new_client_from_config(
                    config_file=path or "~/.kube/config", context=self._context
                )
            logger.info("Using cluster %s", self._client.configuration.host)
        return self._client

    @property
    def server(self) -> str:
        return self.api_client.configuration.host

    @property
    def core(self) -> client.CoreV1Api:
        return client.CoreV1Api(self.api_client)

    @property
    def custom(self) -> client.CustomObjectsApi:
        return client.CustomObjectsApi(self.api_client)

    # Custom resources -----------------------------------------------------

    def create(self, group: str, version: str, plural: str, namespace: str, body: dict) -> dict:
        return self.custom.create_namespaced_custom_object(
            group, version, namespace, plural, body, _request_timeout=TIMEOUT
        )

    def get(self, group: str, version: str, plural: str, namespace: str, name: str) -> dict:
        return self.custom.get_namespaced_custom_object(
            group, version, namespace, plural, name, _request_timeout=TIMEOUT
        )

    def list(self, group: str, version: str, plural: str, namespace: str) -> list[dict]:
        return self.custom.list_namespaced_custom_object(
            group, version, namespace, plural, _request_timeout=TIMEOUT
        ).get("items", [])

    def delete(self, group: str, version: str, plural: str, namespace: str, name: str) -> dict:
        return self.custom.delete_namespaced_custom_object(
            group, version, namespace, plural, name, _request_timeout=TIMEOUT
        )

    # Core resources -------------------------------------------------------

    def pods(self, namespace: str, selector: str) -> list:
        return self.core.list_namespaced_pod(
            namespace, label_selector=selector, _request_timeout=TIMEOUT
        ).items

    def find_service_pods(self, service: str, namespace: str) -> tuple[str, list]:
        """Return the label key that identifies the service, and its running pods."""
        for key in SERVICE_LABELS:
            running = [p for p in self.pods(namespace, f"{key}={service}") if p.status.phase == "Running"]
            if running:
                return key, running
        raise LookupError(
            f"No running pods found for service '{service}' in namespace '{namespace}' "
            f"(checked labels: {', '.join(SERVICE_LABELS)})."
        )

    def logs(self, pod: str, namespace: str, container: str | None, tail_lines: int) -> str:
        return self.core.read_namespaced_pod_log(
            pod, namespace, container=container, tail_lines=tail_lines, _request_timeout=TIMEOUT
        )
