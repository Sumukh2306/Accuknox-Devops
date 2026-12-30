# Wisecow on Kubernetes, plus two monitoring scripts

[![CI/CD](https://github.com/Sumukh2306/Accuknox-Devops/actions/workflows/ci-cd.yaml/badge.svg)](https://github.com/Sumukh2306/Accuknox-Devops/actions/workflows/ci-cd.yaml)

This repository holds two assignments:

1. [Wisecow](https://github.com/nyrahul/wisecow), a small web server written in
   shell, packaged as a container and deployed to Kubernetes over HTTPS, with a
   GitHub Actions pipeline.
2. [Two monitoring scripts](problem-statement-2/) in Python: a Linux system
   health monitor and an application health checker.

If you want the story of how this was built, including what went wrong on the
way, read [the project report](docs/REPORT.md).

## Contents

- [How a request travels](#how-a-request-travels)
- [What is in the repository](#what-is-in-the-repository)
- [Run it on your machine](#run-it-on-your-machine)
- [The container image](#the-container-image)
- [The Kubernetes setup](#the-kubernetes-setup)
- [TLS](#tls)
- [The CI/CD pipeline](#the-cicd-pipeline)
- [Deploying to your own cluster](#deploying-to-your-own-cluster)
- [Troubleshooting](#troubleshooting)
- [Limits](#limits)

## How a request travels

```mermaid
flowchart LR
    C[Browser or curl] -- HTTPS --> I[Traefik Ingress<br/>TLS ends here]
    I -- HTTP --> S[Service :80]
    S --> Q
    subgraph Pod [Pod, 3 copies]
        Q[HAProxy queue :8080] --> W[wisecow.sh :4499]
    end
```

## What is in the repository

| Path | What it does |
| --- | --- |
| `wisecow.sh` | The application, unchanged from upstream |
| `Dockerfile` | Builds the image |
| `k8s/` | Kubernetes manifests, applied with Kustomize |
| `scripts/deploy.sh` | Installs cert-manager if it is missing, then deploys a given image |
| `scripts/smoke-test.sh` | Calls the app over HTTPS and checks that a cow comes back |
| `.github/workflows/ci-cd.yaml` | The pipeline |
| `problem-statement-2/` | The two Python scripts and their tests |
| `docs/REPORT.md` | The task, what we did and how |

## Run it on your machine

You need Docker, [k3d](https://k3d.io) and `kubectl`. k3d runs a small
Kubernetes cluster inside Docker and already includes the Traefik ingress
controller.

```bash
git clone https://github.com/Sumukh2306/Accuknox-Devops
cd Accuknox-Devops

k3d cluster create wisecow -p "8443:443@loadbalancer"
docker build -t wisecow:local .
k3d image import -c wisecow wisecow:local
./scripts/deploy.sh wisecow:local
./scripts/smoke-test.sh 8443
```

The last command prints a cow and `TLS smoke test passed`.

To see it in a browser, add this line to `/etc/hosts`:

```
127.0.0.1 wisecow.local
```

Then open <https://wisecow.local:8443>. Your browser will warn you about the
certificate, which is expected (see [TLS](#tls)).

Check what is running:

```bash
kubectl -n wisecow get pods,service,ingress,certificate
```

Each pod should show `2/2`: the app and its queue.

When you are done:

```bash
k3d cluster delete wisecow
```

## The container image

The image starts from `debian:trixie-slim` and installs only what the script
needs:

| Package | Why |
| --- | --- |
| `cowsay` | Draws the cow |
| `fortune-mod`, `fortunes-min` | Picks the quote |
| `netcat-openbsd` | The script uses `nc -lN`, which this version supports |
| `tini` | Passes stop signals on properly, so pods shut down cleanly |

It runs as user `10001`, not root. Published images are at
`ghcr.io/sumukh2306/wisecow` for both `amd64` and `arm64`.

```bash
docker run --rm -p 4499:4499 ghcr.io/sumukh2306/wisecow:latest
curl http://localhost:4499
```

## The Kubernetes setup

| File | Contents |
| --- | --- |
| `namespace.yaml` | Everything lives in the `wisecow` namespace |
| `deployment.yaml` | 3 replicas, rolling updates, resource limits, health probes |
| `service.yaml` | A ClusterIP service on port 80 |
| `ingress.yaml` | HTTPS for `wisecow.local` |
| `certificate.yaml` | The certificate authority and the server certificate |
| `haproxy.cfg` | Settings for the queue |
| `kustomization.yaml` | Ties the files together |

Both containers run without root, with a read-only filesystem and with all Linux
capabilities dropped.

### Why each pod has a queue

`wisecow.sh` serves one connection at a time. While it is busy, any other
connection is refused. In our test with three copies and nothing in front of
them, about half of the requests failed with `502` once three or more arrived
together.

A small HAProxy container in the same pod holds the waiting requests and hands
them over one by one. After adding it, all requests succeeded, up to 30 at a
time. The application itself did not change.

### Health checks

- The app is checked through the queue, so a check waits its turn like any other
  request. If the app hangs, Kubernetes restarts the app container.
- The queue is restarted only if it stops accepting connections.
- A pod gets traffic only when a request makes it all the way through.

## TLS

[cert-manager](https://cert-manager.io) creates a private certificate authority
inside the cluster and uses it to sign the certificate for `wisecow.local`. It
also renews it. No key or certificate is stored in this repository.

The ingress serves the app over HTTPS only. Because the authority is private,
browsers do not know it and show a warning. To check the certificate yourself:

```bash
kubectl -n wisecow get secret wisecow-tls -o jsonpath='{.data.ca\.crt}' | base64 -d > ca.crt
curl --cacert ca.crt --resolve wisecow.local:8443:127.0.0.1 https://wisecow.local:8443
```

For a real domain, swap the `wisecow-ca` issuer for a Let's Encrypt one and
change the host name in `certificate.yaml` and `ingress.yaml`.

## The CI/CD pipeline

It runs on every push and pull request to `main`, and can be started by hand.

| Job | What it does | On pull requests |
| --- | --- | --- |
| Test monitoring scripts | Runs the unit tests, then both scripts | Runs |
| Build and push image | Builds for two architectures, tags with the commit and `latest` | Builds, does not push |
| Deploy to a test cluster | Creates a k3d cluster, deploys that image, calls it over HTTPS | Skipped |
| Deploy to the cluster | Deploys to a permanent cluster | Skipped |

The test cluster is thrown away when its job ends. The last job stays skipped
until a cluster is configured.

No passwords or tokens need to be added for the first three jobs. GitHub's
built-in token is enough.

## Deploying to your own cluster

The cluster needs an API server that GitHub can reach, and Traefik as its
ingress controller.

1. Add a repository secret called `KUBE_CONFIG`, made with
   `base64 < kubeconfig | tr -d '\n'`. Give that account only the rights it
   needs. The first run needs cluster-admin if cert-manager is not installed.
2. Add a repository variable `DEPLOY_ENABLED` with the value `true`.
3. If you want an approval step, add protection rules to the `production`
   environment.

The next push to `main` rolls the new image out without downtime.

## Troubleshooting

| What you see | Why | What to do |
| --- | --- | --- |
| `TLS connect error` just after deploying | Traefik is still loading the certificate | Wait a few seconds. The smoke test retries on its own |
| Certificate error on `https://localhost:8443` | The certificate is for `wisecow.local` | Use that name |
| `404` | The request has the wrong host name or used plain HTTP | Use `https://wisecow.local:8443` |
| Deploy stops at `rollout status` | Pods are not ready | `kubectl -n wisecow describe pods` |

## Limits

- There is no permanent public deployment. The pipeline deploys to a temporary
  cluster.
- The certificate comes from a private authority.
- One copy of the app can only work on one request at a time. For more traffic,
  raise `replicas`.

## Credits

Wisecow is by [nyrahul](https://github.com/nyrahul/wisecow), under the Apache 2.0
licence in `LICENSE`.
