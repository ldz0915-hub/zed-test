# 运维脚本

所有 Python 脚本只依赖 Python 3 标准库；`server_init.sh` 只依赖 Bash 和常见的 Linux 命令。

## 通用约定

云端查询类脚本调用同一组 HTTP JSON 接口，通过环境变量配置：

- `OPS_API_BASE`：接口基地址，例如 `https://ops.example.com/api`，脚本会拼接各自的路径。
- `OPS_API_TOKEN`：可选；设置后作为 `Authorization: Bearer <token>` 发送。
- `--api-url`：临时覆盖完整请求地址，优先级高于 `OPS_API_BASE`。
- `--timeout SECONDS`：请求超时，默认 `10` 秒。
- `--dry-run`：只打印请求方法和 URL（以及请求体），不发送请求，也不需要令牌。

各脚本沿用 `check_cert.py` 的退出码约定：`0` 正常，`1` 触发预警或发现告警，`2` 参数、请求或响应错误。

```bash
export OPS_API_BASE=https://ops.example.com/api
export OPS_API_TOKEN=your-token
python3 ops/cdn_refresh.py --dry-run https://www.example.com/a.js
```

## CDN 刷新

提交需要刷新的 URL，自动去重，并按 `--batch-size`（默认 `100`）分批发送：

```bash
python3 ops/cdn_refresh.py https://www.example.com/a.js https://www.example.com/b.css
python3 ops/cdn_refresh.py --file purge-urls.txt --batch-size 50
```

`--file` 每行一个 URL，支持 `#` 注释。

## 资源包检测

检查资源包余量比例和到期时间，任一触发阈值就输出 `WARN` 并以 `1` 退出：

```bash
python3 ops/resource_pack_check.py
python3 ops/resource_pack_check.py --name cdn-traffic --min-remaining-ratio 0.1 --warn-days 7
```

## 带宽检测

对比峰值带宽与限额，超过 `--max-utilization`（默认 `0.8`，即 80%）时告警：

```bash
python3 ops/bandwidth_check.py --domain cdn.example.com --max-utilization 0.8
```

## 告警检测

查询指定状态的告警，默认只报告 `warning` 及以上级别：

```bash
python3 ops/alert_check.py
python3 ops/alert_check.py --state firing --min-severity critical
```

有匹配告警时以 `1` 退出，适合接入监控或 cron。

## 事件查询

按时间窗口查询事件，`--since` 支持 `s`、`m`、`h`、`d`、`w`：

```bash
python3 ops/event_query.py --since 2h --limit 50 --source cdn --severity error
```

## 服务器初始化

`ops/server_init.sh` 默认是演练模式，只打印将要执行的命令；确认后加 `--apply`（需要 root）执行。它会：

- 安装基础软件包（Debian/Ubuntu 使用 apt，RHEL 系使用 dnf/yum），支持 `--upgrade`；
- 创建或更新管理员用户，配置免密 sudo，可选安装 SSH 公钥；
- 设置时区、创建 swap、写入 `/etc/sysctl.d/99-ops-init.conf` 并加载；
- 可选 `--enable-firewall` 配置 ufw 或 firewalld，开放 SSH 端口和 `--open-ports`；
- 可选 `--disable-password-ssh` 关闭密码登录（必须同时提供 `--ssh-key-file`，并通过 `sshd -t` 校验）。

```bash
bash ops/server_init.sh --admin-user ops --ssh-key-file ~/.ssh/id_ed25519.pub
sudo bash ops/server_init.sh --apply --admin-user ops --ssh-key-file /root/ops.pub --open-ports 80,443 --enable-firewall
```

常驻改动（用户、软件包、swap、时区、防火墙、SSH）都在 `--apply` 下执行，脚本可重复运行。防火墙、升级和关闭密码登录均为显式开关。

## 接口约定

脚本约定下列接口，响应均为 JSON；列表接口使用 `{"items": [...]}`。对接腾讯云、阿里云、火山引擎等厂商时，可以把 `--api-url` 指向内部适配网关，或在脚本里替换为厂商签名请求。

| 脚本 | 请求 | 响应 `items` 元素字段 |
| --- | --- | --- |
| `cdn_refresh.py` | `POST /cdn/refresh`，请求体 `{"urls": [...]}` | 不解析响应体，2xx 即成功 |
| `resource_pack_check.py` | `GET /resource-packs?name=...` | `name`、`total`、`remaining`（数值）、`expires_at`（带时区的 ISO 8601） |
| `bandwidth_check.py` | `GET /bandwidth?domain=...` | `domain`、`peak_mbps`、`limit_mbps` |
| `alert_check.py` | `GET /alerts?state=firing` | `name`、`severity`（`info`、`warning` 或 `critical`）、`since`（带时区的 ISO 8601）、可选 `summary` |
| `event_query.py` | `GET /events?since=1h&limit=20&source=...&severity=...` | `time`（带时区的 ISO 8601）、`source`、`severity`、`message` |

`name` 和 `domain` 查询参数仅作为后端过滤条件，脚本还会在本地按完全相等过滤。

示例响应：

```json
{
  "items": [
    {
      "name": "CDN 带宽告警",
      "severity": "warning",
      "since": "2026-12-30T06:00:00Z",
      "summary": "cdn.example.com 利用率超过 80%"
    }
  ]
}
```
