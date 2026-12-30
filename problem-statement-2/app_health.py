#!/usr/bin/env python3
"""Check whether web applications are up or down by their HTTP status codes.

UP means a 2xx response (after redirects). Any other status, or no response
at all, is DOWN.
Exit status: 0 every check was up, 1 at least one was down.
"""

import argparse
import http.client
import logging
import ssl
import sys
import time
import urllib.error
import urllib.request

log = logging.getLogger("app_health")


def check(url, timeout, context=None):
    """Return (is_up, detail, seconds) for one request."""
    started = time.monotonic()
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "app-health-check/1.0"})
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            up, detail = 200 <= response.status < 300, f"HTTP {response.status}"
    except urllib.error.HTTPError as error:
        up, detail = False, f"HTTP {error.code}"
        error.close()
    except (OSError, http.client.HTTPException, ValueError) as error:
        # refused, timed out, DNS or TLS failure, garbled reply, malformed URL
        up, detail = False, f"no response: {getattr(error, 'reason', error)}"
    return up, detail, time.monotonic() - started


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("urls", nargs="+", metavar="URL")
    p.add_argument("--timeout", type=float, default=5, help="seconds per request (default 5)")
    p.add_argument("--count", type=positive_int, default=1, help="checks per URL (default 1)")
    p.add_argument("--interval", type=float, default=10, help="seconds between checks (default 10)")
    p.add_argument("--cacert", help="CA file to trust, for a private certificate authority")
    p.add_argument("--log-file", help="also append output to this file")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    handlers = [logging.StreamHandler(sys.stdout)]
    if args.log_file:
        handlers.append(logging.FileHandler(args.log_file))
    logging.basicConfig(level=logging.INFO, handlers=handlers, force=True,
                        format="%(asctime)s %(levelname)s %(message)s")
    context = ssl.create_default_context(cafile=args.cacert) if args.cacert else None

    successes = dict.fromkeys(args.urls, 0)
    done = dict.fromkeys(args.urls, 0)
    try:
        for attempt in range(args.count):
            if attempt:
                time.sleep(args.interval)
            for url in successes:
                up, detail, seconds = check(url, args.timeout, context)
                done[url] += 1
                successes[url] += up
                log.log(logging.INFO if up else logging.WARNING, "%s %s (%s, %.2fs)",
                        "UP  " if up else "DOWN", url, detail, seconds)
    except KeyboardInterrupt:
        pass

    for url, total in done.items():
        if total > 1:
            log.info("uptime %s: %.1f%% (%d/%d checks up)",
                     url, 100 * successes[url] / total, successes[url], total)
    return 0 if successes == done and any(done.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
