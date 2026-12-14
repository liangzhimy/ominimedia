# OmniMedia Studio v3.0 — 世界顶级产品迭代总计划（子代理并发 + Git Worktree 合入版）

> **新 Session 直接执行指令**：请阅读本计划并严格按 **Phase 0 → Phase 1（5 个子代理在独立 Git Worktree 并发实现）→ Phase 2（按序 `git merge --no-ff` 合入 `main`、主入口接线并清理 Worktree）→ Phase 3（全量 `pytest` + 常驻服务 & `executor-agent` + 10 视图 Playwright E2E + 视觉审计）** 完整落地，直至全部测试通过并打上 `v3.0.0` Tag。

---

## 0. 当前基线与环境约定

- **现有工程路径**：`/home/antigravity/omni-media-studio`（OmniMedia Studio v2.0 已完整落地，17/17 `pytest` 通过，8 视图 Playwright E2E 零报错通过）。
- **当前 Git 状态**：尚未执行 `git init`（Phase 0 需先初始化主分支 `main` 并提交 v2.0 基线）。
- **并发与 Worktree 铁律**：
  1. **契约先行（Contract-First）**：所有跨模块共享文件（`models.py`、`alembic`、`schemas.py`、基础 CSS tokens）必须在 Phase 0 由主控 Agent 在 `main` 分支一次性提交完毕，再切出 5 个独立 Git Worktree。
  2. **文件所有权严格隔离**：Phase 1 中 5 个子代理各自拥有**100% 互斥的文件清单**，严禁修改其他子代理负责的文件或共享入口文件，确保 Phase 2 合入零冲突。
  3. **子代理启动方式**：由主控 Agent 在宿主机先执行 `git worktree add`，再并行调用 5 个子代理（`invoke_subagent`, `TypeName="self"`, `Workspace="inherit"`），为每个子代理明确指定其专属 worktree 绝对路径（`../omni-wt-<track>`）作为 `Cwd` 与文件读写根目录；每个子代理在其 worktree 内完成编码、单测与 `git commit`。
  4. **零占位原则**：严禁 TODO、严禁空函数桩，所有新后端 API、新渲染能力、新前端交互组件必须真实可运行、有离线确定性兜底并通过自动化测试与真实 Chromium 视觉审计。

---

## 1. Phase 0：主控 Agent 串行落地 Git 基线与共享契约（`main` 分支）

### 1.1 初始化 Git 仓库与 v2.0 基线提交
1. 在 `/home/antigravity/omni-media-studio/.gitignore` 写入忽略规则：
   `data/*.db*`, `data/media/`, `data/visual_audit/`, `data/.secret_key`, `data/.bootstrap_api_key`, `data/.live_node.json`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, `.env`
2. 执行：
   ```bash
   git init -b main
   git config user.name "OmniMedia Architect"
   git config user.email "architect@omnimedia.local"
   git add .
   git commit -m "chore: baseline OmniMedia Studio v2.0 (17/17 pytest + 8-view E2E verified)"
   ```

### 1.2 落地 v3.0 共享契约层（提交到 `main`）
1. **扩展 `backend/app/models.py`**（所有新表全量带 `workspace_id`）：
   - `BrandKnowledgeDoc`：`id, workspace_id, title, doc_type[brand_kit|article|pdf|product_sheet], content, chunks_json, embedding_json, brand_palette_json, watermark_text, enabled, created_at`
   - `CompetitorAccount`：`id, workspace_id, platform, handle, display_name, niche, avg_engagement_rate, enabled, last_scanned_at, created_at`
   - `CompetitorPost`：`id, workspace_id, competitor_id, platform, title, url, views, likes, engagement_rate, outlier_multiplier, deconstruction_json, promoted_pattern_id, created_at`
   - `ComplianceRule`：`id, workspace_id, platform, category[ad_law|platform_ban|brand_taboo], pattern, severity[block|warn], replacement_hint, enabled`
   - `ConversionLink`：`id, workspace_id, short_code[unique], target_url, publish_job_id, account_id, utm_campaign, clicks, leads_count, revenue_usd, leads_json, created_at`
   - `CostLedger`：`id, workspace_id, master_id, variant_id, category[llm|tts|image|video], provider, model, input_tokens, output_tokens, cost_usd, created_at`
   - `AuditLog`：`id, workspace_id, actor_user_id, actor_name, action, resource_type, resource_id, diff_json, share_token, created_at`
   - `ContentVariant` 增补可空列：`compliance_report_json`（JSON）、`cost_usd`（Float, default `0.0`）、`voice_config_json`（JSON）。
2. **新增 Alembic 迁移** `alembic/versions/0002_v3_world_class_upgrade.py`，并运行 `alembic upgrade head`。
3. **在 `backend/app/schemas.py` 追加 v3.0 Pydantic 请求/响应模型**。
4. **在 `frontend/css/studio.css` 追加 v3.0 主题（`[data-theme="darkroom"]`、`[data-theme="ink"]`）及命令面板、真机框/安全区、SVG 图表、DAG 画布、排期日历、分镜时间轴、违禁词高亮基础样式**。
5. **提交契约并创建 5 个 Git Worktree**：
   ```bash
   git add .
   git commit -m "feat(core): v3.0 shared models, alembic 0002, schemas, and UI tokens"
   git worktree add -b feat/v3-brand-intel      ../omni-wt-brand-intel      main
   git worktree add -b feat/v3-media-studio     ../omni-wt-media-studio     main
   git worktree add -b feat/v3-growth-commerce  ../omni-wt-growth-commerce  main
   git worktree add -b feat/v3-ui-flagship      ../omni-wt-ui-flagship      main
   git worktree add -b feat/v3-devops-scale     ../omni-wt-devops-scale     main
   ```

---

## 2. Phase 1：5 个子代理并发实现规格（文件所有权 100% 互斥）

### Subagent A (`../omni-wt-brand-intel`, branch `feat/v3-brand-intel`)
- **独占文件**：`backend/app/services/brand_rag.py`, `backend/app/services/competitor_radar.py`, `backend/app/services/compliance_guard.py`, `backend/app/api/brand_intel.py`, `tests/test_v3_brand_intel.py`
- **交付**：
  1. 私有品牌知识库 & Brand Kit 文档分块、向量检索与 Top-K 注入；
  2. 竞品博主监控、3× 异常爆款识别、标题/钩子/分镜节奏/情绪曲线逆向拆解、一键转存 `ViralPattern` 或转入 `EventCluster`；
  3. 广告法/小红书/抖音极限词与敏感词字符级定位高亮扫描 + 一键安全替换 + 多账号代理/CDP/ADB 防关联冲突体检；
  4. API：`/api/v3/brand/*`, `/api/v3/competitors/*`, `/api/v3/compliance/*` + `pytest` 100% 通过后 commit。

### Subagent B (`../omni-wt-media-studio`, branch `feat/v3-media-studio`)
- **独占文件**：`backend/app/services/infographic_renderer.py`, `backend/app/services/timeline_engine.py`, `backend/app/api/studio_stream.py`, `tests/test_v3_media_studio.py`
- **交付**：
  1. 3 套信息图/高级视觉卡片版式：`comparison_chart`（SVG 对比柱状图）、`timeline_flow`（时间轴流程图）、`hero_overlay`（底图毛玻璃叠字 + 品牌水印），以及防搬运像素级微扰动；
  2. 分镜时间轴编辑引擎：支持重排/修改单镜文案/运镜（`zoom_in`/`zoom_out`/`pan_left`/`pan_right`）/音色预设/BGM 风格并局部重渲 MP4（经 `ffprobe_validate` 校验）；
  3. SSE 实时流式生产端点 `GET /api/v3/studio/produce-stream` + `PUT /api/v3/studio/variants/{id}/scenes` + `POST /api/v3/studio/variants/{id}/infographic` + `pytest` 100% 通过后 commit。

### Subagent C (`../omni-wt-growth-commerce`, branch `feat/v3-growth-commerce`)
- **独占文件**：`backend/app/services/commerce_roi.py`, `backend/app/services/collab_audit.py`, `backend/app/api/commerce_calendar.py`, `tests/test_v3_growth_commerce.py`
- **交付**：
  1. 变现短链 `/r/{short_code}`（UTM 追踪 + 原子点击计数）与线索 CRM + `CostLedger` Token/媒体成本 vs 曝光/线索 ROI 趋势统计；
  2. 全局 14 天排期日历 API（`GET /api/v3/calendar/events`、`PATCH /api/v3/calendar/jobs/{id}/reschedule`、黄金时段推荐与同账号 30 分钟冲突检测）；
  3. 多租户操作审计日志 `AuditLog`、结构化修订 Diff 对比、甲方只读预览分享 Token + `pytest` 100% 通过后 commit。

### Subagent D (`../omni-wt-ui-flagship`, branch `feat/v3-ui-flagship`)
- **独占文件**：`frontend/js/components/command_palette.js`, `frontend/js/components/phone_preview.js`, `frontend/js/components/charts.js`, `frontend/js/components/dag_canvas.js`, `frontend/js/views/calendar.js`, `frontend/js/views/intelligence.js`, `frontend/js/v3_enhancements.js`
- **交付**：
  1. `Cmd/Ctrl + K` 全局命令面板；
  2. 暖白编辑部 / 深炭黑暗房 / 极简印刷 3 皮肤一键切换；
  3. 真机平台仿真预览器（小红书 3:4 轮播、抖音/Shorts 9:16 沉浸播放 + 可开关防遮挡安全区红线、公众号阅读）；
  4. 零依赖 SVG 图表库（趋势面积图、钩子/ROI 对比条、DAG 并行火焰条、账号健康度热力图）；
  5. 拖拽连线式 DAG 管道画布；
  6. 视图 9 `calendar.js`（拖拽重排周排期日历）与视图 10 `intelligence.js`（品牌知识库 / 竞品雷达拆解 / 违禁词实时高亮 / 变现短链与 ROI 看板）；
  7. `v3_enhancements.js` 无侵入增强挂载 + `node --check` 全部语法通过后 commit。

### Subagent E (`../omni-wt-devops-scale`, branch `feat/v3-devops-scale`)
- **独占文件**：`docker/Dockerfile.backend`, `docker/Dockerfile.agent`, `docker-compose.prod.yml`, `executor-agent/tray_app.py`, `scripts/benchmark_v3.py`, `docs/DEPLOYMENT_V3.md`, `tests/test_v3_devops_config.py`
- **交付**：
  1. 生产级 `docker-compose.prod.yml`（PG+pgvector + Redis + MinIO + 可水平扩展 `render-worker`）；
  2. 桌面可视化配置/托盘引导版 `executor-agent/tray_app.py`；
  3. `scripts/benchmark_v3.py` 并发压测基准工具与部署文档 + `pytest` 通过后 commit。

---

## 3. Phase 2：Git Worktree 顺序合入与轻量接线（主控 Agent）

1. 按 `feat/v3-brand-intel → feat/v3-media-studio → feat/v3-growth-commerce → feat/v3-ui-flagship → feat/v3-devops-scale` 依次执行 `git merge --no-ff`，每合入一支即运行对应 `pytest`。
2. 完成 4 处轻量主入口接线：
   - `backend/app/main.py` 注册 3 个新 v3 路由与 `/r/{short_code}`；
   - `backend/app/services/content_factory.py` 接入 Brand RAG、Compliance 扫描与 CostLedger 记账；
   - `backend/app/services/seed.py` 补充 v3 初始演示数据；
   - `frontend/index.html` / `frontend/js/app.js` 挂载 `v3_enhancements.js` 与 `calendar`/`intelligence` 新视图。
3. 清理全部 5 个临时 Worktree 与已合入分支（`git worktree remove` + `git branch -d`）。

---

## 4. Phase 3：全量验证与视觉审计验收闸门

1. `alembic upgrade head` 无损迁移至 `0002`。
2. `pytest -v tests/` 全量通过（v2.0 17 个用例 + v3.0 全部新增用例 100% PASS）。
3. 运行 `python3 scripts/benchmark_v3.py` 输出性能基准。
4. 启动常驻 FastAPI 服务与配对 `executor-agent`，运行扩展版 Playwright E2E 覆盖全部 **10 大视图**与 v3.0 交互（`Cmd+K`、暗房皮肤、真机安全区红线、SSE 进度、信息图渲染、分镜重渲、DAG 画布、日历拖拽、竞品拆解、违禁词高亮、ROI 图表），断言 `console_errors == []`、`page_errors == []`、`http_errors == []`。
5. 使用 `view_file` 人工视觉审计关键截图与新生成的信息图卡片，确认无错位/无断词后执行 `git tag v3.0.0`。
