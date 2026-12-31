#!/usr/bin/env python3
"""Compare each domain's peak bandwidth against its limit."""

import argparse
import math
import sys

from ops_common import (
    OpsError,
    add_common_arguments,
    call,
    is_number,
    resolve_url,
    response_items,
    run,
    with_query,
)

ENDPOINT_PATH = "/bandwidth"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", help="only check this domain")
    parser.add_argument(
        "--max-utilization",
        type=float,
        default=0.8,
        metavar="RATIO",
        help="warn at or above this peak-to-limit ratio (default: %(default)s)",
    )
    add_common_arguments(parser)
    args = parser.parse_args()
    if not math.isfinite(args.max_utilization) or args.max_utilization <= 0:
        parser.error("--max-utilization must be finite and positive")

    api_url = resolve_url(ENDPOINT_PATH, args.api_url)
    url = with_query(api_url, {"domain": args.domain})
    if args.dry_run:
        call("GET", url, timeout=args.timeout, dry_run=True)
        return 0

    items = response_items(call("GET", url, timeout=args.timeout), api_url)
    matched = 0
    warnings = 0
    for item in items:
        if not isinstance(item, dict):
            raise OpsError("each bandwidth entry must be a JSON object")
        domain = item.get("domain")
        peak = item.get("peak_mbps")
        limit = item.get("limit_mbps")
        if not isinstance(domain, str) or not domain:
            raise OpsError("bandwidth entry is missing a domain")
        if args.domain is not None and domain != args.domain:
            continue
        if not is_number(peak) or peak < 0:
            raise OpsError(f"bandwidth entry '{domain}' has an invalid peak_mbps")
        if not is_number(limit) or limit <= 0:
            raise OpsError(f"bandwidth entry '{domain}' has an invalid limit_mbps")
        matched += 1
        utilization = peak / limit
        warn = utilization >= args.max_utilization
        status = "WARN" if warn else "OK"
        if warn:
            warnings += 1
        line = (
            f"{status} {domain}: peak {peak:.2f} Mbps / limit {limit:.2f} Mbps "
            f"({utilization:.1%})"
        )
        if warn:
            line += f" - utilization >= {args.max_utilization:.1%}"
        print(line)

    if matched == 0:
        print("OK no matching bandwidth data")
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(run(main))
