/**
 * OmniMedia Studio v4.0 — Bilingual Internationalization Engine (ZH / EN)
 * Persists user language choice in localStorage("omni_ui_lang") and updates DOM cleanly.
 */

const LANG_STORAGE_KEY = "omni_ui_lang";
const SUPPORTED_LANGS = new Set(["zh", "en"]);

export const DICTIONARY = {
  zh: {
    // Brand
    "brand.title": "OmniMedia Studio",
    "brand.subtitle": "v4.0 · Prism Atelier 创作台",

    // 11 Navigation Views
    "nav.studio_hub": "Prism 创作首页",
    "nav.overview": "总览驾驶舱",
    "nav.sources": "全球信源与聚类池",
    "nav.factory": "AI 内容与视频工厂",
    "nav.pipelines": "全自动管道与增长",
    "nav.calendar": "全局排期日历与协作",
    "nav.intelligence": "品牌·竞品·合规·ROI",
    "nav.accounts": "账号矩阵与三模路由",
    "nav.executors": "执行集群与风控接管",
    "nav.publish": "发布状态机与复盘",
    "nav.settings": "系统设置中心",

    // 11 View Headings & Subtitles
    "view.studio_hub.title": "Prism 创作首页",
    "view.studio_hub.subtitle": "灵感模板市场 · 爆款钩子工坊 · 六维质量雷达 · 一键离线创作套件",
    "view.overview.title": "总览驾驶舱",
    "view.overview.subtitle": "全自动无人值守内容工厂 · 热点极速抢跑 · 三模节点与风控状态一览",
    "view.sources.title": "全球信源与事件聚类池",
    "view.sources.subtitle": "国内外前沿热点双向抓取 · 万能 URL/YouTube 即时投喂 · 72h 语义去重与多源共振",
    "view.factory.title": "AI 内容与视频工厂",
    "view.factory.subtitle": "冻结母稿与证据溯源 · SSE 流式生产 · 信息图与炫彩卡片渲染 · 分镜时间轴 · 真机安全区仿真",
    "view.pipelines.title": "全自动管道与增长引擎",
    "view.pipelines.subtitle": "拖拽连线 DAG 画布 · Breaking Sprint · A/B 封面赛马 · 自动互动与养号 · 自进化 Prompt 回滚",
    "view.calendar.title": "全局排期日历与团队协作",
    "view.calendar.subtitle": "14 天可视化排期拖拽重排 · 黄金发布时段推荐 · 同账号 30 分钟防碰撞 · 审计日志与只读预览",
    "view.intelligence.title": "品牌知识库 · 竞品雷达 · 合规体检 · 变现 ROI",
    "view.intelligence.subtitle": "私有 Brand Kit RAG 检索 · 3× 异常爆款逆向拆解 · 广告法违禁词实时高亮 · 变现短链与成本 ROI 看板",
    "view.accounts.title": "账号矩阵与三模路由",
    "view.accounts.subtitle": "18+ 国内外平台 · 智能降级链 · 一键扫码登录向导 · 指纹浏览器 CDP / ADB 设备绑定",
    "view.executors.title": "执行集群与实时风控接管台",
    "view.executors.subtitle": "分布式节点配对令牌 · 地域网络隔离 · 可点击拖拽远程画面接管与断点续跑",
    "view.publish.title": "发布状态机与数据复盘",
    "view.publish.subtitle": "幂等任务队列 · 四引擎降级轨迹 · 24h/7d 跨平台数据回流与复盘",
    "view.settings.title": "系统设置中心",
    "view.settings.subtitle": "AES-256-GCM 加密模型路由 · 飞书/钉钉/Telegram 告警通路 · 连通性一键诊断 · API Key 管理",

    // Topbar & Shell Actions
    "topbar.refresh": "刷新视图",
    "topbar.cmdk": "命令面板",
    "topbar.notifications": "通知中心",
    "topbar.shortcuts": "快捷键",
    "topbar.lang": "EN",
    "topbar.scheduler_running": "常驻调度器：运行中",
    "topbar.scheduler_paused": "调度器：已暂停",
    "topbar.online_nodes": "在线节点",
    "topbar.auth": "账号登录 / 切换",
    "topbar.ws_loading": "加载工作区...",
    "topbar.ws_live": "实时总线已连接",

    // 4 Themes
    "theme.prism": "晨曦",
    "theme.ocean": "蔚蓝",
    "theme.midnight": "星夜",
    "theme.editorial": "暖白",
    "theme.prism.full": "晨曦彩绘 (Prism Sunrise)",
    "theme.ocean.full": "蔚蓝海岸 (Ocean Coast)",
    "theme.midnight.full": "丝绒星夜 (Velvet Midnight)",
    "theme.editorial.full": "暖白编辑部 (Warm Editorial)",

    // Studio Hub & Common UI Labels
    "hero.eyebrow": "APP STORE 精选级创作体验 · v4.0",
    "hero.title": "把每一次热点洞察，锻造成多平台爆款资产",
    "hero.subtitle": "统一调度全球信源、AI 图文与竖屏视频工厂、六维爆款质量雷达与跨平台发布矩阵。",
    "hero.cta_primary": "一键启动创作",
    "hero.cta_secondary": "探索精选模板",
    "hero.readiness_label": "STUDIO READINESS",
    "hero.readiness_title": "创作系统就绪度",

    "quickstart.title": "4 步快速起飞指南",
    "quickstart.dismiss": "收起引导",
    "templates.title": "精选爆款模板市场",
    "templates.launch": "使用此模板",
    "hooks.title": "AI 爆款钩子工坊",
    "radar.title": "六维爆款质量雷达",
    "export.zip": "打包导出创作套件 (.zip)",
    "notif.title": "实时通知中心",
    "notif.empty": "暂无新通知，一切运行平稳",
    "notif.clear": "全部已读",
    "shortcuts.title": "桌面快捷键一览",
    "common.loading": "正在加载工作台...",
    "common.save": "保存",
    "common.cancel": "取消",
    "common.close": "关闭",
    "common.copy": "复制",
    "common.generate": "立即生成",
    "common.score": "综合评分",
  },

  en: {
    // Brand
    "brand.title": "OmniMedia Studio",
    "brand.subtitle": "v4.0 · Prism Atelier",

    // 11 Navigation Views
    "nav.studio_hub": "Prism Studio Hub",
    "nav.overview": "Command Overview",
    "nav.sources": "Global Sources & Clusters",
    "nav.factory": "AI Content & Video Factory",
    "nav.pipelines": "Auto Pipelines & Growth",
    "nav.calendar": "Schedule Calendar & Team",
    "nav.intelligence": "Brand · Radar · Compliance · ROI",
    "nav.accounts": "Account Matrix & Routing",
    "nav.executors": "Executors & Risk Takeover",
    "nav.publish": "Publish State & Analytics",
    "nav.settings": "System Settings",

    // 11 View Headings & Subtitles
    "view.studio_hub.title": "Prism Studio Hub",
    "view.studio_hub.subtitle": "Curated Template Gallery · Viral Hook Workshop · 6-Axis Quality Radar · Instant Export Kit",
    "view.overview.title": "Command Overview",
    "view.overview.subtitle": "Autonomous multi-platform content factory · Breaking-news sprint · Live executor & risk telemetry",
    "view.sources.title": "Global Sources & Event Clusters",
    "view.sources.subtitle": "Cross-border trend harvesting · Universal URL & YouTube ingest · 72h semantic dedup & resonance",
    "view.factory.title": "AI Content & Video Factory",
    "view.factory.subtitle": "Evidence-locked drafts · SSE live generation · Vibrant cards & infographics · Timeline & phone preview",
    "view.pipelines.title": "Auto Pipelines & Growth Engine",
    "view.pipelines.subtitle": "Visual drag-and-drop DAG canvas · Breaking Sprint · A/B cover racing · Self-evolving prompts",
    "view.calendar.title": "Global Schedule Calendar & Team",
    "view.calendar.subtitle": "14-day drag-and-drop calendar · Golden slot AI recommendations · 30-min anti-collision & audit logs",
    "view.intelligence.title": "Brand Kit · Competitor Radar · Compliance · ROI",
    "view.intelligence.subtitle": "Private Brand RAG · 3x viral outlier breakdown · Live compliance highlighter · Attribution & ROI dashboard",
    "view.accounts.title": "Account Matrix & Tri-Mode Routing",
    "view.accounts.subtitle": "18+ global platforms · Smart fallback chains · One-click QR login · CDP / ADB device binding",
    "view.executors.title": "Executor Cluster & Risk Takeover",
    "view.executors.subtitle": "Distributed node pairing · Geo-network isolation · Interactive remote canvas takeover & resume",
    "view.publish.title": "Publish State Machine & Review",
    "view.publish.subtitle": "Idempotent job queue · 4-engine fallback traces · 24h/7d cross-platform performance loop",
    "view.settings.title": "System Settings Center",
    "view.settings.subtitle": "AES-256-GCM model routing · Feishu/DingTalk/Telegram alerts · Connectivity diagnostics · API keys",

    // Topbar & Shell Actions
    "topbar.refresh": "Refresh",
    "topbar.cmdk": "Command",
    "topbar.notifications": "Notifications",
    "topbar.shortcuts": "Shortcuts",
    "topbar.lang": "中文",
    "topbar.scheduler_running": "Scheduler: Live",
    "topbar.scheduler_paused": "Scheduler: Paused",
    "topbar.online_nodes": "Online Nodes",
    "topbar.auth": "Sign In / Switch",
    "topbar.ws_loading": "Loading workspace...",
    "topbar.ws_live": "Realtime bus connected",

    // 4 Themes
    "theme.prism": "Prism",
    "theme.ocean": "Ocean",
    "theme.midnight": "Midnight",
    "theme.editorial": "Warm",
    "theme.prism.full": "Prism Sunrise",
    "theme.ocean.full": "Ocean Coast",
    "theme.midnight.full": "Velvet Midnight",
    "theme.editorial.full": "Warm Editorial",

    // Studio Hub & Common UI Labels
    "hero.eyebrow": "EDITORIAL CREATOR EXPERIENCE · v4.0",
    "hero.title": "Turn every breaking insight into vibrant multi-platform assets",
    "hero.subtitle": "Orchestrate global sources, AI visual & video production, 6-axis viral scoring, and automated publishing in one luminous workspace.",
    "hero.cta_primary": "Start Creating",
    "hero.cta_secondary": "Browse Templates",
    "hero.readiness_label": "STUDIO READINESS",
    "hero.readiness_title": "Workspace Readiness",

    "quickstart.title": "4-Step Creator Launchpad",
    "quickstart.dismiss": "Dismiss",
    "templates.title": "Curated Viral Templates",
    "templates.launch": "Use Template",
    "hooks.title": "AI Viral Hook Workshop",
    "radar.title": "6-Axis Viral Quality Radar",
    "export.zip": "Export Creator Kit (.zip)",
    "notif.title": "Notification Center",
    "notif.empty": "All clear — no new alerts right now",
    "notif.clear": "Mark all read",
    "shortcuts.title": "Keyboard Shortcuts",
    "common.loading": "Loading workspace...",
    "common.save": "Save",
    "common.cancel": "Cancel",
    "common.close": "Close",
    "common.copy": "Copy",
    "common.generate": "Generate",
    "common.score": "Overall Score",
  },
};

let _memoryLang = "zh";

/**
 * Get the active UI language ("zh" or "en").
 * @returns {"zh" | "en"}
 */
export function getLang() {
  try {
    if (typeof localStorage !== "undefined") {
      const saved = localStorage.getItem(LANG_STORAGE_KEY);
      if (saved && SUPPORTED_LANGS.has(saved)) {
        _memoryLang = saved;
        return saved;
      }
    }
  } catch {
    // Ignore restricted storage environments
  }
  return _memoryLang;
}

/**
 * Translate a dictionary key using the current language, with optional fallback.
 * @param {string} key
 * @param {string} [fallback]
 * @returns {string}
 */
export function t(key, fallback) {
  const lang = getLang();
  const table = DICTIONARY[lang] || DICTIONARY.zh;
  if (Object.prototype.hasOwnProperty.call(table, key)) {
    return table[key];
  }
  if (Object.prototype.hasOwnProperty.call(DICTIONARY.zh, key)) {
    return DICTIONARY.zh[key];
  }
  return fallback !== undefined ? String(fallback) : String(key);
}

/**
 * Set the active UI language, persist in localStorage("omni_ui_lang"), and update DOM.
 * @param {string} lang
 * @returns {"zh" | "en"}
 */
export function setLang(lang) {
  const normalized = SUPPORTED_LANGS.has(lang) ? lang : "zh";
  _memoryLang = normalized;
  try {
    if (typeof localStorage !== "undefined") {
      localStorage.setItem(LANG_STORAGE_KEY, normalized);
    }
  } catch {
    // Ignore restricted storage environments
  }

  if (typeof document !== "undefined") {
    if (document.documentElement) {
      document.documentElement.lang = normalized === "en" ? "en" : "zh-CN";
      document.documentElement.dataset.lang = normalized;
    }
    applyDomTranslations(document);
  }

  if (typeof window !== "undefined" && typeof CustomEvent === "function") {
    window.dispatchEvent(new CustomEvent("omni:langchange", { detail: { lang: normalized } }));
  }

  return normalized;
}

/**
 * Apply translations to [data-i18n*] elements and core studio navigation/header labels.
 * @param {Document | Element} [root]
 */
export function applyDomTranslations(root) {
  const scope = root || (typeof document !== "undefined" ? document : null);
  if (!scope || typeof scope.querySelectorAll !== "function") return;

  const lang = getLang();

  scope.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key, el.textContent || key);
  });

  scope.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (key) el.setAttribute("placeholder", t(key, el.getAttribute("placeholder") || ""));
  });

  scope.querySelectorAll("[data-i18n-title]").forEach((el) => {
    const key = el.getAttribute("data-i18n-title");
    if (key) el.setAttribute("title", t(key, el.getAttribute("title") || ""));
  });

  scope.querySelectorAll("[data-i18n-aria]").forEach((el) => {
    const key = el.getAttribute("data-i18n-aria");
    if (key) el.setAttribute("aria-label", t(key, el.getAttribute("aria-label") || ""));
  });

  // Update sidebar nav items without destroying .nav-icon / .nav-dot / .nav-badge
  scope.querySelectorAll("#mainNav .nav-item[data-view]").forEach((btn) => {
    const viewKey = btn.dataset.view;
    if (!viewKey) return;
    const translated = t(`nav.${viewKey}`, "");
    if (!translated) return;
    const labelSpan = btn.querySelector(".nav-label");
    if (labelSpan) {
      labelSpan.textContent = translated;
    } else {
      for (const node of Array.from(btn.childNodes)) {
        if (node.nodeType === 3 && node.textContent.trim()) {
          node.textContent = translated;
          break;
        }
      }
    }
  });

  // Update active page heading & subtitle if present
  const activeBtn = scope.querySelector("#mainNav .nav-item.active[data-view]");
  if (activeBtn) {
    const activeView = activeBtn.dataset.view;
    const titleEl = scope.querySelector("#viewTitle");
    const subEl = scope.querySelector("#viewSubtitle");
    if (titleEl && DICTIONARY[lang]?.[`view.${activeView}.title`]) {
      titleEl.textContent = t(`view.${activeView}.title`);
    }
    if (subEl && DICTIONARY[lang]?.[`view.${activeView}.subtitle`]) {
      subEl.textContent = t(`view.${activeView}.subtitle`);
    }
  }

  // Update language toggle button text & state if present
  const langBtn = scope.querySelector("#v4LangToggle, .lang-toggle-btn");
  if (langBtn) {
    langBtn.dataset.lang = lang;
    const lbl = langBtn.querySelector(".lang-toggle-label");
    if (lbl) lbl.textContent = t("topbar.lang");
  }
}
