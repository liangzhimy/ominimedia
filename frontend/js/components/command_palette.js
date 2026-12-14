/**
 * OmniMedia Studio v3.0 — Global Command Palette (Cmd/Ctrl + K).
 * Searchable navigation across all 10 views, 3 visual themes, and instant actions.
 */
import { escapeHtml } from "../api.js";

let _handlers = {
  navigateTo: null,
  setTheme: null,
  openQuickProduce: null,
};
let _initialized = false;
let _isOpen = false;
let _activeIndex = 0;
let _filteredItems = [];
let _backdropEl = null;

function buildActions() {
  const nav = (view, params = {}) => {
    if (typeof _handlers.navigateTo === "function") {
      _handlers.navigateTo(view, params);
    } else {
      const btn = document.querySelector(`#mainNav .nav-item[data-view="${view}"]`);
      btn?.click();
    }
  };

  const applyTheme = (theme) => {
    if (typeof _handlers.setTheme === "function") {
      _handlers.setTheme(theme);
    } else {
      if (theme === "editorial" || !theme) {
        document.documentElement.removeAttribute("data-theme");
      } else {
        document.documentElement.dataset.theme = theme;
      }
      localStorage.setItem("omni_ui_theme", theme || "editorial");
    }
  };

  return [
    // 10 Views
    {
      id: "view-overview",
      group: "导航视图 (10)",
      label: "总览驾驶舱",
      sub: "KPI 态势 · 突发抢跑 · ROI 与账号热力图",
      keywords: "overview home cockpit dashboard 总览 驾驶舱 首页",
      badge: "View 1",
      run: () => nav("overview"),
    },
    {
      id: "view-sources",
      group: "导航视图 (10)",
      label: "全球信源与事件聚类池",
      sub: "全球 + 国内信源抓取 · 万能 URL/YouTube 投喂 · 72h 聚类",
      keywords: "sources rss cluster feed youtube 信源 聚类 热点",
      badge: "View 2",
      run: () => nav("sources"),
    },
    {
      id: "view-factory",
      group: "导航视图 (10)",
      label: "AI 内容与视频工厂",
      sub: "DAG 并发生产 · SSE 流式进度 · 真机预览 · 信息图 · 分镜时间轴",
      keywords: "factory content video card sse studio 工厂 视频 卡片 生产",
      badge: "View 3",
      run: () => nav("factory"),
    },
    {
      id: "view-pipelines",
      group: "导航视图 (10)",
      label: "全自动管道与增长引擎",
      sub: "可视化 DAG 拖拽画布 · 自动互动 · 养号挖爆款 · 自进化回滚",
      keywords: "pipelines dag growth warmup optimizer 管道 增长 拖拽 画布",
      badge: "View 4",
      run: () => nav("pipelines"),
    },
    {
      id: "view-accounts",
      group: "导航视图 (10)",
      label: "账号矩阵与三模路由",
      sub: "18+ 国内外平台 · 扫码登录 · 指纹浏览器 CDP / ADB 设备",
      keywords: "accounts matrix proxy cdp adb 账号 矩阵 登录",
      badge: "View 5",
      run: () => nav("accounts"),
    },
    {
      id: "view-executors",
      group: "导航视图 (10)",
      label: "执行集群与风控接管台",
      sub: "分布式节点 · 实时可交互风控接管画布 · 断点续跑",
      keywords: "executors nodes risk takeover 风控 节点 接管 滑块",
      badge: "View 6",
      run: () => nav("executors"),
    },
    {
      id: "view-publish",
      group: "导航视图 (10)",
      label: "发布状态机与数据复盘",
      sub: "幂等任务队列 · 四引擎降级轨迹 · 24h/7d 数据回流",
      keywords: "publish jobs metrics queue 发布 任务 复盘",
      badge: "View 7",
      run: () => nav("publish"),
    },
    {
      id: "view-settings",
      group: "导航视图 (10)",
      label: "系统设置中心",
      sub: "AES-256-GCM 密钥路由 · 飞书/钉钉/Telegram 告警 · API Keys",
      keywords: "settings config llm alert api key 设置 模型 密钥",
      badge: "View 8",
      run: () => nav("settings"),
    },
    {
      id: "view-calendar",
      group: "导航视图 (10)",
      label: "全局排期日历 (v3.0)",
      sub: "14 天拖拽改期 · 平台黄金时段 · 冲突保护 · 审计与客户分享",
      keywords: "calendar schedule drag reschedule audit share 日历 排期 改期 审计 分享",
      badge: "View 9",
      run: () => nav("calendar"),
    },
    {
      id: "view-intelligence",
      group: "导航视图 (10)",
      label: "品牌知识库 · 竞品雷达 · 合规与 ROI (v3.0)",
      sub: "Brand RAG · 3x 异常爆款拆解 · 广告法违禁词体检 · 变现短链 ROI",
      keywords: "intelligence brand rag competitor compliance roi commerce 品牌 竞品 合规 变现 短链",
      badge: "View 10",
      run: () => nav("intelligence"),
    },

    // 3 Themes
    {
      id: "theme-editorial",
      group: "界面主题切换 (3)",
      label: "切换主题：暖白编辑部 (Editorial)",
      sub: "温润纸张暖白基底，高可读编辑部工作台",
      keywords: "theme editorial warm light 暖白 主题 浅色",
      badge: "Theme",
      run: () => applyTheme("editorial"),
    },
    {
      id: "theme-darkroom",
      group: "界面主题切换 (3)",
      label: "切换主题：暗房工作台 (Darkroom)",
      sub: "低眩光深灰暗房配色，适合夜间视频与图文审校",
      keywords: "theme darkroom dark night 暗房 深色 夜间 主题",
      badge: "Theme",
      run: () => applyTheme("darkroom"),
    },
    {
      id: "theme-ink",
      group: "界面主题切换 (3)",
      label: "切换主题：极简印刷 (Minimal Ink)",
      sub: "纯白高对比墨黑排印风，零阴影利落排版",
      keywords: "theme ink minimal print white 印刷 极简 黑白 主题",
      badge: "Theme",
      run: () => applyTheme("ink"),
    },

    // Quick Actions
    {
      id: "act-sse-produce",
      group: "快捷操作",
      label: "⚡ 启动 SSE 实时流式内容生产",
      sub: "前往内容工厂并启动实时流式 DAG 生产进度面板",
      keywords: "sse stream produce quick 生产 流式 快捷",
      badge: "Action",
      run: () => {
        if (typeof _handlers.openQuickProduce === "function") {
          _handlers.openQuickProduce();
        } else {
          nav("factory", { autoSse: true });
        }
      },
    },
    {
      id: "act-compliance-scan",
      group: "快捷操作",
      label: "🛡 立即打开广告法 & 平台违禁词体检",
      sub: "跳转至合规扫描与账号防关联健康审计面板",
      keywords: "compliance scan ban ad law 合规 扫描 违禁词 体检",
      badge: "Action",
      run: () => nav("intelligence", { tab: "compliance" }),
    },
    {
      id: "act-calendar-jump",
      group: "快捷操作",
      label: "📅 跳转 14 天排期日历与改期视图",
      sub: "拖拽调整 PublishJob 排期与查看平台黄金时段",
      keywords: "calendar jump reschedule 排期 日历 改期",
      badge: "Action",
      run: () => nav("calendar"),
    },
    {
      id: "act-competitor-radar",
      group: "快捷操作",
      label: "🎯 打开竞品雷达与 3× 异常爆款拆解",
      sub: "扫描竞品高赞异常值并一键拆解情绪曲线与标题公式",
      keywords: "competitor radar outlier deconstruct 竞品 爆款 拆解",
      badge: "Action",
      run: () => nav("intelligence", { tab: "competitors" }),
    },
    {
      id: "act-roi-dashboard",
      group: "快捷操作",
      label: "💰 打开变现归因短链与 ROI 看板",
      sub: "创建 /r/ 追踪短链、录入成交线索并查看投入产出比",
      keywords: "roi commerce link revenue lead 变现 归因 短链 营收",
      badge: "Action",
      run: () => nav("intelligence", { tab: "roi" }),
    },
    {
      id: "act-refresh",
      group: "快捷操作",
      label: "🔄 刷新当前视图数据",
      sub: "重新拉取当前页面的最新后端状态",
      keywords: "refresh reload 刷新 重载",
      badge: "Action",
      run: () => {
        document.getElementById("btnRefreshView")?.click();
      },
    },
  ];
}

function ensureDom() {
  if (_backdropEl && document.body.contains(_backdropEl)) return _backdropEl;
  const el = document.createElement("div");
  el.id = "cmdkBackdrop";
  el.className = "cmdk-backdrop hidden";
  el.innerHTML = `
    <div class="cmdk-dialog" role="dialog" aria-modal="true" aria-label="全局命令面板">
      <div class="cmdk-input-wrap">
        <span style="font-size:15px;color:var(--ink-muted);">⌘</span>
        <input id="cmdkSearchInput" class="cmdk-input" type="text" placeholder="输入视图、主题或操作指令（如：日历、合规、暗房、SSE）..." autocomplete="off" />
        <span class="pill pill-neutral mono" style="font-size:10.5px;">ESC 关闭</span>
      </div>
      <div id="cmdkResultList" class="cmdk-list"></div>
    </div>
  `;
  document.body.appendChild(el);

  el.addEventListener("click", (e) => {
    if (e.target === el) closeCommandPalette();
  });

  const input = el.querySelector("#cmdkSearchInput");
  input.addEventListener("input", () => {
    _activeIndex = 0;
    renderList(input.value);
  });

  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (_filteredItems.length) {
        _activeIndex = (_activeIndex + 1) % _filteredItems.length;
        syncActiveHighlight();
      }
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (_filteredItems.length) {
        _activeIndex = (_activeIndex - 1 + _filteredItems.length) % _filteredItems.length;
        syncActiveHighlight();
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = _filteredItems[_activeIndex];
      if (target) executeAction(target);
    } else if (e.key === "Escape") {
      e.preventDefault();
      closeCommandPalette();
    }
  });

  _backdropEl = el;
  return el;
}

function renderList(query = "") {
  const listEl = _backdropEl?.querySelector("#cmdkResultList");
  if (!listEl) return;

  const q = query.trim().toLowerCase();
  const all = buildActions();
  _filteredItems = q
    ? all.filter((item) => {
        const hay = `${item.label} ${item.sub} ${item.keywords} ${item.group}`.toLowerCase();
        return q.split(/\s+/).every((tok) => hay.includes(tok));
      })
    : all;

  if (!_filteredItems.length) {
    listEl.innerHTML = `<div class="empty-box" style="margin:8px;padding:24px;">未找到匹配「${escapeHtml(query)}」的命令</div>`;
    return;
  }

  if (_activeIndex >= _filteredItems.length) _activeIndex = 0;

  let lastGroup = "";
  const html = _filteredItems
    .map((item, idx) => {
      let groupHtml = "";
      if (item.group !== lastGroup) {
        lastGroup = item.group;
        groupHtml = `<div class="cmdk-group-title">${escapeHtml(item.group)}</div>`;
      }
      return `
        ${groupHtml}
        <div class="cmdk-item ${idx === _activeIndex ? "active" : ""}" data-cmd-idx="${idx}">
          <div>
            <div style="font-weight:600;">${escapeHtml(item.label)}</div>
            <div class="cmdk-item-sub">${escapeHtml(item.sub)}</div>
          </div>
          <span class="pill pill-neutral mono" style="font-size:10.5px;">${escapeHtml(item.badge || "")}</span>
        </div>
      `;
    })
    .join("");

  listEl.innerHTML = html;

  listEl.querySelectorAll(".cmdk-item").forEach((row) => {
    row.addEventListener("mouseenter", () => {
      _activeIndex = Number(row.dataset.cmdIdx);
      syncActiveHighlight(false);
    });
    row.addEventListener("click", () => {
      const idx = Number(row.dataset.cmdIdx);
      const target = _filteredItems[idx];
      if (target) executeAction(target);
    });
  });
}

function syncActiveHighlight(scrollIntoView = true) {
  const listEl = _backdropEl?.querySelector("#cmdkResultList");
  if (!listEl) return;
  const rows = listEl.querySelectorAll(".cmdk-item");
  rows.forEach((row) => {
    const isAct = Number(row.dataset.cmdIdx) === _activeIndex;
    row.classList.toggle("active", isAct);
    if (isAct && scrollIntoView) {
      row.scrollIntoView({ block: "nearest" });
    }
  });
}

function executeAction(item) {
  closeCommandPalette();
  try {
    item.run();
  } catch (err) {
    console.error("Command palette action error:", err);
  }
}

export function closeCommandPalette() {
  if (!_backdropEl) return;
  _backdropEl.classList.add("hidden");
  _isOpen = false;
}

export function openCommandPalette() {
  const el = ensureDom();
  el.classList.remove("hidden");
  _isOpen = true;
  _activeIndex = 0;
  const input = el.querySelector("#cmdkSearchInput");
  if (input) {
    input.value = "";
    renderList("");
    requestAnimationFrame(() => input.focus());
  }
}

export function initCommandPalette({ navigateTo, setTheme, openQuickProduce } = {}) {
  _handlers = {
    navigateTo: navigateTo || _handlers.navigateTo,
    setTheme: setTheme || _handlers.setTheme,
    openQuickProduce: openQuickProduce || _handlers.openQuickProduce,
  };

  if (_initialized) return;
  _initialized = true;
  ensureDom();

  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && String(e.key).toLowerCase() === "k") {
      e.preventDefault();
      if (_isOpen) closeCommandPalette();
      else openCommandPalette();
    } else if (e.key === "Escape" && _isOpen) {
      e.preventDefault();
      closeCommandPalette();
    }
  });
}
