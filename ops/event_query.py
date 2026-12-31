#!/usr/bin/env python3
"""Query recent ops events for a lookback window."""

import argparse
import re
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

ENDPOINT_PATH = "/events"
SINCE_PATTERN = re.compile(r"^[1-9][0-9]*[smhdw]$")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--since",
        default="1h",
        help="lookback window such as 30m, 2h, or 7d (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="maximum events to request (default: %(default)s)",
    )
    parser.add_argument("--source", help="filter by event source")
    parser.add_argument("--severity", help="filter by event severity")
    add_common_arguments(parser)
    args = parser.parse_args()
    if not SINCE_PATTERN.fullmatch(args.since):
        parser.error(
            "--since must be a number followed by s, m, h, d, or w "
            "(for example 30m or 2h)"
        )
    if args.limit < 1:
        parser.error("--limit must be positive")

    api_url = resolve_url(ENDPOINT_PATH, args.api_url)
    url = with_query(
        api_url,
        {
            "since": args.since,
            "limit": args.limit,
            "source": args.source,
            "severity": args.severity,
        },
    )
    if args.dry_run:
        call("GET", url, timeout=args.timeout, dry_run=True)
        return 0

    items = response_items(call("GET", url, timeout=args.timeout), api_url)
    for item in items[:args.limit]:
        if not isinstance(item, dict):
            raise OpsError("each event must be a JSON object")
        timestamp = parse_timestamp(item.get("time"), "time")
        source = item.get("source")
        severity = item.get("severity")
        message = item.get("message")
        if not all(isinstance(value, str) for value in (source, severity, message)):
            raise OpsError("each event needs source, severity, and message strings")
        print(f"{timestamp.isoformat()} [{severity}] {source}: {message}")
    if not items:
        print("OK no events")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
