#!/usr/bin/env bash
# Deploy Wisecow to the cluster in the current kubectl context.
# Usage: scripts/deploy.sh <image-reference>
set -euo pipefail

IMAGE=${1:?usage: deploy.sh <image-reference>}
CERT_MANAGER_VERSION=v1.22.0
cd "$(dirname "$0")/.."

if ! kubectl get crd certificates.cert-manager.io >/dev/null 2>&1; then
  kubectl apply -f "https://github.com/cert-manager/cert-manager/releases/download/${CERT_MANAGER_VERSION}/cert-manager.yaml"
fi
kubectl -n cert-manager wait --for=condition=Available deployment --all --timeout=300s

manifests=$(kubectl kustomize k8s | sed "s|image: ghcr.io/sumukh2306/wisecow:latest|image: ${IMAGE}|")

# cert-manager's webhook can refuse requests for a few seconds after it starts
for attempt in {1..12}; do
  if kubectl apply -f - <<<"$manifests"; then break; fi
  if [ "$attempt" -eq 12 ]; then exit 1; fi
  sleep 5
done

kubectl -n wisecow rollout status deployment/wisecow --timeout=300s
kubectl -n wisecow wait --for=condition=Ready certificate/wisecow-tls --timeout=180s
