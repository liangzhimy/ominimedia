# OmniMedia Studio v2.0

工业级、可私有化部署（同时预留多租户 SaaS 扩展）的 **全球化 AI 自媒体全自动内容工厂与 AI MCN 增长操作系统**。

## 核心架构
- **控制面后端**：FastAPI + Async SQLAlchemy 2.0 + Alembic（SQLite 零配置 / PostgreSQL 无缝切换）+ APScheduler 常驻调度器。
- **生产安全与跨网分发**：全表 `workspace_id` 租户隔离、AES-256-GCM 凭证/配置加密、JWT + `X-API-Key` + `/mcp` 强制鉴权、`/ws/executor` 配对令牌鉴权、`StorageBackend`（Local / S3）HMAC-SHA256 签名素材分发 + SHA-256 校验。
- **10× 内容与视觉工厂**：72h 语义聚类去重与 Evidence Pack、爆款基因库 RAG、三角色对抗编辑部（Writer × Fact-Checker × Red-Team Critic，不达标自动打回重写最多 2 轮）、`asyncio.gather` 全链路 DAG 并发、Playwright 2× DPR 4 主题杂志卡片（`1080×1440` / `1280×720`）、FFmpeg 多分镜 Ken Burns 运镜 + ASS 词级高亮字幕 + BGM 自动闪避 + `ffprobe` 校验 + 外网视频翻译配音二创。
- **三模四引擎发布**：官方 API/OAuth2 + Chrome MV3 本地加密伴侣插件（`chrome-extension/`）+ Chrome CDP 热池/指纹浏览器/扫码登录向导 + Android ADB/ADBKeyboard 中文输入/VLM 视觉自愈 + 分布式 `executor-agent/agent.py` + 地域网络隔离 + 实时画布风控交互接管。
- **AI MCN 增长 OS**：Breaking Sprint 热点极速抢跑、A/B 封面赛马与基因反哺、发布后自动互动（敏感转人工）、养号挖爆款、24h/7d 数据回流与自进化 Prompt 优化器（支持版本历史一键回滚）。

## 快速启动
```bash
alembic upgrade head
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```
访问 `http://127.0.0.1:8000` 即可进入 8 大视图旗舰控制台（默认管理员 `admin` / `omni-admin-v2`）。
