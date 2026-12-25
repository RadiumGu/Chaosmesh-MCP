"""Build and run the MCP server."""

import argparse
import functools
import logging
import sys

from kubernetes.client.exceptions import ApiException
from mcp.server.fastmcp import FastMCP

from chaosmesh_mcp.config import Settings
from chaosmesh_mcp.experiments import ExperimentService
from chaosmesh_mcp.kube import KubeGateway
from chaosmesh_mcp.tools import application, cluster, host, istio, lifecycle, network, pod
from chaosmesh_mcp.validation import ValidationError

logger = logging.getLogger("chaosmesh_mcp")

TOOL_MODULES = (pod, network, application, host, istio, lifecycle, cluster)


def _report_errors(fn):
    """Turn expected failures into a result that the model can act on."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValidationError, LookupError) as e:
            error = str(e)
        except ApiException as e:
            error = f"Kubernetes API error {e.status} {e.reason}: {(e.body or '')[:1000]}"
        except Exception as e:
            logger.exception("%s failed", fn.__name__)
            error = f"{type(e).__name__}: {e}. The request may have reached the cluster: call list_experiments."
        logger.warning("%s: %s", fn.__name__, error)
        result = {"error": error, "tool": fn.__name__}
        return result if fn.__annotations__.get("return") is dict else str(result)
    return wrapper


def build_server(kube: KubeGateway, settings: Settings) -> FastMCP:
    # HTTP transports have no authentication, so they only listen on this machine.
    mcp = FastMCP("Chaos Mesh", host="127.0.0.1")
    service = ExperimentService(kube, settings)

    def tool(fn):
        mcp.tool()(_report_errors(fn))
        return fn

    for module in TOOL_MODULES:
        module.register(tool, service)
    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Chaos Mesh MCP server")
    parser.add_argument("--transport", choices=("stdio", "sse", "streamable-http"), default="stdio",
                        help="HTTP transports listen on 127.0.0.1 only")
    parser.add_argument("--kubeconfig", help="kubeconfig file (default: KUBECONFIG or ~/.kube/config)")
    parser.add_argument("--context", help="kubeconfig context")
    parser.add_argument("--skip-env-check", action="store_true", help="do not check the cluster on startup")
    args = parser.parse_args()

    # stdout belongs to the MCP protocol; logs go to stderr.
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        settings = Settings.from_env()
    except ValidationError as e:
        sys.exit(str(e))

    kube = KubeGateway(args.kubeconfig, args.context)
    if not args.skip_env_check:
        status = cluster.health(ExperimentService(kube, settings))
        if status["chaos_mesh"] != "healthy":
            sys.exit(f"Environment check failed: {status}. See docs/setup.md, or use --skip-env-check.")
    build_server(kube, settings).run(transport=args.transport)
