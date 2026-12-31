#!/usr/bin/env python3
"""Check for alerts at or above a minimum severity."""

import argparse
import sys

from ops_common import (
    OpsError,
    add_common_arguments,
    call,
    parse_timestamp,
    resolve_url,
    response_items,
    run,
    with_query,
)

ENDPOINT_PATH = "/alerts"
SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        default="firing",
        help="alert state to query (default: %(default)s)",
    )
    parser.add_argument(
        "--min-severity",
        choices=tuple(SEVERITY_RANK),
        default="warning",
        help="lowest severity to report (default: %(default)s)",
    )
    add_common_arguments(parser)
    args = parser.parse_args()

    api_url = resolve_url(ENDPOINT_PATH, args.api_url)
    url = with_query(api_url, {"state": args.state})
    if args.dry_run:
        call("GET", url, timeout=args.timeout, dry_run=True)
        return 0

    items = response_items(call("GET", url, timeout=args.timeout), api_url)
    minimum = SEVERITY_RANK[args.min_severity]
    alerts = []
    for item in items:
        if not isinstance(item, dict):
            raise OpsError("each alert must be a JSON object")
        name = item.get("name")
        severity = item.get("severity")
        if not isinstance(name, str) or not name:
            raise OpsError("alert is missing a name")
        if severity not in SEVERITY_RANK:
            raise OpsError(f"alert '{name}' has an unknown severity: {severity!r}")
        if SEVERITY_RANK[severity] < minimum:
            continue
        since = parse_timestamp(item.get("since"), "since")
        summary = item.get("summary")
        if summary is not None and not isinstance(summary, str):
            raise OpsError(f"alert '{name}' has a non-string summary")
        alerts.append((SEVERITY_RANK[severity], name, severity, since, summary))

    alerts.sort(key=lambda alert: (-alert[0], alert[1]))
    for _, name, severity, since, summary in alerts:
        line = f"ALERT {severity} {name}"
        if summary:
            line += f": {summary}"
        line += f" (since {since.isoformat()})"
        print(line)
    if not alerts:
        print(f"OK no {args.state} alerts at or above {args.min_severity}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(run(main))
