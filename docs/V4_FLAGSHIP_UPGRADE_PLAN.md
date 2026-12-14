# OmniMedia Studio v4.0「Prism Atelier 旗舰版」— App Store 推荐级视觉与 10× 功能质量跃迁路线图

> **设计目标**：对标 **Apple App Store 编辑推荐（Mac Discover / App of the Day）与 Apple Design Awards 6 大评审维度**，打造一款**色彩鲜明、辨识度极高、极具创意工作室生命力**的旗舰级桌面应用软件，同时从 6 个工程与产品维度实现软件功能与质量的跨越式升级。

---

## 一、对标 App Store 编辑推荐位 & Apple Design Awards 诊断与优化建议

### 1. 界面显示效果 10× 跃迁策略（告别沉闷黑白灰，打造专属「Prism Atelier 棱镜画室」美学）

| 评审维度 | v3.0 现存短板 | v4.0 Prism Atelier 旗舰升级方案 |
|---|---|---|
| **Visuals & Graphics（色彩与质感）** | 仅单一暖灰+砖红或深炭黑，缺少层次与明快活力；大量使用原始 Emoji | 引入 **「晨曦彩绘 (Prism Sunrise)」** 默认主视觉：通透日光画布 + 磨砂玻璃侧栏 + 定制 3D 棱镜主视觉画作 (`/assets/prism_atelier_banner.jpg`) 与 macOS 质感方圆图标 (`/assets/omnimedia_prism_icon.png`)；按功能域赋予高明度宝石色（珊瑚橙=内容工厂、钴海蓝=信源雷达、翡翠绿=增长与ROI、琥珀金=排期抢跑、玫红=合规风控、天青=自动管道），并提供 **晨曦彩绘 / 蔚蓝海岸 / 丝绒星夜 / 暖白编辑** 4 套全彩皮肤（绝不使用廉价暗黑紫光套路）。 |
| **Uniqueness（强辨识度）** | 偏传统 SaaS 后台表格式样 | (1) 定制 **30+ Apple SF Symbols 风格矢量 SVG 图标库** 全面取代粗陋 Emoji；(2) 总览首屏打造 **App Store 推荐级 Prism Atelier 创意主舞台**（带动态健康/共振环形仪表盘 + 一键战役启动台）；(3) **六大平台原生品牌色胶囊**（小红书珊瑚红、抖音青红、公众号翡翠绿、B站天蓝、X 深靛蓝、YouTube 宝石红），一眼识别平台归属。 |
| **Delight & Interaction（愉悦与流畅）** | 通知转瞬即逝、新用户无引导、无快捷键与多语支持 | (1) **实时通知中心抽屉**（保留 WebSocket/发布/风控历史并支持一键跳转）；(2) **新用户 60 秒首单创作引导卡**（符合 App Store 首次体验黄金法则）；(3) **键盘快捷键速查面板 (`?`)** 与增强 `⌘K` 全局命令面板；(4) 弹簧微动效与数值跳动反馈（完整支持 `prefers-reduced-motion`）。 |
| **Accessibility & Localization** | 缺少语义地标、焦点环、单语界面 | WCAG AA 对比度校验、`:focus-visible` 高亮环、全响应式无横向溢出布局、**顶栏 `中文 / EN` 实时双语切换**。 |

### 2. 软件功能与质量 10× 跃迁策略（多维协同）

1. **创意模板市场 & 一键全自动战役启动台 (`/api/v4/templates/*`, `/api/v4/campaigns/*`)**
   - 内置 10 套跨平台爆款玩法模板（小红书对比测评/避坑指南、抖音 3 秒反差口播/热榜快评、公众号深度研报、X 高赞英文 Thread、YouTube Shorts 拆解、双语出海矩阵等）+ 自定义模板库；
   - **一键战役编排**：单次点击自动串联 `热点事件簇 → 品牌 RAG 注入 → DAG 多模态生产 → 信息图渲染 → 广告法合规自动脱敏 → 可选黄金时段排期`，输出完整步骤追踪。
2. **爆款基因评分雷达 & AI 5 钩子生成器 (`/api/v4/viral-lab/*`)**
   - 发布前 6 维量化预测（钩子好奇度、数据密度、可读节奏、平台原生契合度、合规安全度、情绪共鸣度），渲染 **零依赖 6 轴 SVG 雷达图 + 动态综合分环**；
   - 一键生成 5 种风格（数据/反常识/悬念/故事/清单）高转化标题与开头钩子，附预测分并一键写回指定变体。
3. **AI 黄金时段自动排期 & 一键成品交付包 ZIP 导出 (`/api/v4/calendar/auto-fill`, `/api/v4/export/*`)**
   - **智能防碰撞排期**：自动将就绪变体按平台黄金时段装箱排入未来 7~14 天日历，严格保证同账号 ≥35 分钟间隔；
   - **成品交付 ZIP 打包**：一键下载包含高清 3:4 卡片、信息图、MP4 视频、`.srt` 字幕、`copy.md`、`copy.html` 与 `manifest.json` 的标准交付压缩包；支持无密工作区 JSON 快照备份。
4. **全链路工程质量可观测与一键自愈引擎 (`/api/v4/quality/*`)**
   - ASGI 遥测中间件自动注入 `X-Request-ID` 与 `X-Response-Time-Ms`，维护 500 请求滚动窗口 `p50 / p95 / p99` 延迟与错误率；
   - **6 维系统质量体检（0~100 分 / A+~C 等级）**：API SLA、数据库 WAL 与迁移完整性、FFmpeg/Chromium/存储健康度、安全与防关联、内容合规率、调度器与卡死任务巡检；
   - **一键自愈修复**：自动解锁超时卡死任务、清理过期缓存、补齐默认合规规则与内置模板。
5. **高颜值视觉渲染引擎 v4 扩展**
   - 新增 3 套明快工作室杂志视觉主题（`coral_sunset`、`azure_prism`、`emerald_botanical`）+ 2 套全新信息图版式（`radar_scorecard` 6 轴评分卡、`quote_poster` 玻璃态金句海报）。

---

## 二、5 路子代理并发 Worktree 分工（文件 100% 互斥）

| 子代理 | Git Worktree & 分支 | 独占交付文件 |
|---|---|---|
| **Track 1** | `../omni-wt-v4-design-system` (`feat/v4-design-system`) | `frontend/css/prism_atelier.css`, `frontend/js/components/icons.js`, `frontend/js/components/i18n.js`, `backend/app/services/vibrant_card_themes.py`, `tests/test_v4_vibrant_cards.py` |
| **Track 2** | `../omni-wt-v4-campaign-lab` (`feat/v4-campaign-lab`) | `backend/app/services/template_campaign.py`, `backend/app/services/viral_lab.py`, `backend/app/api/studio_v4.py`, `tests/test_v4_campaign_viral_lab.py` |
| **Track 3** | `../omni-wt-v4-export-autopilot` (`feat/v4-export-autopilot`) | `backend/app/services/export_studio.py`, `backend/app/services/smart_scheduler.py`, `backend/app/api/export_autopilot.py`, `tests/test_v4_export_autopilot.py` |
| **Track 4** | `../omni-wt-v4-quality-telemetry` (`feat/v4-quality-telemetry`) | `backend/app/core/telemetry.py`, `backend/app/services/quality_diagnostics.py`, `backend/app/api/quality_v4.py`, `tests/test_v4_quality_telemetry.py` |
| **Track 5** | `../omni-wt-v4-flagship-ui` (`feat/v4-flagship-ui`) | `frontend/js/components/radar_chart.js`, `frontend/js/components/delight_center.js`, `frontend/js/views/studio_hub.js`, `frontend/js/v4_prism_shell.js` |

---

## 三、验收闸门（v4.0.0）
1. `alembic upgrade head` 无损升级至 `0003_v4_flagship_prism`；
2. 全量 `pytest -v tests/`（v2 + v3 + v4 全部用例）100% PASS；
3. 常驻 FastAPI + 在线 `executor-agent` 下执行 **11 视图 Playwright E2E**（覆盖「晨曦彩绘 / 蔚蓝海岸 / 丝绒星夜」多皮肤、中英切换、创意工坊一键战役、6 轴爆款雷达、AI 黄金自动排期、ZIP 下载、质量体检自愈、零水平溢出校验 `scrollWidth <= clientWidth`、`console_errors == []`、`page_errors == []`、`http_errors == []`）；
4. 使用 `view_file` 人工视觉审计全套新界面截图与新信息图卡片，迭代至 App Store 推荐位水准并打上 `v4.0.0` Tag。
