# OmniMedia Studio v3.0 生产部署与扩展指南 (Production Deployment & Scaling Guide)

本文档提供 **OmniMedia Studio v3.0** 的容器化生产部署、水平扩展、国内外执行代理（Executor Agent）配对、数据库迁移、性能基准压测与安全加固完整手册。  
This guide covers production Docker deployment, horizontal render-worker scaling, geo-isolated Executor Agent pairing (`tray_app.py`), Alembic migrations, `benchmark_v3.py` performance validation, and security hardening.

---

## 1. 生产架构拓扑 (Architecture Topology)

OmniMedia Studio v3.0 采用 **控制面（Control Plane）+ 无状态渲染集群（Render Workers）+ 地理隔离执行代理（Geo-Isolated Executor Agents）** 分离架构：

```mermaid
flowchart TB
    TLS["TLS Reverse Proxy (Nginx / Caddy)<br/>HTTPS :443 + WSS Upgrade"] --> API["backend (Control Plane)<br/>FastAPI + APScheduler (OMNI_ENABLE_SCHEDULER=true)"]
    TLS --> RW["render-worker x N (deploy.replicas: 2+)<br/>Playwright 2x DPR + FFmpeg (OMNI_ENABLE_SCHEDULER=false)"]

    subgraph DataPlane["Docker Bridge Network: omni-net"]
        API --> PG[("postgres<br/>pgvector/pgvector:pg16<br/>(pg_data)")]
        API --> RD[("redis<br/>redis:7-alpine AOF<br/>(redis_data)")]
        API --> S3[("minio<br/>S3 Object Storage :9000/:9001<br/>(minio_data)")]
        RW --> PG
        RW --> RD
        RW --> S3
    end

    CN["China Executor Agent (tray_app.py / Docker)<br/>region=china · 小红书 / 抖音 / 公众号 / B站"] -- "Outbound WSS + Signed S3 Media" --> TLS
    GL["Global Executor Agent (tray_app.py / Docker)<br/>region=global · X / YouTube / TikTok / Substack"] -- "Outbound WSS + Signed S3 Media" --> TLS
```

| 组件 / Service | 镜像 / Build | 职责 / Responsibility | 持久化 / Persistence |
| --- | --- | --- | --- |
| `postgres` | `pgvector/pgvector:pg16` | 多租户关系数据 + 向量语义检索存储 | `pg_data` |
| `redis` | `redis:7-alpine` (`--appendonly yes`) | 分布式锁、限流计数、事件缓存与任务协调 | `redis_data` |
| `minio` | `minio/minio:latest` | S3 兼容媒体对象存储（图文卡片、分镜、MP4、SigV4 签名分发） | `minio_data` |
| `backend` | `docker/Dockerfile.backend` | 控制面 REST/MCP/WebSocket API + 单例定时调度器 | 无状态（挂载 S3） |
| `render-worker` | `docker/Dockerfile.backend` | Playwright 2x DPR 视觉卡片 & FFmpeg 短视频并发渲染节点 | 无状态，可水平扩展 |
| `executor-agent` | `docker/Dockerfile.agent` (profile `agent`) | 地理隔离执行节点（Chrome CDP + Android ADB） | `/tmp/omni_cache` |

---

## 2. 快速启动生产栈 (Quickstart with Docker Compose)

### 2.1 生成强密钥并配置 `.env` (Generate Secrets & `.env`)

```bash
cp .env.example .env

# 生成 32 字节强随机 JWT 密钥与 AES-256-GCM 主密钥
python3 - <<'PY'
import secrets
print("OMNI_SECRET_KEY=" + secrets.token_urlsafe(48))
print("OMNI_MASTER_ENCRYPTION_KEY=" + secrets.token_urlsafe(48))
print("POSTGRES_PASSWORD=" + secrets.token_urlsafe(24))
print("MINIO_ROOT_PASSWORD=" + secrets.token_urlsafe(24))
PY
```

将上述输出写入 `.env`，并确认以下关键生产参数：

```env
OMNI_ENV=production
OMNI_PUBLIC_BASE_URL=https://studio.your-domain.com
OMNI_DEV_AUTO_LOGIN=false
OMNI_BOOTSTRAP_ADMIN_USERNAME=admin
OMNI_BOOTSTRAP_ADMIN_PASSWORD=<strong-initial-password>

POSTGRES_USER=omni
POSTGRES_DB=omnimedia
OMNI_S3_BUCKET=omnimedia-assets
MINIO_ROOT_USER=omni_minio_admin
```

### 2.2 一键启动全部核心服务 (Boot Production Stack)

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

查看健康检查状态（`postgres`, `redis`, `minio`, `backend`, `render-worker` 应全部进入 `healthy`）：

```bash
docker compose -f docker-compose.prod.yml ps
curl -fsS http://127.0.0.1:8000/api/health
```

### 2.3 初始化 MinIO Bucket (Create MinIO Bucket)

打开 MinIO Console (`http://<host>:9001`) 使用 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` 登录，或通过 `mc` 创建 Bucket：

```bash
docker compose -f docker-compose.prod.yml exec minio \
  sh -c 'mc alias set local http://127.0.0.1:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mb -p local/omnimedia-assets'
```

---

## 3. 无状态渲染节点水平扩展 (Horizontal Scaling)

`backend` 负责单例定时调度（`OMNI_ENABLE_SCHEDULER=true`）与 Alembic 自动迁移；`render-worker` 强制关闭调度器（`OMNI_ENABLE_SCHEDULER=false`）且配置了 `shm_size: 1gb` 以保障 Chromium 并发截图稳定。

将渲染集群扩展至 4 个副本（Scale to 4 Render Workers）：

```bash
docker compose -f docker-compose.prod.yml up -d --scale render-worker=4
```

如需进一步提升大批量卡片/视频渲染吞吐：
- 配合 Nginx/Traefik 将 `/api/v3/studio/*` 与媒体渲染流量负载均衡至 `render-worker:8000`。
- 每个 `render-worker` 建议分配 **2 vCPU / 2 GB RAM / 1 GB `/dev/shm`**，并按需调优 `OMNI_DAG_MAX_CONCURRENCY`（默认 `6`）。

---

## 4. 国内外执行代理配对与桌面托盘启动 (Geo-Isolated Executor Agent & `tray_app.py`)

执行代理通过 **出站 WebSocket（Outbound WSS）** 主动连接控制面，无需暴露本地机器公网端口，天然实现国内（`china`）与海外（`global`）网络环境与设备指纹隔离。

### 4.1 方式 A：桌面可视化配置与托盘启动 (`executor-agent/tray_app.py`)

适用于在 macOS / Windows / Linux 桌面节点（挂接本地 Chrome CDP 或 Android 手机/模拟器）运行：

```bash
# 1. 有图形界面（GUI）时直接打开可视化配对与状态看板
python3 executor-agent/tray_app.py

# 2. 无图形界面 / SSH 终端下写入加密配置 (~/.omnimedia/agent_config.json, 权限 0600)
python3 executor-agent/tray_app.py \
  --write-config \
  --server https://studio.your-domain.com \
  --token <PAIRING_TOKEN_FROM_CONSOLE> \
  --region china \
  --capabilities chrome_cdp,mobile_emu \
  --auto-start

# 3. 诊断配置与控制面连通性 (/api/health)
python3 executor-agent/tray_app.py --status
python3 executor-agent/tray_app.py --check-server

# 4. 前台无头模式启动常驻执行代理
python3 executor-agent/tray_app.py --headless
```

### 4.2 方式 B：Docker 容器化部署执行代理 (Containerized Agent via Compose Profile)

```bash
OMNI_SERVER_URL=https://studio.your-domain.com \
OMNI_PAIRING_TOKEN=<PAIRING_TOKEN_FROM_CONSOLE> \
OMNI_AGENT_REGION=global \
OMNI_AGENT_CAPABILITIES=chrome_cdp,mobile_emu \
docker compose -f docker-compose.prod.yml --profile agent up -d executor-agent
```

---

## 5. 数据库迁移与并发性能压测 (Alembic Migrations & `benchmark_v3.py`)

### 5.1 运行 Alembic 数据库迁移 (Run `alembic upgrade head`)

`backend` 容器启动时会自动执行 `alembic upgrade head`。如需在升级前手动校验或执行迁移：

```bash
# 容器内执行
docker compose -f docker-compose.prod.yml exec backend alembic current
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head

# 宿主机/CI 环境执行
alembic upgrade head
```

### 5.2 运行 v3.0 并发性能基准压测 (`scripts/benchmark_v3.py`)

`scripts/benchmark_v3.py` 自动创建隔离的临时 SQLite WAL 数据库与临时媒体目录，**绝不污染生产数据**，端到端测试：
1. 128 维语义向量嵌入与在线余弦聚类吞吐（`ops/sec` & `p95` 延迟）；
2. Playwright 2x DPR 杂志卡片渲染（串行 vs 并发加速比 `speedup_ratio`）；
3. SQLAlchemy 2.0 异步并发读写吞吐；
4. 可选 `--with-video`：FFmpeg 多镜 Ken Burns + 卡拉 OK 字幕 + BGM 闪避 MP4 渲染与 `ffprobe` 校验。

```bash
# 标准压测（彩色摘要表 + JSON）
python3 scripts/benchmark_v3.py

# 纯 JSON 输出（适合 CI 监控归档）
python3 scripts/benchmark_v3.py --json

# 包含 FFmpeg 多镜短视频渲染压测
python3 scripts/benchmark_v3.py --with-video --output /tmp/omni_bench_v3.json
```

---

## 6. 生产安全加固清单 (Security Hardening Checklist)

- [ ] **AES-256-GCM 主密钥 (`OMNI_MASTER_ENCRYPTION_KEY`)**：使用 ≥ 32 字节高熵随机值并离线备份；所有 LLM Key、平台 Cookie/Token 均以此密钥加密落库。
- [ ] **JWT 签名密钥 (`OMNI_SECRET_KEY`)**：与主加密密钥保持独立，定期轮换；同时确保 `OMNI_DEV_AUTO_LOGIN=false`。
- [ ] **修改默认管理员口令**：首次部署务必覆盖 `OMNI_BOOTSTRAP_ADMIN_PASSWORD`，并为协作角色分配最小权限（`admin` / `editor` / `viewer`）。
- [ ] **TLS 反向代理与 WebSocket 透传**：生产环境严禁直接裸露 `8000` / `9000` / `9001` 至公网；使用 Nginx 或 Caddy 终止 HTTPS (TLS 1.3)，并开启 WebSocket 升级头（`/ws/executor`, `/ws/events`, `/api/executors/ws`）及 SSE 缓冲关闭（`proxy_buffering off;` 用于 `/api/v3/studio/produce-stream`）：
  ```nginx
  location /ws/ {
      proxy_pass http://127.0.0.1:8000;
      proxy_http_version 1.1;
      proxy_set_header Upgrade $http_upgrade;
      proxy_set_header Connection "upgrade";
      proxy_read_timeout 3600s;
  }
  location /api/v3/studio/produce-stream {
      proxy_pass http://127.0.0.1:8000;
      proxy_buffering off;
      proxy_cache off;
      chunked_transfer_encoding on;
  }
  ```
- [ ] **非 Root 容器运行**：`Dockerfile.backend`（用户 `omni`）与 `Dockerfile.agent`（用户 `omniagent`）均默认非特权运行；`~/.omnimedia/agent_config.json` 强制 `0600` 权限且对 `pairing_token` 自动 Fernet 加密。
- [ ] **定期备份与灾备**：每日对 `pg_data` 执行 `pg_dump` 逻辑备份并对 `minio_data` 配置跨区对象复制。
