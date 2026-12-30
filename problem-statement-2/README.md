# Problem Statement 2: monitoring scripts

Objectives 1 and 4, in Python 3 using only the standard library.

## 1. System health monitor: `system_health.py`

Linux only. Checks CPU, memory, disk space, process count and zombie processes
against thresholds. An exceeded threshold prints an `ALERT` line and lists the
processes using the most memory.

```bash
./system_health.py                                     # one check, CPU/memory/disk limit 80%
./system_health.py --cpu 90 --disk-path / --disk-path /var
./system_health.py --interval 60 --log-file health.log # keep monitoring
```

Exit status: `0` healthy, `1` alert raised, `2` not a Linux system.

## 4. Application health checker: `app_health.py`

Requests each URL and reports **UP** for a 2xx response (after redirects).
Any other status, a timeout, or a DNS, connection or TLS error is **DOWN**.
With `--count` above 1 it also reports the uptime percentage.

```bash
./app_health.py https://example.com
./app_health.py --count 60 --interval 5 --log-file app.log https://example.com
./app_health.py --cacert ca.crt https://wisecow.local:8443  # the deployment in this repo
```

For the last example, add `127.0.0.1 wisecow.local` to `/etc/hosts` and export
the cluster's CA first:

```bash
kubectl -n wisecow get secret wisecow-tls -o jsonpath='{.data.ca\.crt}' | base64 -d > ca.crt
```

Exit status: `0` every check was up, `1` at least one was down.

## Tests

```bash
python3 -m unittest discover -s tests
```
