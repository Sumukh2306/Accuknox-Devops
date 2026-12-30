#!/usr/bin/env bash
# Call Wisecow over HTTPS, verifying the certificate against the cluster's CA.
# Usage: scripts/smoke-test.sh [https-port]
set -euo pipefail

PORT=${1:-443}
ca=$(mktemp)
trap 'rm -f "$ca"' EXIT
kubectl -n wisecow get secret wisecow-tls -o jsonpath='{.data.ca\.crt}' | base64 -d >"$ca"

for attempt in {1..30}; do
  # (oo) are the cow's eyes, so this only matches real cowsay output
  if body=$(curl -fsS --max-time 10 --cacert "$ca" \
              --resolve "wisecow.local:${PORT}:127.0.0.1" \
              "https://wisecow.local:${PORT}/") && grep -q '(oo)' <<<"$body"; then
    echo "$body"
    echo "TLS smoke test passed"
    exit 0
  fi
  sleep 5
done
echo "TLS smoke test failed" >&2
exit 1
