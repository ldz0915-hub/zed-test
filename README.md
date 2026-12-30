# zed-test

## TLS 证书检测

`check_cert.py` 使用 Python 3 标准库，不需要安装第三方依赖。它会验证服务器证书的信任链、主机名和有效期，并以 UTC 输出到期时间。

```bash
python3 check_cert.py example.com
python3 check_cert.py example.com --port 8443 --warn-days 14 --timeout 5
python3 check_cert.py internal.example.com --ca-file company-ca.pem
```

传入域名或 IP，不要传入 `https://` 或 URL 路径。默认端口为 `443`，默认到期预警阈值为 `30` 天。

退出码：`0` 表示证书有效且未达到预警阈值；`1` 表示证书有效但即将到期；`2` 表示参数错误、连接失败或证书验证失败（例如证书已过期、主机名不匹配或 CA 不受信任）。
