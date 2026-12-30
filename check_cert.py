#!/usr/bin/env python3
"""Check the trusted TLS certificate presented by a server."""

import argparse
import math
import socket
import ssl
import sys
from datetime import datetime, timezone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="DNS name or IP address (not a URL)")
    parser.add_argument("--port", type=int, default=443)
    parser.add_argument("--warn-days", type=int, default=30)
    parser.add_argument("--timeout", type=float, default=5, help="Socket timeout in seconds")
    parser.add_argument("--ca-file", help="Additional trusted CA certificates in PEM format")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.warn_days < 0:
        parser.error("--warn-days must be nonnegative")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")

    target = f"{args.host}:{args.port}"
    try:
        # 保留系统默认的信任设置；--ca-file 只追加 CA，不关闭验证。
        context = ssl.create_default_context()
        if args.ca_file:
            context.load_verify_locations(cafile=args.ca_file)
        with socket.create_connection((args.host, args.port), timeout=args.timeout) as sock:
            # 传入目标主机名用于证书身份校验，也让多域名服务器能通过 SNI 选择证书。
            with context.wrap_socket(sock, server_hostname=args.host) as tls:
                expires = ssl.cert_time_to_seconds(tls.getpeercert()["notAfter"])
    except (OSError, ValueError) as error:
        print(f"ERROR {target}: {error}", file=sys.stderr)
        return 2

    # 按实际剩余秒数判断是否预警；只对显示结果取两位小数。
    remaining_days = (expires - datetime.now(timezone.utc).timestamp()) / 86400
    expiry = datetime.fromtimestamp(expires, timezone.utc).isoformat()
    warn = remaining_days <= args.warn_days
    status = "WARN" if warn else "OK"
    print(f"{status} {target}: expires {expiry} ({remaining_days:.2f} days remaining)")
    return 1 if warn else 0


if __name__ == "__main__":
    sys.exit(main())
