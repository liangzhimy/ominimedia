/**
 * OmniMedia Studio v4.0 — Delight Center
 * Notification Center Drawer, Keyboard Shortcuts Cheatsheet Modal,
 * and 60-Second Quick-Start Creator Launchpad.
 */
import { closeModal, escapeHtml, eventSocket, openModal } from "../api.js";

const MAX_NOTIFICATIONS = 40;

const CATEGORY_META = {
  campaign: { label: "创意战役", pillClass: "pill-warm", dot: "#F97316" },
  viral: { label: "爆款雷达", pillClass: "pill-blue", dot: "#3B82F6" },
  publish: { label: "发布队列", pillClass: "pill-green", dot: "#10B981" },
  risk: { label: "风控告警", pillClass: "pill-red", dot: "#EF4444" },
  quality: { label: "质量自愈", pillClass: "pill-green", dot: "#14B8A6" },
  schedule: { label: "黄金排期", pillClass: "pill-amber", dot: "#F59E0B" },
  system: { label: "系统动态", pillClass: "pill-neutral", dot: "#8B5CF6" },
};

let _initialized = false;
let _navigateTo = null;
let _drawerOpen = false;
let _unreadCount = 0;
let _drawerBackdrop = null;
let _drawerPanel = null;
let _notifSeq = 0;

/** @type {Array<{id: string, title: string, body: string, category: string, actionView: string, actionParams?: object, timestamp: string, read: boolean}>} */
const _notifications = [];

function formatTime(isoOrDate) {
  const d = isoOrDate instanceof Date ? isoOrDate : new Date(isoOrDate || Date.now());
  if (Number.isNaN(d.getTime())) return "刚刚";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return `${hh}:${mm}:${ss}`;
}

function isTypingTarget(target) {
  if (!target) return false;
  const tag = String(target.tagName || "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  return Boolean(target.isContentEditable);
}

function syncBellBadge() {
  const bell = document.getElementById("v4NotifBell");
  if (!bell) return;
  let badge = bell.querySelector(".v4-notif-badge");
  if (_unreadCount > 0) {
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "nav-badge v4-notif-badge";
      badge.style.cssText =
        "margin-left:4px;min-width:18px;height:18px;padding:0 5px;border-radius:999px;font-size:10.5px;font-weight:800;display:inline-flex;align-items:center;justify-content:center;background:#F43F5E;color:#fff;";
      bell.appendChild(badge);
    }
    badge.textContent = _unreadCount > 99 ? "99+" : String(_unreadCount);
  } else if (badge) {
    badge.remove();
  }
}

function ensureDrawerDom() {
  if (_drawerBackdrop && document.body.contains(_drawerBackdrop)) {
    return { backdrop: _drawerBackdrop, panel: _drawerPanel };
  }

  const backdrop = document.createElement("div");
  backdrop.id = "v4NotifBackdrop";
  backdrop.className = "hidden";
  backdrop.style.cssText =
    "position:fixed;inset:0;background:rgba(15,23,42,0.34);backdrop-filter:blur(4px);z-index:260;display:flex;justify-content:flex-end;transition:opacity 0.2s ease;";

  const panel = document.createElement("aside");
  panel.id = "v4NotifDrawer";
  panel.className = "notif-drawer";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "实时通知中心");
  panel.style.cssText =
    "width:min(420px,92vw);height:100vh;background:var(--bg-card);border-left:1px solid var(--border);box-shadow:-12px 0 36px rgba(15,23,42,0.16);display:flex;flex-direction:column;transform:translateX(100%);transition:transform 0.24s cubic-bezier(0.16,1,0.3,1);";

  panel.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;padding:18px 20px;border-bottom:1px solid var(--border);">
      <div>
        <div style="font-family:var(--font-serif);font-size:17px;font-weight:800;color:var(--ink-primary);">🔔 实时通知中心</div>
        <div class="muted" style="font-size:12px;margin-top:2px;">WebSocket 实时事件流 · 战役与质检回执</div>
      </div>
      <div class="btn-row">
        <button type="button" class="btn btn-ghost btn-sm" id="v4NotifClearAll">清空</button>
        <button type="button" class="btn btn-secondary btn-sm" id="v4NotifCloseBtn">✕</button>
      </div>
    </div>
    <div id="v4NotifList" style="flex:1;overflow-y:auto;padding:14px 16px;display:flex;flex-direction:column;gap:10px;"></div>
    <div style="padding:12px 16px;border-top:1px solid var(--border);background:var(--bg-subtle);display:flex;justify-content:space-between;align-items:center;">
      <span class="muted" style="font-size:11.5px;">按 <kbd style="padding:1px 5px;border-radius:4px;border:1px solid var(--border-strong);background:var(--bg-card);font-family:var(--font-mono);">N</kbd> 快速开关抽屉</span>
      <button type="button" class="btn btn-ghost btn-sm" id="v4NotifOpenShortcuts">⌨ 快捷键速查</button>
    </div>
  `;

  backdrop.appendChild(panel);
  document.body.appendChild(backdrop);

  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) closeNotificationDrawer();
  });
  panel.querySelector("#v4NotifCloseBtn")?.addEventListener("click", closeNotificationDrawer);
  panel.querySelector("#v4NotifClearAll")?.addEventListener("click", () => {
    _notifications.length = 0;
    _unreadCount = 0;
    syncBellBadge();
    renderDrawerList();
  });
  panel.querySelector("#v4NotifOpenShortcuts")?.addEventListener("click", () => {
    closeNotificationDrawer();
    openShortcutsModal();
  });

  _drawerBackdrop = backdrop;
  _drawerPanel = panel;
  return { backdrop, panel };
}

function renderDrawerList() {
  if (!_drawerPanel) return;
  const listEl = _drawerPanel.querySelector("#v4NotifList");
  if (!listEl) return;

  if (!_notifications.length) {
    listEl.innerHTML = `
      <div class="empty-box" style="margin-top:24px;padding:32px 18px;">
        <div style="font-size:28px;margin-bottom:8px;">✨</div>
        <div style="font-weight:700;color:var(--ink-primary);">此刻风平浪静</div>
        <div class="muted" style="margin-top:4px;">战役启动、爆款评分、排期自动填充与执行节点动态将实时汇聚于此。</div>
      </div>
    `;
    return;
  }

  listEl.innerHTML = _notifications
    .map((item) => {
      const meta = CATEGORY_META[item.category] || CATEGORY_META.system;
      return `
        <div class="v4-notif-card" data-notif-id="${escapeHtml(item.id)}"
             style="padding:12px 14px;border-radius:12px;border:1px solid var(--border);background:${item.read ? "var(--bg-subtle)" : "var(--bg-card)"};border-left:3.5px solid ${meta.dot};box-shadow:var(--shadow-sm);">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
            <span class="pill ${meta.pillClass}" style="font-size:10.5px;padding:2px 8px;">${escapeHtml(meta.label)}</span>
            <span class="mono muted" style="font-size:11px;">${escapeHtml(item.timestamp)}</span>
          </div>
          <div style="font-weight:700;font-size:13.5px;color:var(--ink-primary);line-height:1.4;">${escapeHtml(item.title)}</div>
          ${
            item.body
              ? `<div style="font-size:12.5px;color:var(--ink-secondary);margin-top:4px;line-height:1.5;">${escapeHtml(item.body)}</div>`
              : ""
          }
          ${
            item.actionView
              ? `<div style="margin-top:9px;display:flex;justify-content:flex-end;">
                  <button type="button" class="btn btn-secondary btn-sm v4-notif-jump-btn"
                          data-view="${escapeHtml(item.actionView)}"
                          data-notif-id="${escapeHtml(item.id)}">立即查看 →</button>
                 </div>`
              : ""
          }
        </div>
      `;
    })
    .join("");

  listEl.querySelectorAll(".v4-notif-jump-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetView = btn.dataset.view;
      const found = _notifications.find((n) => n.id === btn.dataset.notifId);
      closeNotificationDrawer();
      if (targetView && typeof _navigateTo === "function") {
        _navigateTo(targetView, found?.actionParams || {});
      }
    });
  });
}

export function closeNotificationDrawer() {
  if (!_drawerBackdrop || !_drawerPanel) return;
  _drawerOpen = false;
  _drawerPanel.style.transform = "translateX(100%)";
  setTimeout(() => {
    if (!_drawerOpen && _drawerBackdrop) {
      _drawerBackdrop.classList.add("hidden");
    }
  }, 220);
}

/**
 * Opens the right-hand slide-in Notification Center Drawer.
 */
export function openNotificationDrawer() {
  const { backdrop, panel } = ensureDrawerDom();
  _notifications.forEach((n) => {
    n.read = true;
  });
  _unreadCount = 0;
  syncBellBadge();
  renderDrawerList();

  backdrop.classList.remove("hidden");
  _drawerOpen = true;
  requestAnimationFrame(() => {
    panel.style.transform = "translateX(0)";
  });
}

/**
 * Push a live notification into the Notification Center.
 *
 * @param {{ title: string, body?: string, category?: string, actionView?: string, actionParams?: object }} payload
 */
export function pushNotification({
  title = "系统通知",
  body = "",
  category = "system",
  actionView = "",
  actionParams = {},
} = {}) {
  _notifSeq += 1;
  const item = {
    id: `notif_${Date.now()}_${_notifSeq}`,
    title: String(title || "系统通知"),
    body: String(body || ""),
    category: CATEGORY_META[category] ? category : "system",
    actionView: String(actionView || ""),
    actionParams: actionParams && typeof actionParams === "object" ? actionParams : {},
    timestamp: formatTime(new Date()),
    read: _drawerOpen,
  };

  _notifications.unshift(item);
  if (_notifications.length > MAX_NOTIFICATIONS) {
    _notifications.length = MAX_NOTIFICATIONS;
  }

  if (!_drawerOpen) {
    _unreadCount += 1;
    syncBellBadge();
  } else {
    renderDrawerList();
  }
  return item;
}

/**
 * Opens the Keyboard Shortcuts Cheatsheet modal.
 */
export function openShortcutsModal() {
  const shortcuts = [
    {
      keys: "⌘K / Ctrl+K",
      title: "全局命令面板",
      desc: "极速搜索全部 11 大工作台视图、4 款主题与高频快捷指令",
      accent: "#6366F1",
    },
    {
      keys: "1 .. 9",
      title: "快捷视图直达",
      desc: "使用 Alt+1..9（或在非输入状态按 1..9）秒速切换核心工作区",
      accent: "#2563EB",
    },
    {
      keys: "Shift + T",
      title: "循环切换焕彩主题",
      desc: "在「晨曦彩绘 / 蔚蓝海岸 / 丝绒星夜 / 暖白编辑」间无缝流转",
      accent: "#F97316",
    },
    {
      keys: "N",
      title: "实时通知中心抽屉",
      desc: "呼出或收起右侧事件流、风控预警与战役执行回执",
      accent: "#10B981",
    },
    {
      keys: "?",
      title: "键盘快捷键速查表",
      desc: "随时唤起本快捷键帮助面板，提升 MCN 团队编辑效率",
      accent: "#EC4899",
    },
    {
      keys: "Esc",
      title: "关闭浮层 / 弹窗",
      desc: "一键关闭当前模态弹窗、通知抽屉或命令面板",
      accent: "#64748B",
    },
  ];

  openModal(
    "⌨ 键盘快捷键速查表 · OmniMedia Studio v4.0",
    `
      <p class="muted" style="margin:0 0 14px;">在任意非文本输入焦点区域按下对应快捷键，即可实现全键盘流式创作体验。</p>
      <div class="shortcuts-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px;">
        ${shortcuts
          .map(
            (s) => `
          <div style="padding:13px 14px;border-radius:12px;border:1px solid var(--border);background:var(--bg-subtle);display:flex;flex-direction:column;gap:6px;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <strong style="font-size:13.5px;color:var(--ink-primary);">${escapeHtml(s.title)}</strong>
              <kbd style="padding:3px 8px;border-radius:7px;font-family:var(--font-mono);font-size:11.5px;font-weight:700;background:var(--bg-card);border:1px solid var(--border-strong);color:${s.accent};box-shadow:0 1px 0 var(--border-strong);">${escapeHtml(s.keys)}</kbd>
            </div>
            <div style="font-size:12px;color:var(--ink-secondary);line-height:1.45;">${escapeHtml(s.desc)}</div>
          </div>`
          )
          .join("")}
      </div>
      <div class="btn-row" style="margin-top:16px;justify-content:flex-end;">
        <button type="button" class="btn btn-primary btn-sm" id="v4ShortcutsDoneBtn">知道了</button>
      </div>
    `
  );

  document.getElementById("v4ShortcutsDoneBtn")?.addEventListener("click", closeModal);
}

/**
 * Renders the 60-Second Quick-Start Creator Launchpad (.quickstart-strip) as an interactive DOM element.
 *
 * @param {{ kpis?: object, navigateTo?: Function }} [options]
 * @returns {HTMLElement}
 */
export function renderQuickStartBanner({ kpis = {}, navigateTo = null } = {}) {
  const nav = typeof navigateTo === "function" ? navigateTo : _navigateTo;
  const k = kpis || {};

  const steps = [
    {
      num: 1,
      title: "热点聚类",
      desc: "聚合国内外前沿热点，生成 72h 语义事件簇",
      done: Number(k.clusters || 0) > 0,
      cta: "前往信源池",
      view: "sources",
      params: {},
      accent: "#F97316",
      softBg: "rgba(249, 115, 22, 0.12)",
    },
    {
      num: 2,
      title: "一键创意战役",
      desc: "选用爆款模板，全自动生成多平台图文与短视频",
      done: Number(k.masters || 0) > 0,
      cta: "启动战役",
      view: "studio_hub",
      params: { tab: "campaigns" },
      accent: "#8B5CF6",
      softBg: "rgba(139, 92, 246, 0.12)",
    },
    {
      num: 3,
      title: "爆款雷达调优",
      desc: "6 轴 SVG 诊断评分 + AI 5 组高转化钩子替换",
      done: Number(k.variants || 0) > 0,
      cta: "打开实验室",
      view: "studio_hub",
      params: { tab: "viral_lab" },
      accent: "#2563EB",
      softBg: "rgba(37, 99, 235, 0.12)",
    },
    {
      num: 4,
      title: "AI 黄金排期",
      desc: "按各平台流量波峰自动填满 14 天防碰撞日历",
      done: Number(k.published_jobs || 0) > 0,
      cta: "一键排期",
      view: "calendar",
      params: {},
      accent: "#10B981",
      softBg: "rgba(16, 185, 129, 0.12)",
    },
  ];

  const completedCount = steps.filter((s) => s.done).length;
  const progressPct = Math.round((completedCount / steps.length) * 100);

  const wrapper = document.createElement("section");
  wrapper.className = "quickstart-strip v4-stage-enter";
  wrapper.dataset.v4Block = "quickstart-strip";
  wrapper.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px;">
      <div>
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="pill pill-warm" style="font-size:11px;">⚡ 60 秒创作者极速起飞</span>
          <strong style="font-size:14.5px;color:var(--ink-primary);">四步打通全自动 AI MCN 内容增长闭环</strong>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;">
        <div style="width:120px;height:7px;border-radius:999px;background:var(--border);overflow:hidden;">
          <div style="height:100%;width:${progressPct}%;background:linear-gradient(90deg,#F97316,#8B5CF6,#10B981);border-radius:999px;transition:width 0.35s ease;"></div>
        </div>
        <span class="mono" style="font-size:12px;font-weight:700;color:var(--ink-secondary);">${completedCount}/${steps.length} 已完成</span>
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:12px;">
      ${steps
        .map(
          (st, idx) => `
        <div style="padding:13px 14px;border-radius:12px;border:1px solid ${st.done ? st.accent : "var(--border)"};background:var(--bg-card);display:flex;flex-direction:column;justify-content:space-between;gap:10px;position:relative;">
          <div>
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
              <span style="width:24px;height:24px;border-radius:8px;display:inline-flex;align-items:center;justify-content:center;font-weight:800;font-size:12px;background:${st.done ? st.accent : st.softBg};color:${st.done ? "#fff" : st.accent};">
                ${st.done ? "✓" : st.num}
              </span>
              <span class="pill ${st.done ? "pill-green" : "pill-neutral"}" style="font-size:10.5px;padding:2px 8px;">${st.done ? "已点亮" : `Step ${st.num}`}</span>
            </div>
            <div style="font-weight:800;font-size:14px;color:var(--ink-primary);">${escapeHtml(st.title)}</div>
            <div style="font-size:12px;color:var(--ink-secondary);margin-top:3px;line-height:1.45;">${escapeHtml(st.desc)}</div>
          </div>
          <button type="button" class="btn ${st.done ? "btn-secondary" : "btn-primary"} btn-sm v4-qs-action-btn" data-step-idx="${idx}" style="width:100%;">
            ${escapeHtml(st.cta)} →
          </button>
        </div>`
        )
        .join("")}
    </div>
  `;

  wrapper.querySelectorAll(".v4-qs-action-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const step = steps[Number(btn.dataset.stepIdx)];
      if (step && typeof nav === "function") {
        nav(step.view, step.params);
      }
    });
  });

  return wrapper;
}

/**
 * Initializes Delight Center: subscribes to WebSocket events and binds global Delight shortcuts.
 */
export function initDelightCenter({ navigateTo } = {}) {
  if (typeof navigateTo === "function") {
    _navigateTo = navigateTo;
  }
  if (_initialized) {
    syncBellBadge();
    return;
  }
  _initialized = true;

  // Seed initial readiness notification
  if (!_notifications.length) {
    pushNotification({
      title: "Prism Atelier v4.0 工作台已就绪",
      body: "已启用 4 款焕彩主题、创意工坊一键战役、6 轴爆款雷达与工程自愈体检中心。",
      category: "system",
      actionView: "studio_hub",
      actionParams: { tab: "campaigns" },
    });
  }

  // Subscribe to WebSocket console event bus
  try {
    eventSocket.onEvent((msg) => {
      if (!msg || typeof msg !== "object") return;
      const ev = String(msg.event || "");
      const payload = msg.payload || {};
      if (ev === "alert.triggered") {
        pushNotification({
          title: `风控/系统告警：${payload.title || "检测到异常"}`,
          body: payload.message || payload.detail || "请前往执行集群或发布状态机查看详情。",
          category: "risk",
          actionView: "executors",
        });
      } else if (ev === "executor.online" || ev === "executor.offline") {
        pushNotification({
          title: `执行节点${ev === "executor.online" ? "已上线" : "已离线"}`,
          body: `节点 ${payload.name || payload.executor_id || "未知"} 状态已更新。`,
          category: ev === "executor.online" ? "quality" : "risk",
          actionView: "executors",
        });
      } else if (ev === "publish.completed") {
        pushNotification({
          title: `内容发布成功 · ${payload.platform || "多平台"}`,
          body: `执行引擎 ${payload.driver || "auto"} 已完成内容派发并进入数据回流追踪。`,
          category: "publish",
          actionView: "publish",
        });
      } else if (ev === "campaign.launched" || ev === "campaign.completed") {
        pushNotification({
          title: `创意战役完成：${payload.name || "v4 Campaign"}`,
          body: `已生成 ${payload.variants_count ?? "多组"} 个平台变体素材。`,
          category: "campaign",
          actionView: "studio_hub",
          actionParams: { tab: "campaigns" },
        });
      }
    });
  } catch {}

  // Global keyboard shortcuts for Delight Center (?, N, Esc)
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (_drawerOpen) {
        closeNotificationDrawer();
      }
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (isTypingTarget(e.target)) return;

    if (e.key === "?" || (e.shiftKey && e.key === "/")) {
      e.preventDefault();
      openShortcutsModal();
    } else if (e.key.toLowerCase() === "n" && !e.shiftKey) {
      e.preventDefault();
      if (_drawerOpen) closeNotificationDrawer();
      else openNotificationDrawer();
    }
  });

  syncBellBadge();
}
