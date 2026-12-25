#!/usr/bin/env bash
# Refresh tests/crd_schemas.json from a Chaos Mesh release.
# Usage: scripts/update-crd-schemas.sh v2.8.10
set -euo pipefail
VERSION="${1:?usage: $0 <chaos-mesh-version>}"
OUT="$(cd "$(dirname "$0")/.." && pwd)/tests/crd_schemas.json"
uv run --group dev python - "$VERSION" "$OUT" <<'PY'
import json, sys, urllib.request, yaml

version, out = sys.argv[1:]
BASE = f"https://raw.githubusercontent.com/chaos-mesh/chaos-mesh/{version}/config/crd/bases/chaos-mesh.org_"
KINDS = ["podchaos", "stresschaos", "networkchaos", "dnschaos", "httpchaos",
         "iochaos", "timechaos", "kernelchaos", "physicalmachinechaos"]

def strict(node):
    """Drop descriptions and reject unknown fields, which the API server would silently remove."""
    if isinstance(node, list):
        return [strict(n) for n in node]
    if not isinstance(node, dict):
        return node
    node = {k: strict(v) for k, v in node.items() if not (k == "description" and isinstance(v, str))}
    if isinstance(node.get("properties"), dict) and node.get("type") == "object":
        node.setdefault("additionalProperties", False)
    return node

schemas = {}
for kind in KINDS:
    crd = yaml.safe_load(urllib.request.urlopen(f"{BASE}{kind}.yaml", timeout=30))
    schema = crd["spec"]["versions"][0]["schema"]["openAPIV3Schema"]
    schemas[crd["spec"]["names"]["kind"]] = strict(schema["properties"]["spec"])
json.dump({"version": version, "license": "Apache-2.0, chaos-mesh/chaos-mesh", "spec": schemas},
          open(out, "w"), indent=1, sort_keys=True)
print(f"wrote {out}")
PY
