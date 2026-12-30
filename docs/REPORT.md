# Project report

## The task

### Problem statement 1: containerise and deploy Wisecow

Take the [Wisecow](https://github.com/nyrahul/wisecow) application and:

- write a Dockerfile for it
- write Kubernetes manifests and expose it as a service
- build and push the image with GitHub Actions on every change
- challenge goal: deploy the new image automatically after a build
- challenge goal: serve it over TLS

The brief asks for a private repository in one place and a public one under
access control. We made it public.

### Problem statement 2: any two of the listed objectives

We picked:

- objective 1, a script that monitors the health of a Linux system
- objective 4, a script that says whether an application is up or down

## What we delivered

| Requirement | Where it is | How we checked it |
| --- | --- | --- |
| Dockerfile | `Dockerfile` | Built locally and in the pipeline |
| Manifests and service | `k8s/` | Deployed to a k3d cluster |
| Build and push | `.github/workflows/ci-cd.yaml` | Pipeline passed, image can be pulled without logging in |
| Automatic deployment | Same workflow | Deploys to a temporary cluster on each push |
| TLS | `k8s/certificate.yaml`, `k8s/ingress.yaml` | TLS 1.3, certificate verified against our authority |
| Health monitor | `problem-statement-2/system_health.py` | Unit tests, and a run on Linux with limits set low |
| Health checker | `problem-statement-2/app_health.py` | Unit tests, the live local deployment and a public site |

Automatic deployment has one limit. There is no permanent cluster, so the
pipeline creates one, deploys to it, tests it and throws it away. A job for a
real cluster is written but switched off, and it has not been run.

## How we did it

### 1. Reading the application

`wisecow.sh` is about 40 lines. It listens with `nc`, runs `fortune` through
`cowsay` and sends the result back. Three things in it shaped the rest of the
work:

- it needs a version of `nc` that understands `-N`
- it creates a named pipe in the folder it runs from, so that folder has to be
  writable
- it handles one connection at a time

We copied the script and its licence into a new repository and left the script
as it was.

### 2. Building the image

We used a slim Debian base, added the few packages the script needs and ran it as
a normal user. Debian puts `cowsay` and `fortune` in `/usr/games`, which is not
on the usual path, so we added it.

### 3. Deploying and adding TLS

We ran a local cluster with k3d. cert-manager creates a certificate authority and
the server certificate, and the Traefik ingress serves it. The first HTTPS
request returned a cow.

### 4. Finding the real problem

One request at a time worked every time: 100 out of 100. Then we sent several at
once, 150 requests in each run:

| Requests at once | Nothing in front | With ingress retries | With a queue in the pod |
| --- | --- | --- | --- |
| 3 | 71 failed | 34 failed | 0 failed |
| 10 | 93 failed | 76 failed | 0 failed |
| 30 | 99 failed | 78 failed | 0 failed |

The cause is the script itself. While `nc` is serving one caller, nothing is
listening for the next.

We first tried telling Traefik to retry. That helped a little, not enough.
Rewriting the script was possible, but the task is to deploy this application,
so we put a small HAProxy container next to it that queues requests. That fixed
it without touching the script.

### 5. Making a hung app recover

Our first version checked the health of the queue container. That was a mistake:
if the app froze, Kubernetes would have restarted the queue and left the app
stuck.

We moved the check to the app container and tested it by freezing `nc` inside one
pod. After about 140 seconds Kubernetes restarted the app container, the queue
was left alone and requests kept succeeding.

### 6. The pipeline

The workflow tests the scripts, builds the image for Intel and ARM machines,
pushes it to GitHub's container registry, then deploys that exact image to a
fresh cluster and calls it over HTTPS. If the cow does not come back, the run
fails.

We check the certificate properly in that test. Turning verification off would
have passed even with a broken certificate.

### 7. The two scripts

Both use only Python's standard library, so there is nothing to install.

The health monitor reads `/proc` for CPU, memory and processes, and asks the
system for disk usage. It looks for zombie processes too, and when something is
over its limit it lists the processes using the most memory.

The health checker calls each URL and treats a 2xx answer as up. Everything else
is down, including timeouts and certificate errors. Run it repeatedly and it
reports an uptime percentage.

The tests found a bug in the checker: a badly formed URL crashed it when it
should have reported it as down. We fixed that before publishing.

## Problems we hit along the way

| Problem | What we did |
| --- | --- |
| Colima would not start on the development Mac | Used Docker Desktop |
| Half of concurrent requests failed | Added the queue |
| The health check was on the wrong container | Moved it and tested with a frozen process |
| A bad URL crashed the checker | Fixed it |
| `curl` failed for a few seconds after deploying | Expected while the certificate loads, so the smoke test retries |

## What we would do next

- deploy to a permanent cluster with a real domain and a Let's Encrypt
  certificate
- send the monitor's alerts somewhere people will see them, such as email or chat
- add metrics for the queue, to know when to add replicas
