/**
 * OmniMedia Studio v4.0 — Prism Atelier Shell & Non-Invasive Flagship View Enhancer.
 * Upgrades brand crest, sidebar bespoke SVG icons + live badges, 4 vibrant themes,
 * bilingual ZH/EN toggle, Notification Bell, Shortcuts button, global hotkeys, and
 * guarded MutationObserver enhancements for Overview, Factory & Calendar.
 */
import { api, escapeHtml, openModal, toast } from "./api.js";
import { renderIcon, renderPlatformBadge, PLATFORM_META } from "./components/icons.js";
import { getLang, setLang, t, applyDomTranslations } from "./components/i18n.js";
import { renderScoreRing } from "./components/radar_chart.js";
import {
  initDelightCenter,
  openNotificationDrawer,
  openShortcutsModal,
  pushNotification,
  renderQuickStartBanner,
} from "./components/delight_center.js";

const V4_THEME_KEY = "omni_v4_theme";
const THEMES = [
  { key: "prism", label: "晨曦彩绘", short: "晨曦", desc: "Prism Atelier 默认焕彩主题" },
  { key: "ocean", label: "蔚蓝海岸", short: "蔚蓝", desc: "Ocean Coastal 通透海蓝主题" },
  { key: "midnight", label: "丝绒星夜", short: "星夜", desc: "Midnight Velvet 深邃暗夜主题" },
  { key: "editorial", label: "暖白编辑", short: "暖白", desc: "Warm Editorial 经典纸感主题" },
];
const VALID_THEME_KEYS = new Set(THEMES.map((item) => item.key));

let _initialized = false;
let _ctx = { navigateTo: null, refreshGlobalHeader: null };
let _currentTheme = "prism";
let _lastBadgeFetchAt = 0;

function safeIcon(name, fallback = "") {
  try {
    if (typeof renderIcon === "function") {
      const svg = renderIcon(name);
      if (svg) return svg;
    }
  } catch {}
  return fallback;
}

function isTypingTarget(target) {
  if (!target) return false;
  const tag = String(target.tagName || "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  return Boolean(target.isContentEditable);
}

/* ============================================================================
 * 1. Theme Engine (4 Vibrant Themes, Prism default)
 * ========================================================================== */
function applyV4Theme(themeKey, { silent = false } = {}) {
  const safe = VALID_THEME_KEYS.has(themeKey) ? themeKey : "prism";
  _currentTheme = safe;
  document.documentElement.dataset.theme = safe;
  try {
    localStorage.setItem(V4_THEME_KEY, safe);
  } catch {}

  document.querySelectorAll("#v4ThemeSwitcher .theme-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.themeKey === safe);
  });

  if (!silent) {
    const meta = THEMES.find((item) => item.key === safe);
    toast(`已切换至「${meta?.label || safe}」主题`);
  }
}

function cycleV4Theme() {
  const idx = THEMES.findIndex((item) => item.key === _currentTheme);
  const next = THEMES[(idx + 1) % THEMES.length];
  applyV4Theme(next.key);
}

/* ============================================================================
 * 2. Brand Block Upgrade (.prism-app-icon + v4.0 · Prism Atelier)
 * ========================================================================== */
function upgradeBrandBlock() {
  const mark = document.querySelector(".brand-block .brand-mark");
  if (mark && mark.dataset.v4Enhanced !== "1") {
    mark.dataset.v4Enhanced = "1";
    mark.classList.add("prism-app-icon");
    mark.style.background = "transparent";
    mark.style.padding = "0";
    mark.style.overflow = "hidden";
    mark.innerHTML = `<img src="/assets/omnimedia_prism_icon.png" alt="OmniMedia Studio" style="width:100%;height:100%;object-fit:cover;display:block;border-radius:inherit;" />`;
  }

  const sub = document.querySelector(".brand-block .brand-sub");
  if (sub && sub.dataset.v4Enhanced !== "1") {
    sub.dataset.v4Enhanced = "1";
    sub.textContent = "v4.0 · Prism Atelier";
  }

  if (document.title && document.title.includes("v3.0")) {
    document.title = document.title.replace("v3.0", "v4.0 · Prism Atelier");
  }
}

/* ============================================================================
 * 3. Sidebar Navigation Upgrade (Bespoke SVG Icons + Live Count Badges)
 * ========================================================================== */
function upgradeSidebarNav() {
  const navItems = document.querySelectorAll("#mainNav .nav-item");
  navItems.forEach((btn) => {
    if (btn.dataset.v4Enhanced === "1") return;
    btn.dataset.v4Enhanced = "1";

    const viewKey = btn.dataset.view || "overview";
    const dot = btn.querySelector(".nav-dot");
    const iconWrap = document.createElement("span");
    iconWrap.className = "nav-icon";
    iconWrap.setAttribute("aria-hidden", "true");
    iconWrap.innerHTML = safeIcon(viewKey, "✦");

    if (dot) {
      dot.replaceWith(iconWrap);
    } else {
      btn.prepend(iconWrap);
    }

    if (!btn.querySelector(".nav-badge")) {
      const badge = document.createElement("span");
      badge.className = "nav-badge hidden";
      badge.dataset.badgeFor = viewKey;
      badge.style.marginLeft = "auto";
      btn.appendChild(badge);
    }
  });
}

async function refreshNavBadges(force = false) {
  const now = Date.now();
  if (!force && now - _lastBadgeFetchAt < 6000) return;
  _lastBadgeFetchAt = now;

  try {
    const ov = await api("/api/publish/overview");
    const k = ov?.kpis || {};
    const counts = {
      sources: k.clusters,
      factory: k.variants,
      accounts: k.accounts,
      executors: k.online_executors,
      publish: k.published_jobs,
      studio_hub: "v4",
    };

    Object.entries(counts).forEach(([viewKey, val]) => {
      const badge = document.querySelector(`#mainNav .nav-badge[data-badge-for="${viewKey}"]`);
      if (!badge) return;
      if (val === undefined || val === null || val === 0 || val === "") {
        badge.classList.add("hidden");
        badge.textContent = "";
      } else {
        badge.classList.remove("hidden");
        badge.textContent = String(val);
      }
    });
  } catch {}
}

/* ============================================================================
 * 4. Topbar Controls Upgrade (4 Themes, ZH/EN Toggle, Notif Bell, Shortcuts)
 * ========================================================================== */
function upgradeTopbarControls() {
  const actions = document.querySelector(".topbar-actions");
  if (!actions) return;

  // 4a. Upgrade #v3ThemeSwitcher or create #v4ThemeSwitcher
  let switcher = document.getElementById("v4ThemeSwitcher") || document.getElementById("v3ThemeSwitcher");
  if (!switcher) {
    switcher = document.createElement("div");
    switcher.className = "theme-switcher";
    actions.prepend(switcher);
  }
  switcher.id = "v4ThemeSwitcher";
  switcher.setAttribute("role", "group");
  switcher.setAttribute("aria-label", "Prism Atelier 主题切换");
  if (switcher.dataset.v4Enhanced !== "1") {
    switcher.dataset.v4Enhanced = "1";
    switcher.innerHTML = THEMES.map(
      (item) => `
      <button type="button" class="theme-btn" data-theme-key="${escapeHtml(item.key)}" title="${escapeHtml(item.desc)}">
        ${escapeHtml(item.label)}
      </button>`
    ).join("");
    switcher.querySelectorAll(".theme-btn").forEach((btn) => {
      btn.addEventListener("click", () => applyV4Theme(btn.dataset.themeKey));
    });
  }

  // 4b. Bilingual ZH / EN Toggle (#v4LangToggle)
  if (!document.getElementById("v4LangToggle")) {
    const langBtn = document.createElement("button");
    langBtn.type = "button";
    langBtn.id = "v4LangToggle";
    langBtn.className = "lang-toggle-btn btn btn-secondary btn-sm";
    langBtn.title = "切换界面语言 (中文 / English)";
    const syncLangBtn = () => {
      let cur = "zh";
      try {
        cur = typeof getLang === "function" ? getLang() : "zh";
      } catch {}
      langBtn.textContent = cur === "en" ? "EN / 中" : "中 / EN";
    };
    syncLangBtn();
    langBtn.addEventListener("click", () => {
      let cur = "zh";
      try {
        cur = typeof getLang === "function" ? getLang() : "zh";
      } catch {}
      const next = cur === "en" ? "zh" : "en";
      try {
        if (typeof setLang === "function") setLang(next);
        if (typeof applyDomTranslations === "function") applyDomTranslations();
      } catch {}
      syncLangBtn();
      toast(next === "en" ? "Switched UI language to English" : "已切换界面语言为简体中文");
    });
    switcher.insertAdjacentElement("afterend", langBtn);
  }

  // 4c. Notification Bell (#v4NotifBell)
  if (!document.getElementById("v4NotifBell")) {
    const bellBtn = document.createElement("button");
    bellBtn.type = "button";
    bellBtn.id = "v4NotifBell";
    bellBtn.className = "btn btn-secondary btn-sm";
    bellBtn.title = "实时通知中心 (快捷键 N)";
    bellBtn.innerHTML = `<span class="nav-icon" style="display:inline-flex;align-items:center;">${safeIcon("bell", "🔔")}</span><span>通知</span>`;
    bellBtn.addEventListener("click", () => openNotificationDrawer());
    const langBtn = document.getElementById("v4LangToggle");
    if (langBtn) langBtn.insertAdjacentElement("afterend", bellBtn);
    else actions.appendChild(bellBtn);
  }

  // 4d. Shortcuts Button (#v4ShortcutsBtn)
  if (!document.getElementById("v4ShortcutsBtn")) {
    const scBtn = document.createElement("button");
    scBtn.type = "button";
    scBtn.id = "v4ShortcutsBtn";
    scBtn.className = "btn btn-ghost btn-sm";
    scBtn.title = "键盘快捷键速查表 (快捷键 ?)";
    scBtn.innerHTML = `<kbd style="font-family:var(--font-mono);font-size:11px;padding:1px 5px;border-radius:4px;border:1px solid var(--border-strong);background:var(--bg-card);">?</kbd>`;
    scBtn.addEventListener("click", () => openShortcutsModal());
    const bellBtn = document.getElementById("v4NotifBell");
    if (bellBtn) bellBtn.insertAdjacentElement("afterend", scBtn);
    else actions.appendChild(scBtn);
  }

  const savedTheme = (() => {
    try {
      return localStorage.getItem(V4_THEME_KEY) || "prism";
    } catch {
      return "prism";
    }
  })();
  applyV4Theme(savedTheme, { silent: true });
}

/* ============================================================================
 * 5. View Enhancer A: Overview Editorial Prism Hero Banner + 60s Quick-Start
 * ========================================================================== */
async function enhanceOverviewV4(container) {
  if (!container.querySelector("#ovGoSources")) return;
  if (container.querySelector('[data-v4-block="prism-hero"]')) return;

  const hero = document.createElement("section");
  hero.className = "prism-hero-banner v4-stage-enter";
  hero.dataset.v4Block = "prism-hero";
  hero.dataset.v4Enhanced = "1";
  hero.style.marginBottom = "16px";
  hero.innerHTML = `
    <div style="position:relative;overflow:hidden;border-radius:inherit;">
      <img src="/assets/prism_atelier_banner.jpg" alt="" aria-hidden="true"
           style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:0.22;pointer-events:none;" />
      <div style="position:relative;z-index:2;display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap;">
        <div style="display:flex;align-items:flex-start;gap:16px;flex:1;min-width:280px;">
          <div class="prism-app-icon" style="width:62px;height:62px;border-radius:16px;overflow:hidden;flex-shrink:0;box-shadow:0 10px 24px rgba(15,23,42,0.18);">
            <img src="/assets/omnimedia_prism_icon.png" alt="OmniMedia Prism" style="width:100%;height:100%;object-fit:cover;display:block;" />
          </div>
          <div>
            <div class="btn-row" style="margin-bottom:6px;">
              <span class="pill pill-warm">✨ OmniMedia Studio v4.0 · Prism Atelier</span>
              <span class="pill pill-blue">旗舰创意工坊已激活</span>
            </div>
            <h2 style="margin:0;font-family:var(--font-serif);font-size:22px;font-weight:800;line-height:1.28;color:var(--ink-primary);">
              从全球热点到全平台爆款交付，一气呵成
            </h2>
            <p style="margin:6px 0 14px;font-size:13px;color:var(--ink-secondary);max-width:620px;line-height:1.55;">
              内置 10+ 爆款创意模板、6 轴 SVG 爆款潜力雷达、AI 5 钩子生成器、2x DPR 彩绘视觉引擎与 6 维工程质量自愈中心。
            </p>
            <div class="btn-row">
              <button type="button" class="btn btn-primary" id="v4HeroLaunchCampaign">🚀 一键创意战役</button>
              <button type="button" class="btn btn-secondary" id="v4HeroViralRadar">🧪 爆款评分雷达</button>
              <button type="button" class="btn btn-secondary" id="v4HeroAutoSchedule">✨ AI 自动排期</button>
            </div>
          </div>
        </div>

        <div id="v4HeroQualityRingMount" style="display:flex;flex-direction:column;align-items:center;gap:6px;padding:12px 18px;border-radius:16px;background:color-mix(in srgb, var(--bg-card) 88%, transparent);backdrop-filter:blur(12px);border:1px solid var(--border);box-shadow:var(--shadow-sm);cursor:pointer;" title="点击前往 6 维工程质量体检中心">
          ${renderScoreRing(92, { size: 102, label: "工程健康评分", grade: "A+" })}
        </div>
      </div>
    </div>
  `;

  container.prepend(hero);

  hero.querySelector("#v4HeroLaunchCampaign")?.addEventListener("click", () => {
    _ctx.navigateTo?.("studio_hub", { tab: "campaigns" });
  });
  hero.querySelector("#v4HeroViralRadar")?.addEventListener("click", () => {
    _ctx.navigateTo?.("studio_hub", { tab: "viral_lab" });
  });
  hero.querySelector("#v4HeroAutoSchedule")?.addEventListener("click", () => {
    _ctx.navigateTo?.("calendar");
  });
  hero.querySelector("#v4HeroQualityRingMount")?.addEventListener("click", () => {
    _ctx.navigateTo?.("studio_hub", { tab: "quality" });
  });

  // Fetch live quality diagnostics & KPIs concurrently
  const [diagRes, ovRes] = await Promise.all([
    api("/api/v4/quality/diagnostics").catch(() => null),
    api("/api/publish/overview").catch(() => null),
  ]);

  if (!document.body.contains(hero)) return;

  if (diagRes && typeof diagRes.overall_score !== "undefined") {
    const ringMount = hero.querySelector("#v4HeroQualityRingMount");
    if (ringMount) {
      ringMount.innerHTML = renderScoreRing(diagRes.overall_score, {
        size: 102,
        label: "工程健康评分",
        grade: diagRes.grade || "",
      });
    }
  }

  if (!container.querySelector('[data-v4-block="quickstart-strip"]')) {
    const qsEl = renderQuickStartBanner({
      kpis: ovRes?.kpis || {},
      navigateTo: _ctx.navigateTo,
    });
    qsEl.style.marginBottom = "16px";
    hero.insertAdjacentElement("afterend", qsEl);
  }
}

/* ============================================================================
 * 6. View Enhancer B: Factory Master ZIP + Variant v4 Poster/Radar/ZIP/SRT
 * ========================================================================== */
function enhanceFactoryV4(container) {
  const boxes = Array.from(container.querySelectorAll(".variant-box"));
  if (!boxes.length) return;

  // 6a. Master-level ZIP Export Button next to .ab-eval-btn
  container.querySelectorAll(".ab-eval-btn[data-master]").forEach((abBtn) => {
    if (abBtn.dataset.v4Enhanced === "1") return;
    abBtn.dataset.v4Enhanced = "1";
    const masterId = abBtn.dataset.master;
    if (!masterId) return;

    const parent = abBtn.parentElement;
    if (!parent) return;

    const wrap = document.createElement("div");
    wrap.className = "btn-row";
    parent.insertBefore(wrap, abBtn);
    wrap.appendChild(abBtn);

    const zipLink = document.createElement("a");
    zipLink.className = "btn btn-primary btn-sm";
    zipLink.href = `/api/v4/export/masters/${encodeURIComponent(masterId)}/bundle.zip`;
    zipLink.setAttribute("download", `master_${masterId}.zip`);
    zipLink.style.textDecoration = "none";
    zipLink.textContent = "📦 下载成品 ZIP";
    wrap.appendChild(zipLink);
  });

  // 6b. Variant-level Prism v4 Toolbar
  boxes.forEach((box) => {
    if (box.dataset.v4Enhanced === "1") return;
    box.dataset.v4Enhanced = "1";

    const variantId = box.dataset.variant;
    if (!variantId) return;

    const bar = document.createElement("div");
    bar.className = "v4-variant-bar";
    bar.style.cssText =
      "margin-top:10px;padding-top:10px;border-top:1px dashed var(--border-strong);display:flex;flex-wrap:wrap;align-items:center;gap:8px;";

    bar.innerHTML = `
      <span class="pill pill-blue" style="font-size:10.5px;">✨ v4 Prism</span>
      <select class="v4-poster-layout" style="width:auto;padding:4px 8px;font-size:12px;">
        <option value="prism_poster">彩绘大字报 (prism_poster)</option>
        <option value="scorecard">高光评分卡 (scorecard)</option>
        <option value="quote_card">杂志金句卡 (quote_card)</option>
      </select>
      <select class="v4-poster-theme" style="width:auto;padding:4px 8px;font-size:12px;">
        <option value="coral_sunset">珊瑚日落</option>
        <option value="azure_prism">蔚蓝棱镜</option>
        <option value="emerald_botanical">翡翠植萃</option>
      </select>
      <button type="button" class="btn btn-primary btn-sm v4-render-poster-btn">🎨 v4 彩绘海报/评分卡</button>
      <button type="button" class="btn btn-secondary btn-sm v4-viral-radar-btn">🧪 爆款雷达评分</button>
      <a class="btn btn-secondary btn-sm" href="/api/v4/export/variants/${encodeURIComponent(variantId)}/bundle.zip" download style="text-decoration:none;">📦 导出 ZIP</a>
      <a class="btn btn-ghost btn-sm" href="/api/v4/export/variants/${encodeURIComponent(variantId)}/subtitles.srt" download style="text-decoration:none;">📝 导出 SRT</a>
    `;

    box.appendChild(bar);

    // Render v4 Poster / Scorecard
    bar.querySelector(".v4-render-poster-btn")?.addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      const layout = bar.querySelector(".v4-poster-layout")?.value || "prism_poster";
      const theme = bar.querySelector(".v4-poster-theme")?.value || "coral_sunset";
      const title = box.querySelector(".var-title-input")?.value?.trim() || "OmniMedia Studio v4";
      const body = box.querySelector(".var-body-input")?.value?.trim() || "";
      const quote = body.split(/\n+/).map((l) => l.trim()).find(Boolean)?.slice(0, 90) || title;

      btn.disabled = true;
      btn.textContent = "⏳ 彩绘渲染中...";
      try {
        const res = await api(`/api/v4/visuals/variants/${encodeURIComponent(variantId)}/render-v4`, {
          method: "POST",
          body: {
            layout,
            theme,
            title,
            quote,
            watermark_text: "@OmniMedia Prism",
            anti_dup: true,
          },
        });
        const asset = res?.asset || {};
        const signedUrl = asset.signed_url || res?.signed_url || "";
        toast(`v4 彩绘视觉已渲染 (${layout} · ${theme})！`);
        pushNotification({
          title: `v4 彩绘海报渲染完成 (${layout})`,
          body: `${asset.filename || "poster.png"} (${asset.width || 1080}×${asset.height || 1440})`,
          category: "campaign",
          actionView: "factory",
        });

        if (signedUrl) {
          openModal(
            `🎨 v4 彩绘海报/评分卡 · ${layout} (${theme})`,
            `
              <img src="${escapeHtml(signedUrl)}" alt="${escapeHtml(asset.filename || "v4 poster")}" style="width:100%;border-radius:12px;border:1px solid var(--border);" />
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-top:10px;flex-wrap:wrap;">
                <span class="mono muted">${escapeHtml(asset.filename || "v4_poster.png")} · ${asset.width || 1080}×${asset.height || 1440} · anti_dup=true</span>
                <a class="btn btn-primary btn-sm" href="${escapeHtml(signedUrl)}" download="${escapeHtml(asset.filename || "v4_poster.png")}" style="text-decoration:none;">⬇ 下载高清原图</a>
              </div>
            `
          );
        }
      } catch (err) {
        toast(`v4 彩绘渲染失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
        btn.textContent = "🎨 v4 彩绘海报/评分卡";
      }
    });

    // Jump to Studio Hub Viral Lab preloaded with this variant
    bar.querySelector(".v4-viral-radar-btn")?.addEventListener("click", () => {
      _ctx.navigateTo?.("studio_hub", { tab: "viral_lab", variantId });
    });
  });
}

/* ============================================================================
 * 7. View Enhancer C: Calendar AI Golden-Slot Auto-Fill Button
 * ========================================================================== */
function enhanceCalendarV4(container) {
  const calGrid = container.querySelector("#calGrid");
  if (!calGrid) return;
  if (container.querySelector("#btnV4AutoFillCal")) return;

  const refreshBtn = container.querySelector("#btnCalRefresh");
  const headerBtnRow = refreshBtn?.parentElement || calGrid.closest(".card")?.querySelector(".card-header .btn-row");
  if (!headerBtnRow) return;

  const autoBtn = document.createElement("button");
  autoBtn.type = "button";
  autoBtn.id = "btnV4AutoFillCal";
  autoBtn.className = "btn btn-primary btn-sm";
  autoBtn.dataset.v4Enhanced = "1";
  autoBtn.textContent = "✨ AI 黄金时段一键排期";

  autoBtn.addEventListener("click", async () => {
    autoBtn.disabled = true;
    autoBtn.textContent = "⏳ 正在智能计算黄金槽位...";
    try {
      const res = await api("/api/v4/calendar/auto-fill", {
        method: "POST",
        body: { days: 7, max_jobs: 10, dry_run: false },
      });
      const scheduled = Number(res?.scheduled_count ?? (Array.isArray(res?.jobs) ? res.jobs.length : 0));
      const skipped = Number(res?.skipped_count ?? 0);
      toast(`AI 黄金排期完成：已排入 ${scheduled} 条发布任务${skipped ? `（跳过 ${skipped} 条冲突/已排期）` : ""}！`);
      pushNotification({
        title: `AI 黄金时段一键排期完成`,
        body: `已智能排入 ${scheduled} 个无碰撞黄金流量槽位（跳过 ${skipped} 项）。`,
        category: "schedule",
        actionView: "calendar",
      });
      _ctx.refreshGlobalHeader?.();
      if (refreshBtn && document.body.contains(refreshBtn)) {
        refreshBtn.click();
      } else {
        _ctx.navigateTo?.("calendar");
      }
    } catch (err) {
      toast(`AI 自动排期失败：${err.message}`, "err");
      autoBtn.disabled = false;
      autoBtn.textContent = "✨ AI 黄金时段一键排期";
    }
  });

  if (refreshBtn) {
    headerBtnRow.insertBefore(autoBtn, refreshBtn);
  } else {
    headerBtnRow.appendChild(autoBtn);
  }
}

/* ============================================================================
 * 8. MutationObserver & Global Keyboard Shortcuts Coordinator
 * ========================================================================== */
function runV4ViewEnhancers() {
  const container = document.getElementById("viewContainer");
  if (!container) return;
  if (container.querySelector(".loading-box") && container.children.length === 1) return;

  enhanceOverviewV4(container);
  enhanceFactoryV4(container);
  enhanceCalendarV4(container);
  refreshNavBadges(false);
}

function bindGlobalV4Hotkeys() {
  document.addEventListener("keydown", (e) => {
    if (isTypingTarget(e.target)) return;

    // Shift + T -> Cycle vibrant themes
    if (e.shiftKey && !e.metaKey && !e.ctrlKey && !e.altKey && String(e.key).toLowerCase() === "t") {
      e.preventDefault();
      cycleV4Theme();
      return;
    }

    // Alt + 1..9 -> Jump to nav view by index
    if (e.altKey && !e.metaKey && !e.ctrlKey && /^[1-9]$/.test(String(e.key))) {
      const idx = Number(e.key) - 1;
      const navBtns = Array.from(document.querySelectorAll("#mainNav .nav-item"));
      const target = navBtns[idx];
      if (target?.dataset?.view) {
        e.preventDefault();
        _ctx.navigateTo?.(target.dataset.view);
      }
    }
  });
}

/**
 * Bootstraps OmniMedia Studio v4.0 Prism Atelier Shell.
 *
 * @param {{ navigateTo?: Function, refreshGlobalHeader?: Function }} [ctx]
 */
export function initV4PrismShell({ navigateTo, refreshGlobalHeader } = {}) {
  _ctx = {
    navigateTo: navigateTo || _ctx.navigateTo,
    refreshGlobalHeader: refreshGlobalHeader || _ctx.refreshGlobalHeader,
  };

  upgradeBrandBlock();
  upgradeSidebarNav();
  upgradeTopbarControls();
  initDelightCenter({ navigateTo: _ctx.navigateTo });
  refreshNavBadges(true);

  if (_initialized) {
    runV4ViewEnhancers();
    return;
  }
  _initialized = true;

  bindGlobalV4Hotkeys();

  // Observe sidebar in case Studio Hub nav item is inserted dynamically
  const nav = document.getElementById("mainNav");
  if (nav) {
    const navObserver = new MutationObserver(() => {
      upgradeSidebarNav();
    });
    navObserver.observe(nav, { childList: true, subtree: false });
  }

  // Observe view container for non-invasive v4 enhancements
  const container = document.getElementById("viewContainer");
  if (container) {
    let debounceTimer = null;
    const viewObserver = new MutationObserver(() => {
      if (debounceTimer) clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        runV4ViewEnhancers();
      }, 55);
    });
    viewObserver.observe(container, { childList: true, subtree: false });
  }

  // Initial pass in case current view is already mounted
  setTimeout(runV4ViewEnhancers, 75);
}
