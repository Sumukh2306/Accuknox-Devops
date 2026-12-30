# Wisecow on Kubernetes

This repository holds two assignments: Wisecow on Kubernetes (below) and
[Problem Statement 2: monitoring scripts](problem-statement-2/).

[![CI/CD](https://github.com/Sumukh2306/Accuknox-Devops/actions/workflows/ci-cd.yaml/badge.svg)](https://github.com/Sumukh2306/Accuknox-Devops/actions/workflows/ci-cd.yaml)

Containerisation and deployment of [Wisecow](https://github.com/nyrahul/wisecow),
a shell-script web server that answers with a cow and a fortune. `wisecow.sh`
and `LICENSE` (Apache 2.0) are the unmodified upstream files.

## How it fits together

```
client ──HTTPS──▶ Traefik Ingress ──▶ Service :80 ──▶ Pod ┬─ queue (HAProxy) :8080
                  (TLS terminates here)                   └─ wisecow.sh      :4499
```

| Path | Purpose |
| --- | --- |
| `Dockerfile` | Debian slim image, runs as a non-root user under `tini` |
| `k8s/` | Namespace, Deployment (3 replicas), Service, TLS certificates, Ingress |
| `scripts/deploy.sh` | Installs cert-manager if missing and applies `k8s/` with a given image |
| `scripts/smoke-test.sh` | Calls the app over HTTPS and verifies the certificate |
| `.github/workflows/ci-cd.yaml` | Build, push and deploy pipeline |

### Why there is a queue sidecar

`wisecow.sh` uses `nc`, which accepts one connection at a time and stops
listening briefly between requests. Exposed directly, concurrent requests fail
with `502`. HAProxy holds them in a queue and passes them on one by one, without
changing the application.

## Run it locally

Needs Docker, [k3d](https://k3d.io) and `kubectl`.

```bash
k3d cluster create wisecow -p "8443:443@loadbalancer"
docker build -t wisecow:local .
k3d image import -c wisecow wisecow:local
./scripts/deploy.sh wisecow:local
./scripts/smoke-test.sh 8443
```

To open it in a browser, add `127.0.0.1 wisecow.local` to `/etc/hosts` and visit
<https://wisecow.local:8443>. The browser warns about the certificate until you
trust the cluster's CA.

Remove the cluster with `k3d cluster delete wisecow`.

## TLS

[cert-manager](https://cert-manager.io) creates a private CA in the cluster and
uses it to sign and renew the certificate for `wisecow.local`. No key or
certificate is stored in this repository. The Ingress serves HTTPS only.

For a public domain, replace the `wisecow-ca` issuer with an ACME (Let's Encrypt)
issuer and change the host in `k8s/certificate.yaml` and `k8s/ingress.yaml`.

## CI/CD

On every push to `main`:

1. **Build and push:** a `linux/amd64` and `linux/arm64` image goes to
   `ghcr.io/sumukh2306/wisecow`, tagged with the commit SHA and `latest`.
2. **Deploy to a test cluster:** a fresh k3d cluster is created on the runner,
   that exact image is deployed, and the app is called over verified HTTPS. The
   cluster is discarded when the job ends.
3. **Deploy to your cluster:** skipped until one is configured (below).

Pull requests only build the image.

### Continuous deployment to your own cluster

The cluster needs a reachable API server and Traefik as its ingress controller.

1. Add the repository secret `KUBE_CONFIG`: `base64 < kubeconfig | tr -d '\n'`.
   Use a kubeconfig limited to what the deployment needs. If cert-manager is not
   installed yet, the first run needs cluster-admin rights to install it.
2. Set the repository variable `DEPLOY_ENABLED` to `true`.
3. Optionally add protection rules to the `production` environment.

The next push to `main` deploys the new image with a rolling update.
