#!/usr/bin/env bash
# Grant the MCP server access to selected namespaces and write a kubeconfig with a short-lived token.
set -euo pipefail

NAMESPACES="" DURATION="8h" INSTALL=false
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/chaos-mesh-mcp-kubeconfig"

usage() {
  cat <<EOF
Usage: $0 --namespaces ns1,ns2 [options]
  --namespaces LIST      namespaces where faults may be injected (required)
  --token-duration TIME  token lifetime (default: $DURATION)
  --output FILE          kubeconfig to write (default: $OUT)
  --install-chaos-mesh   install Chaos Mesh with Helm if it is missing
Uses the current kubectl context, or KUBECONFIG if set.
EOF
  exit "${1:-0}"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --namespaces) NAMESPACES="${2:?}"; shift 2 ;;
    --token-duration) DURATION="${2:?}"; shift 2 ;;
    --output) OUT="${2:?}"; shift 2 ;;
    --install-chaos-mesh) INSTALL=true; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown option: $1" >&2; usage 1 >&2 ;;
  esac
done
[ -n "$NAMESPACES" ] || usage 1 >&2

echo "Cluster context: $(kubectl config current-context)"

if ! kubectl get namespace chaos-mesh >/dev/null 2>&1; then
  if ! $INSTALL; then
    echo "Chaos Mesh is not installed. Install it, or add --install-chaos-mesh." >&2
    exit 1
  fi
  helm upgrade --install chaos-mesh chaos-mesh --repo https://charts.chaos-mesh.org \
    --namespace chaos-mesh --create-namespace \
    --set chaosDaemon.runtime=containerd \
    --set chaosDaemon.socketPath=/run/containerd/containerd.sock --wait
fi

IFS=, read -ra TARGETS <<< "$NAMESPACES"
for ns in "${TARGETS[@]}"; do
  kubectl get namespace "$ns" >/dev/null
done
kubectl apply -f "$ROOT/deploy/rbac-base.yaml"
for ns in "${TARGETS[@]}"; do
  kubectl apply -n "$ns" -f "$ROOT/deploy/rbac-namespace.yaml"
done

TOKEN="$(kubectl create token chaos-mesh-mcp -n chaos-mesh --duration="$DURATION")"
SERVER="$(kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.server}')"
CA="$(kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')"

umask 077
rm -f "$OUT"
cat > "$OUT" <<EOF
apiVersion: v1
kind: Config
current-context: chaos-mesh-mcp
clusters:
- name: target
  cluster:
    server: $SERVER
    certificate-authority-data: $CA
contexts:
- name: chaos-mesh-mcp
  context: {cluster: target, user: chaos-mesh-mcp}
users:
- name: chaos-mesh-mcp
  user: {token: $TOKEN}
EOF
echo "Wrote $OUT (token requested for $DURATION; run this script again to renew it)"

if kubectl get clusterrolebinding chaos-mesh-mcp-binding >/dev/null 2>&1; then
  echo "WARNING: cluster-wide permissions from version 0.1 still exist. See 'Upgrading' in docs/setup.md."
fi
