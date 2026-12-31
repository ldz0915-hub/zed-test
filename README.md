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

## 运维脚本

`ops/` 目录提供一组运维脚本，配置和接口说明见 [ops/README.md](ops/README.md)：

- `ops/server_init.sh`：Linux 服务器初始化，默认演练，`--apply` 才执行。
- `ops/cdn_refresh.py`：提交 CDN 缓存刷新。
- `ops/resource_pack_check.py`：检查资源包余量与到期时间。
- `ops/bandwidth_check.py`：检查峰值带宽占用。
- `ops/alert_check.py`：检查活跃告警。
- `ops/event_query.py`：查询事件。

网络类脚本使用 `OPS_API_BASE`、`OPS_API_TOKEN`，支持 `--dry-run`，退出码与 `check_cert.py` 一致。
