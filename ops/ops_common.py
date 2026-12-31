#!/usr/bin/env python3
"""Shared helpers for the ops/ scripts (Python 3 standard library only)."""

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DEFAULT_TIMEOUT = 10
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
USER_AGENT = "ops-scripts/1.0"


class OpsError(Exception):
    """A configuration, request, or response error suitable for the user."""


def positive_float(value):
    try:
        number = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a number") from error
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return number


def add_common_arguments(parser):
    parser.add_argument(
        "--api-url",
        help="override the API URL (default: $OPS_API_BASE plus the endpoint path)",
    )
    parser.add_argument(
        "--timeout",
        type=positive_float,
        default=DEFAULT_TIMEOUT,
        metavar="SECONDS",
        help="HTTP timeout in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the request without sending it",
    )


def resolve_url(path, override):
    if override:
        return override
    base = os.environ.get("OPS_API_BASE", "").strip()
    if not base:
        raise OpsError("set OPS_API_BASE or pass --api-url")
    return f"{base.rstrip('/')}/{path.lstrip('/')}"


def with_query(url, params):
    query = urllib.parse.urlencode(
        {key: value for key, value in params.items() if value is not None}
    )
    return f"{url}?{query}" if query else url


def call(method, url, *, payload=None, timeout=DEFAULT_TIMEOUT, dry_run=False):
    if dry_run:
        line = f"DRY-RUN {method} {url}"
        if payload is not None:
            line += " " + json.dumps(payload, ensure_ascii=False, sort_keys=True)
        print(line)
        return None
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    token = os.environ.get("OPS_API_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        detail = error.read(512).decode("utf-8", "replace").strip()
        message = f"HTTP {error.code} from {url}"
        if detail:
            message += f": {detail}"
        raise OpsError(message) from error
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise OpsError(f"request to {url} failed: {reason}") from error
    if len(body) > MAX_RESPONSE_BYTES:
        raise OpsError(f"response from {url} is larger than {MAX_RESPONSE_BYTES} bytes")
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise OpsError(f"invalid JSON from {url}: {error}") from error


def response_items(document, url):
    if not isinstance(document, dict) or not isinstance(document.get("items"), list):
        raise OpsError(f"response from {url} must contain an 'items' list")
    return document["items"]


def is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def parse_timestamp(value, field):
    if not isinstance(value, str):
        raise OpsError(f"'{field}' must be an ISO 8601 timestamp")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise OpsError(f"'{field}' is not a valid ISO 8601 timestamp: {value}") from error
    if parsed.tzinfo is None:
        raise OpsError(f"'{field}' must include a timezone: {value}")
    return parsed


def utc_now():
    return datetime.now(timezone.utc)


def run(main):
    try:
        return main()
    except OpsError as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2
