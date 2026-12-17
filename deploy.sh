#!/usr/bin/env bash
set -euo pipefail

# Ensure user-local Helm binary is on PATH if present (e.g., ~/.local/bin/helm)
if [ -d "$HOME/.local/bin" ] && [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
    export PATH="$HOME/.local/bin:$PATH"
fi

RELEASE_NAME="webapp"
CHART_DIR="./helm/webapp"
NAMESPACE="${NAMESPACE:-mdcw6p}"

echo "=== Checking Helm installation ==="
if ! command -v helm >/dev/null 2>&1; then
    echo "Error: Helm is not installed or not in PATH." >&2
    exit 1
fi
helm version --short

echo ""
echo "=== Deploying / upgrading Helm release '${RELEASE_NAME}' in namespace '${NAMESPACE}' ==="
helm upgrade --install "${RELEASE_NAME}" "${CHART_DIR}" \
    --namespace "${NAMESPACE}" \
    --create-namespace

echo ""
echo "=== Helm release status ==="
helm status "${RELEASE_NAME}" -n "${NAMESPACE}"
