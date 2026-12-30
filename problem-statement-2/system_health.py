#!/usr/bin/env python3
"""Monitor CPU, memory, disk and processes on a Linux system.

Alerts go to the console and, with --log-file, to a file.
Exit status: 0 healthy, 1 a threshold was exceeded, 2 cannot run here.
"""

import argparse
import logging
import os
import shutil
import sys
import time

log = logging.getLogger("system_health")


def cpu_times(proc="/proc"):
    """Return (idle, total) jiffies from the first line of /proc/stat."""
    with open(os.path.join(proc, "stat")) as f:
        # user nice system idle iowait irq softirq steal (guest is in user)
        values = [int(v) for v in f.readline().split()[1:9]]
    return values[3] + values[4], sum(values)


def cpu_percent(before, after):
    total = after[1] - before[1]
    if total <= 0:
        return 0.0
    return 100.0 * (1 - (after[0] - before[0]) / total)


def memory_percent(proc="/proc"):
    info = {}
    with open(os.path.join(proc, "meminfo")) as f:
        for line in f:
            key, value = line.split(":", 1)
            info[key] = int(value.split()[0])
    # MemAvailable counts reclaimable cache as free, unlike MemFree
    return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"])


def disk_percent(path):
    usage = shutil.disk_usage(path)
    # Same basis as df: space reserved for root is not available
    return 100.0 * usage.used / (usage.used + usage.free)


def processes(proc="/proc"):
    """Return a list of (pid, name, state, resident_kib)."""
    found = []
    for pid in filter(str.isdigit, os.listdir(proc)):
        fields = {}
        try:
            with open(os.path.join(proc, pid, "status")) as f:
                for line in f:
                    key, _, value = line.partition(":")
                    fields[key] = value.strip()
        except OSError:
            continue  # the process ended while we were reading
        found.append((
            int(pid),
            fields.get("Name", "?"),
            fields.get("State", "?")[:1],
            int(fields.get("VmRSS", "0 kB").split()[0]),
        ))
    return found


def check(args):
    """Take one sample. Return the number of alerts raised."""
    before = cpu_times()
    time.sleep(args.sample)
    alerts = 0

    metrics = [("CPU usage", cpu_percent(before, cpu_times()), args.cpu),
               ("Memory usage", memory_percent(), args.memory)]
    for path in args.disk_path or ["/"]:
        metrics.append((f"Disk usage of {path}", disk_percent(path), args.disk))

    for name, value, limit in metrics:
        if value > limit:
            alerts += 1
            log.warning("ALERT %s %.1f%% exceeds %.1f%%", name, value, limit)
        else:
            log.info("OK %s %.1f%% (limit %.1f%%)", name, value, limit)

    running = processes()
    zombies = [p for p in running if p[2] == "Z"]
    for name, value, limit in (("Process count", len(running), args.max_processes),
                               ("Zombie processes", len(zombies), args.max_zombies)):
        if value > limit:
            alerts += 1
            log.warning("ALERT %s %d exceeds %d", name, value, limit)
        else:
            log.info("OK %s %d (limit %d)", name, value, limit)

    if alerts:
        for pid, name, _, rss in sorted(running, key=lambda p: -p[3])[:5]:
            log.warning("  top memory: pid=%d name=%s rss=%.1fMiB", pid, name, rss / 1024)
    return alerts


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--cpu", type=float, default=80, help="CPU %% limit (default 80)")
    p.add_argument("--memory", type=float, default=80, help="memory %% limit (default 80)")
    p.add_argument("--disk", type=float, default=80, help="disk %% limit (default 80)")
    p.add_argument("--disk-path", action="append", help="filesystem to check, repeatable (default /)")
    p.add_argument("--max-processes", type=int, default=500, help="process count limit (default 500)")
    p.add_argument("--max-zombies", type=int, default=0, help="zombie limit (default 0)")
    p.add_argument("--sample", type=float, default=1, help="CPU sampling seconds (default 1)")
    p.add_argument("--interval", type=float, help="repeat every N seconds until Ctrl+C")
    p.add_argument("--log-file", help="also append output to this file")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    handlers = [logging.StreamHandler(sys.stdout)]
    if args.log_file:
        handlers.append(logging.FileHandler(args.log_file))
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(message)s")
    if not os.path.exists("/proc/stat"):
        log.error("this script needs Linux (/proc is not available)")
        return 2
    try:
        while True:
            alerts = check(args)
            if args.interval is None:
                return 1 if alerts else 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
