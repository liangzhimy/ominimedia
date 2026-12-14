# OmniMedia Studio v2.0 Distributed Executor Agent

运行于国内本地 PC / 云桌面 / 软路由 / Android 真机宿主机，通过**出向 WebSocket** 安全接入控制面（无需暴露公网端口）。

## 快速启动

1. 在 Web 控制台「执行集群与实时风控接管台」生成节点配对令牌（`omni_pair_...`）。
2. 在执行节点运行：

```bash
python3 executor-agent/agent.py \
  --server https://your-control-plane.example \
  --token omni_pair_xxxxxxxx \
  --region china \
  --capabilities chrome_cdp,mobile_emu
```

## 特性
- **跨网素材签名拉取**：自动从 HMAC 签名 URL 下载素材至 `/tmp/omni_cache/<sha256>` 并做 SHA-256 完整性校验。
- **地域网络隔离**：`--region china` 仅承接国内平台账号，杜绝海外机房 IP 登录风控。
- **并发互斥锁**：同一 `account_id` / `adb_device_id` / `chrome_profile` 严格串行，防止操作打架。
- **实时风控接管**：支持接收控制台点击/滑动/输入坐标，直接透传至浏览器或 ADB 设备。
