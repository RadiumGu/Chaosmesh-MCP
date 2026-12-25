import json

from chaosmesh_mcp.kube import KubeGateway


def write_config(path, server):
    path.write_text(json.dumps({
        "apiVersion": "v1", "kind": "Config", "current-context": "c",
        "clusters": [{"name": "k", "cluster": {"server": server}}],
        "users": [{"name": "u", "user": {"token": "t"}}],
        "contexts": [{"name": "c", "context": {"cluster": "k", "user": "u"}}],
    }))
    return str(path)


def test_kubeconfig_argument_wins_over_environment(tmp_path, monkeypatch):
    """Regression: the old server connected to the default cluster before it read --kubeconfig."""
    monkeypatch.setenv("KUBECONFIG", write_config(tmp_path / "env", "https://env"))
    assert KubeGateway().server == "https://env"
    gateway = KubeGateway(write_config(tmp_path / "arg", "https://arg"))
    assert gateway.server == "https://arg"
    assert gateway.core.api_client is gateway.custom.api_client
