#!/usr/bin/env python3
"""Check remaining balance and expiry of cloud resource packs."""

import argparse
import math
import sys

from ops_common import (
    OpsError,
    add_common_arguments,
    call,
    is_number,
    parse_timestamp,
    resolve_url,
    response_items,
    run,
    utc_now,
    with_query,
)

ENDPOINT_PATH = "/resource-packs"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", help="only check packs with this exact name")
    parser.add_argument(
        "--min-remaining-ratio",
        type=float,
        default=0.1,
        metavar="RATIO",
        help="warn at or below this remaining fraction (default: %(default)s)",
    )
    parser.add_argument(
        "--warn-days",
        type=float,
        default=7,
        metavar="DAYS",
        help="warn when a pack expires within this many days (default: %(default)s)",
    )
    add_common_arguments(parser)
    args = parser.parse_args()
    if (
        not math.isfinite(args.min_remaining_ratio)
        or not 0 <= args.min_remaining_ratio <= 1
    ):
        parser.error("--min-remaining-ratio must be between 0 and 1")
    if not math.isfinite(args.warn_days) or args.warn_days < 0:
        parser.error("--warn-days must be nonnegative")

    api_url = resolve_url(ENDPOINT_PATH, args.api_url)
    url = with_query(api_url, {"name": args.name})
    if args.dry_run:
        call("GET", url, timeout=args.timeout, dry_run=True)
        return 0

    items = response_items(call("GET", url, timeout=args.timeout), api_url)
    now = utc_now()
    matched = 0
    warnings = 0
    for item in items:
        if not isinstance(item, dict):
            raise OpsError("each resource pack must be a JSON object")
        name = item.get("name")
        total = item.get("total")
        remaining = item.get("remaining")
        if not isinstance(name, str) or not name:
            raise OpsError("resource pack is missing a name")
        if args.name is not None and name != args.name:
            continue
        if not is_number(total) or total <= 0:
            raise OpsError(f"resource pack '{name}' has an invalid total")
        if not is_number(remaining) or remaining < 0:
            raise OpsError(f"resource pack '{name}' has an invalid remaining value")
        expires = parse_timestamp(item.get("expires_at"), "expires_at")
        matched += 1
        ratio = remaining / total
        days_left = (expires - now).total_seconds() / 86400
        reasons = []
        if ratio <= args.min_remaining_ratio:
            reasons.append(
                f"remaining {ratio:.1%} <= {args.min_remaining_ratio:.1%}"
            )
        if days_left <= args.warn_days:
            reasons.append(f"expires in {days_left:.2f} days <= {args.warn_days:g}")
        status = "WARN" if reasons else "OK"
        if reasons:
            warnings += 1
        line = (
            f"{status} {name}: {remaining:g}/{total:g} remaining ({ratio:.1%}), "
            f"expires {expires.isoformat()} ({days_left:.2f} days)"
        )
        if reasons:
            line += " - " + "; ".join(reasons)
        print(line)

    if matched == 0:
        print("OK no matching resource packs")
    return 1 if warnings else 0


if __name__ == "__main__":
    sys.exit(run(main))
