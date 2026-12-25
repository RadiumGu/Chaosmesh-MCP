import asyncio
import json
from types import SimpleNamespace as NS

import pytest
from kubernetes.client.exceptions import ApiException

from chaosmesh_mcp.config import Settings
from chaosmesh_mcp.server import build_server


class FakeKube:
    """In-memory replacement for KubeGateway. 'web' uses the app label, 'helm-web' the Helm label."""

    server = "https://fake"
    labels = {"web": "app", "pay": "app", "helm-web": "app.kubernetes.io/name"}

    def __init__(self):
        self.objects = {}
        self.list_errors = {}

    def find_service_pods(self, service, namespace):
        if service not in self.labels:
            raise LookupError(f"No running pods found for service '{service}'")
        return self.labels[service], [NS(metadata=NS(name=f"{service}-1")), NS(metadata=NS(name=f"{service}-2"))]

    def create(self, group, version, plural, namespace, body):
        self.objects[plural, namespace, body["metadata"]["name"]] = body
        return body

    def _find(self, key):
        if key not in self.objects:
            raise ApiException(status=404, reason="Not Found")
        return self.objects[key]

    def get(self, group, version, plural, namespace, name):
        return self._find((plural, namespace, name))

    def list(self, group, version, plural, namespace):
        if plural in self.list_errors:
            raise ApiException(status=self.list_errors[plural], reason="Forbidden")
        return [o for (p, n, _), o in self.objects.items() if (p, n) == (plural, namespace)]

    def delete(self, group, version, plural, namespace, name):
        self._find((plural, namespace, name))
        del self.objects[plural, namespace, name]
        return {}


@pytest.fixture
def kube():
    return FakeKube()


@pytest.fixture
def make_call(kube):
    """Call tools through FastMCP, so argument parsing is tested too."""
    def make(settings=Settings()):
        server = build_server(kube, settings)

        def call(tool, /, **args):
            result = asyncio.run(server.call_tool(tool, args))
            content = result[0] if isinstance(result, tuple) else result
            return json.loads(content[0].text)

        call.server = server
        return call
    return make


@pytest.fixture
def call(make_call):
    return make_call()
