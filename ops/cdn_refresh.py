#!/usr/bin/env python3
"""Submit CDN cache refresh requests to the ops API."""

import argparse
import sys
import urllib.parse

from ops_common import OpsError, add_common_arguments, call, resolve_url, run

DEFAULT_BATCH_SIZE = 100
ENDPOINT_PATH = "/cdn/refresh"


def read_url_file(path):
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError as error:
        raise OpsError(f"cannot read {path}: {error}") from error
    return [
        line.strip()
        for line in lines
        if line.strip() and not line.lstrip().startswith("#")
    ]


def validate_url(value):
    parts = urllib.parse.urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise OpsError(f"not an http(s) URL: {value}")
    if any(character.isspace() for character in value):
        raise OpsError(f"URL contains whitespace: {value!r}")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", help="CDN URLs to refresh")
    parser.add_argument(
        "--file",
        help="read additional URLs from a file, one per line (# comments allowed)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="URLs per request (default: %(default)s)",
    )
    add_common_arguments(parser)
    args = parser.parse_args()
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")

    candidates = list(args.urls)
    if args.file:
        candidates.extend(read_url_file(args.file))
    if not candidates:
        parser.error("provide at least one URL or --file")

    urls = list(dict.fromkeys(validate_url(item) for item in candidates))
    api_url = resolve_url(ENDPOINT_PATH, args.api_url)
    for start in range(0, len(urls), args.batch_size):
        batch = urls[start:start + args.batch_size]
        call(
            "POST",
            api_url,
            payload={"urls": batch},
            timeout=args.timeout,
            dry_run=args.dry_run,
        )
        if not args.dry_run:
            print(f"OK submitted {len(batch)} URL(s)")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
