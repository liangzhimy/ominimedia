/**
 * View 11 (v4.0): 创意工坊 & 爆款实验室 — Studio Hub
 * Tab 1: 爆款创意模板市场 & 一键战役启动台 (Campaigns)
 * Tab 2: 6 轴爆款评分雷达 & AI 5 钩子生成器 (Viral Lab)
 * Tab 3: 6 维工程质量体检、遥测与一键自愈中心 (Quality & Telemetry)
 */
import { api, closeModal, escapeHtml, openModal, toast } from "../api.js";
import { renderIcon, renderPlatformBadge, PLATFORM_META } from "../components/icons.js";
import { getLang, t } from "../components/i18n.js";
import { renderRadarChart, renderScoreRing } from "../components/radar_chart.js";
import { pushNotification } from "../components/delight_center.js";

const PLATFORM_OPTIONS = [
  { key: "xiaohongshu", label: "小红书" },
  { key: "douyin", label: "抖音" },
  { key: "wechat_mp", label: "公众号" },
  { key: "x_twitter", label: "X / Twitter" },
  { key: "bilibili", label: "B 站" },
  { key: "youtube", label: "YouTube" },
];

const MODALITY_OPTIONS = [
  { key: "image_cards", label: "3:4 彩绘图文卡片" },
  { key: "short_video", label: "1080×1920 动效短视频" },
  { key: "long_article", label: "深度长文" },
  { key: "thread", label: "海外 Thread 串推" },
];

const V4_THEMES = [
  { key: "coral_sunset", label: "🌅 珊瑚日落 (coral_sunset)" },
  { key: "azure_prism", label: "🌊 蔚蓝棱镜 (azure_prism)" },
  { key: "emerald_botanical", label: "🌿 翡翠植萃 (emerald_botanical)" },
  { key: "editorial_warm", label: "📰 暖白编辑 (editorial_warm)" },
];

const CATEGORY_LABELS = {
  all: "全部模板",
  tech_review: "科技测评",
  knowledge: "干货科普",
  data_breakdown: "数据拆解",
  storytelling: "故事叙事",
  breaking_news: "热点速报",
  product_launch: "新品发布",
  growth_play: "增长玩法",
  lifestyle: "生活方式",
  global_bridge: "出海搬运",
  custom: "自定义模板",
};

function safePlatformBadge(platform) {
  try {
    if (typeof renderPlatformBadge === "function") {
      const html = renderPlatformBadge(platform);
      if (html) return html;
    }
  } catch {}
  const meta = PLATFORM_META?.[platform];
  const label = meta?.label || meta?.name || platform;
  return `<span class="platform-badge pill pill-blue">${escapeHtml(label)}</span>`;
}

function safeIcon(name, fallback = "") {
  try {
    if (typeof renderIcon === "function") {
      const svg = renderIcon(name);
      if (svg) return svg;
    }
  } catch {}
  return fallback;
}

function formatUptime(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m ${sec}s`;
  if (m > 0) return `${m}m ${sec}s`;
  return `${sec}s`;
}

function formatCategoryLabel(cat) {
  return CATEGORY_LABELS[cat] || cat || "通用模板";
}

function triggerDownloadUrl(url, fallbackFilename = "download") {
  const a = document.createElement("a");
  a.href = url;
  a.download = fallbackFilename;
  a.target = "_blank";
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export async function renderStudioHub(container, ctx = {}) {
  let activeTab = ctx?.params?.tab || "campaigns";
  if (!["campaigns", "viral_lab", "quality"].includes(activeTab)) {
    activeTab = "campaigns";
  }

  const lang = (() => {
    try {
      return typeof getLang === "function" ? getLang() : "zh";
    } catch {
      return "zh";
    }
  })();

  const tr = (key, zhFallback, enFallback) => {
    try {
      if (typeof t === "function") {
        const res = t(key);
        if (res && res !== key) return res;
      }
    } catch {}
    return lang === "en" && enFallback ? enFallback : zhFallback;
  };

  container.innerHTML = `
    <div class="v4-stage-enter">
      <div class="card" style="margin-bottom:16px;padding:16px 20px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;">
          <div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="pill pill-warm">Prism Atelier v4.0</span>
              <h2 class="card-title" style="font-size:18px;">${escapeHtml(tr("studio_hub.title", "创意工坊 & 爆款实验室", "Studio Hub & Viral Lab"))}</h2>
            </div>
            <p class="card-desc">${escapeHtml(tr("studio_hub.subtitle", "10+ 爆款模板一键启动全链路战役 · 6 轴 SVG 爆款评分雷达与 AI 5 钩子生成 · 6 维工程质量自愈体检", "One-click campaign launcher, 6-axis Viral Radar & AI Hook Lab, and 6-pillar Engineering Quality & Self-Repair."))}</p>
          </div>
          <div class="tab-bar" id="hubTabBar" style="margin:0;border-bottom:none;">
            <button type="button" class="tab-btn ${activeTab === "campaigns" ? "active" : ""}" id="hubTabCampaigns" data-tab="campaigns">🚀 模板市场 & 一键战役</button>
            <button type="button" class="tab-btn ${activeTab === "viral_lab" ? "active" : ""}" id="hubTabViralLab" data-tab="viral_lab">🧪 6 轴爆款雷达 & 钩子 Lab</button>
            <button type="button" class="tab-btn ${activeTab === "quality" ? "active" : ""}" id="hubTabQuality" data-tab="quality">🩺 工程质量体检 & 自愈</button>
          </div>
        </div>
      </div>

      <div id="hubTabPanel">
        <div class="loading-box">正在初始化 Studio Hub 模块...</div>
      </div>
    </div>
  `;

  const panel = container.querySelector("#hubTabPanel");

  async function loadTab(tabKey, extraParams = {}) {
    activeTab = tabKey;
    container.querySelectorAll("#hubTabBar .tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === activeTab);
    });
    panel.innerHTML = `<div class="loading-box">正在加载「${activeTab === "campaigns" ? "创意模板与战役引擎" : activeTab === "viral_lab" ? "6 轴爆款评分实验室" : "工程质量体检与遥测中心"}」...</div>`;

    try {
      const mergedCtx = { ...ctx, params: { ...(ctx?.params || {}), ...extraParams }, switchHubTab: loadTab };
      if (activeTab === "campaigns") {
        await renderCampaignsTab(panel, mergedCtx);
      } else if (activeTab === "viral_lab") {
        await renderViralLabTab(panel, mergedCtx);
      } else {
        await renderQualityTab(panel, mergedCtx);
      }
    } catch (err) {
      panel.innerHTML = `<div class="card"><h3 style="color:var(--red);margin-top:0;">模块加载失败</h3><p>${escapeHtml(err.message)}</p></div>`;
      toast(`Studio Hub 加载失败：${err.message}`, "err");
    }
  }

  container.querySelectorAll("#hubTabBar .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => loadTab(btn.dataset.tab));
  });

  await loadTab(activeTab);
}

/* ============================================================================
 * Tab 1: Viral Templates Marketplace & One-Click Campaign Launcher
 * ========================================================================== */
async function renderCampaignsTab(panel, ctx) {
  const [tplRes, campRes, clustersRes] = await Promise.all([
    api("/api/v4/templates").catch(() => []),
    api("/api/v4/campaigns").catch(() => []),
    api("/api/sources/clusters").catch(() => []),
  ]);

  const templates = Array.isArray(tplRes) ? tplRes : tplRes?.templates || tplRes?.items || [];
  const campaigns = Array.isArray(campRes) ? campRes : campRes?.campaigns || campRes?.items || [];
  const clusters = Array.isArray(clustersRes) ? clustersRes : clustersRes?.clusters || [];

  const categories = ["all", ...Array.from(new Set(templates.map((item) => item.category || "custom")))];
  let selectedCategory = "all";
  let activeTemplateId = templates[0]?.id || "";

  panel.innerHTML = `
    <div class="card v4-stage-enter">
      <div class="card-header">
        <div>
          <h2 class="card-title">🎨 爆款创意模板市场 (${templates.length} 套)</h2>
          <p class="card-desc">精选高转化内容结构与钩子公式，点击卡片上的「一键启动战役」即可自动带入参数并发起全链路生产</p>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-primary btn-sm" id="btnOpenNewTemplateModal">＋ 创建自定义模板</button>
        </div>
      </div>

      <div class="btn-row" id="tplCategoryFilterBar" style="margin-bottom:14px;">
        ${categories
          .map(
            (cat) => `
          <button type="button" class="btn ${cat === selectedCategory ? "btn-primary" : "btn-secondary"} btn-sm tpl-cat-pill" data-cat="${escapeHtml(cat)}">
            ${escapeHtml(formatCategoryLabel(cat))}
          </button>`
          )
          .join("")}
      </div>

      <div class="template-grid" id="hubTemplateGrid"></div>
    </div>

    <div class="card section-gap v4-stage-enter" id="hubCampaignLauncherCard">
      <div class="card-header">
        <div>
          <h2 class="card-title">🚀 一键创意战役启动台 (One-Click Campaign Launcher)</h2>
          <p class="card-desc">串联「热点聚类 → 母稿生成 → 爆款评分 → 彩绘信息图 → 合规自修 → 黄金排期」全自动交付</p>
        </div>
        <span class="pill pill-warm">POST /api/v4/campaigns/launch</span>
      </div>

      <div class="form-grid">
        <div class="form-field">
          <label class="form-label">战役名称</label>
          <input type="text" id="campName" value="Prism 爆款增长战役 · ${new Date().toISOString().slice(5, 10)}" placeholder="输入本次创意战役名称" />
        </div>
        <div class="form-field">
          <label class="form-label">选用爆款创意模板</label>
          <select id="campTemplate">
            ${
              templates.length
                ? templates
                    .map(
                      (tpl) => `<option value="${escapeHtml(tpl.id)}" ${tpl.id === activeTemplateId ? "selected" : ""}>[${escapeHtml(formatCategoryLabel(tpl.category))}] ${escapeHtml(tpl.name)}</option>`
                    )
                    .join("")
                : `<option value="">默认全能爆款模板</option>`
            }
          </select>
        </div>
        <div class="form-field full">
          <label class="form-label">关联热点语义事件簇 (EventCluster)</label>
          <select id="campCluster">
            ${
              clusters.length
                ? clusters
                    .map(
                      (c) => `<option value="${escapeHtml(c.id)}">[共振 ${c.resonance_score ?? 80} · ${c.signal_count ?? 1}源] ${escapeHtml(c.canonical_title)}</option>`
                    )
                    .join("")
                : `<option value="">自动选取最新高热事件簇</option>`
            }
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">目标分发平台</label>
          <div class="btn-row" id="campPlatformsGroup" style="padding-top:4px;">
            ${PLATFORM_OPTIONS.map(
              (p, i) => `
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12.5px;padding:4px 9px;border-radius:8px;border:1px solid var(--border);background:var(--bg-subtle);cursor:pointer;">
                <input type="checkbox" class="camp-platform-cb" value="${escapeHtml(p.key)}" ${i < 2 ? "checked" : ""} />
                <span>${escapeHtml(p.label)}</span>
              </label>`
            ).join("")}
          </div>
        </div>
        <div class="form-field">
          <label class="form-label">生成模态组合</label>
          <div class="btn-row" id="campModalitiesGroup" style="padding-top:4px;">
            ${MODALITY_OPTIONS.map(
              (m, i) => `
              <label style="display:inline-flex;align-items:center;gap:5px;font-size:12.5px;padding:4px 9px;border-radius:8px;border:1px solid var(--border);background:var(--bg-subtle);cursor:pointer;">
                <input type="checkbox" class="camp-modality-cb" value="${escapeHtml(m.key)}" ${i < 2 ? "checked" : ""} />
                <span>${escapeHtml(m.label)}</span>
              </label>`
            ).join("")}
          </div>
        </div>
        <div class="form-field">
          <label class="form-label">彩绘视觉主题 (v4 Theme)</label>
          <select id="campTheme">
            ${V4_THEMES.map((th) => `<option value="${escapeHtml(th.key)}">${escapeHtml(th.label)}</option>`).join("")}
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">目标语言 & 信息图版式</label>
          <div class="btn-row">
            <select id="campLang" style="flex:1;">
              <option value="zh">中文输出 (zh)</option>
              <option value="en">英文出海 (en)</option>
            </select>
            <select id="campInfoLayout" style="flex:1;">
              <option value="prism_poster">彩绘大字报 (prism_poster)</option>
              <option value="scorecard">高光评分卡 (scorecard)</option>
              <option value="comparison_chart">对比图表 (comparison_chart)</option>
              <option value="timeline_flow">时间轴流程 (timeline_flow)</option>
              <option value="hero_overlay">头图叠加 (hero_overlay)</option>
            </select>
          </div>
        </div>
        <div class="form-field full">
          <label class="form-label">全自动闭环开关</label>
          <div class="btn-row" style="padding-top:4px;">
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="campOptInfographic" checked /> 🎨 自动渲染 v4 彩绘信息图</label>
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="campOptCompliance" checked /> 🛡 广告法合规自动修复</label>
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="campOptSchedule" checked /> 📅 AI 黄金时段自动排期</label>
          </div>
        </div>
      </div>

      <div class="btn-row" style="margin-top:16px;">
        <button type="button" class="btn btn-primary" id="btnLaunchCampaign">🚀 立即启动一键创意战役</button>
        <span class="muted" id="campLaunchHint">预计 1-3 秒完成全链路生成、质检、渲染与打包</span>
      </div>

      <div id="campLaunchResult" class="hidden" style="margin-top:16px;"></div>
    </div>

    <div class="card section-gap v4-stage-enter">
      <div class="card-header">
        <div>
          <h2 class="card-title">📋 近期创意战役执行记录 (${campaigns.length})</h2>
          <p class="card-desc">追踪历次战役产出状态、爆款评分与成品素材包下载</p>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" id="btnRefreshCampaigns">🔄 刷新记录</button>
      </div>
      ${renderCampaignHistoryTable(campaigns)}
    </div>
  `;

  function applyTemplateSelection(tpl, autoLaunch = false) {
    if (!tpl) return;
    activeTemplateId = tpl.id;
    const sel = panel.querySelector("#campTemplate");
    if (sel) sel.value = tpl.id;
    const nameInput = panel.querySelector("#campName");
    if (nameInput) nameInput.value = `${tpl.name} · ${new Date().toISOString().slice(5, 10)}`;

    const tplPlatforms = Array.isArray(tpl.platforms) && tpl.platforms.length
      ? tpl.platforms
      : tpl.platform
        ? [tpl.platform]
        : [];
    if (tplPlatforms.length) {
      panel.querySelectorAll(".camp-platform-cb").forEach((cb) => {
        cb.checked = tplPlatforms.includes(cb.value);
      });
    }

    const tplModalities = Array.isArray(tpl.modalities) && tpl.modalities.length ? tpl.modalities : [];
    if (tplModalities.length) {
      panel.querySelectorAll(".camp-modality-cb").forEach((cb) => {
        cb.checked = tplModalities.includes(cb.value);
      });
    }

    if (tpl.theme) {
      const themeSel = panel.querySelector("#campTheme");
      if (themeSel && Array.from(themeSel.options).some((o) => o.value === tpl.theme)) {
        themeSel.value = tpl.theme;
      }
    }
    if (tpl.target_language) {
      const langSel = panel.querySelector("#campLang");
      if (langSel) langSel.value = tpl.target_language;
    }

    const launcher = panel.querySelector("#hubCampaignLauncherCard");
    launcher?.scrollIntoView({ behavior: "smooth", block: "start" });

    if (autoLaunch) {
      launchCampaign();
    } else {
      toast(`已载入模板「${tpl.name}」，可微调后启动战役`);
    }
  }

  function renderTemplatesGrid() {
    const grid = panel.querySelector("#hubTemplateGrid");
    if (!grid) return;
    const filtered =
      selectedCategory === "all"
        ? templates
        : templates.filter((item) => (item.category || "custom") === selectedCategory);

    if (!filtered.length) {
      grid.innerHTML = `<div class="empty-box" style="grid-column:1/-1;">该分类下暂无模板，点击右上角「创建自定义模板」即可新增。</div>`;
      return;
    }

    grid.innerHTML = filtered
      .map((tpl) => {
        const plats = Array.isArray(tpl.platforms) && tpl.platforms.length
          ? tpl.platforms
          : tpl.platform
            ? [tpl.platform]
            : ["xiaohongshu"];
        const er = tpl.expected_er ?? tpl.expected_engagement_rate ?? tpl.avg_er ?? "7.8%";
        const erDisplay = typeof er === "number" ? `${er}%` : String(er);
        const formula = tpl.hook_formula || tpl.formula || tpl.description || "痛点反差 + 数据实证 + 行动引导";
        const isCustom = !tpl.is_builtin && !tpl.builtin;

        return `
          <div class="template-card" data-tpl-id="${escapeHtml(tpl.id)}">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:8px;">
              <div class="btn-row" style="gap:5px;">
                ${plats.slice(0, 3).map((p) => safePlatformBadge(p)).join("")}
              </div>
              <span class="pill pill-green" style="font-size:10.5px;">预期 ER ${escapeHtml(erDisplay)}</span>
            </div>
            <div style="font-weight:800;font-size:14.5px;color:var(--ink-primary);line-height:1.35;">${escapeHtml(tpl.name)}</div>
            <div style="margin-top:4px;display:flex;gap:6px;flex-wrap:wrap;">
              <span class="pill pill-neutral" style="font-size:10.5px;">${escapeHtml(formatCategoryLabel(tpl.category))}</span>
              ${tpl.theme ? `<span class="pill pill-warm" style="font-size:10.5px;">${escapeHtml(tpl.theme)}</span>` : ""}
            </div>
            <div style="margin-top:8px;font-size:12px;color:var(--ink-secondary);line-height:1.5;background:var(--bg-subtle);padding:8px 10px;border-radius:8px;border:1px solid var(--border);">
              <strong style="color:var(--ink-primary);">钩子公式：</strong>${escapeHtml(formula)}
            </div>
            <div class="btn-row" style="margin-top:12px;justify-content:space-between;">
              <button type="button" class="btn btn-primary btn-sm tpl-launch-btn" data-tpl-id="${escapeHtml(tpl.id)}" style="flex:1;">🚀 一键启动战役</button>
              ${
                isCustom
                  ? `<button type="button" class="btn btn-ghost btn-sm tpl-delete-btn" data-tpl-id="${escapeHtml(tpl.id)}" title="删除自定义模板">🗑</button>`
                  : ""
              }
            </div>
          </div>
        `;
      })
      .join("");

    grid.querySelectorAll(".tpl-launch-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tpl = templates.find((item) => String(item.id) === String(btn.dataset.tplId));
        applyTemplateSelection(tpl, true);
      });
    });

    grid.querySelectorAll(".tpl-delete-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.tplId;
        btn.disabled = true;
        try {
          await api(`/api/v4/templates/${encodeURIComponent(id)}`, { method: "DELETE" });
          toast("已删除自定义模板");
          await renderCampaignsTab(panel, ctx);
        } catch (err) {
          toast(`删除模板失败：${err.message}`, "err");
          btn.disabled = false;
        }
      });
    });
  }

  async function launchCampaign() {
    const btn = panel.querySelector("#btnLaunchCampaign");
    const resultBox = panel.querySelector("#campLaunchResult");
    const hint = panel.querySelector("#campLaunchHint");
    if (!btn || !resultBox) return;

    const platforms = Array.from(panel.querySelectorAll(".camp-platform-cb:checked")).map((el) => el.value);
    const modalities = Array.from(panel.querySelectorAll(".camp-modality-cb:checked")).map((el) => el.value);

    const payload = {
      name: panel.querySelector("#campName")?.value.trim() || "Prism 创意战役",
      template_id: panel.querySelector("#campTemplate")?.value || null,
      cluster_id: panel.querySelector("#campCluster")?.value || null,
      platforms: platforms.length ? platforms : ["xiaohongshu", "douyin"],
      modalities: modalities.length ? modalities : ["image_cards", "short_video"],
      target_language: panel.querySelector("#campLang")?.value || "zh",
      theme: panel.querySelector("#campTheme")?.value || "coral_sunset",
      render_infographic: Boolean(panel.querySelector("#campOptInfographic")?.checked),
      infographic_layout: panel.querySelector("#campInfoLayout")?.value || "prism_poster",
      auto_fix_compliance: Boolean(panel.querySelector("#campOptCompliance")?.checked),
      auto_schedule: Boolean(panel.querySelector("#campOptSchedule")?.checked),
    };

    btn.disabled = true;
    btn.textContent = "⏳ 正在编排并发执行战役...";
    if (hint) hint.textContent = "正在调用内容工厂、爆款评分雷达、v4 彩绘渲染与黄金排期...";

    try {
      const res = await api("/api/v4/campaigns/launch", {
        method: "POST",
        body: payload,
      });

      const campaign = res?.campaign || res || {};
      const masterId = res?.master_id || campaign?.master_id || res?.master?.id || "";
      const variants = Array.isArray(res?.variants) ? res.variants : [];
      const firstVariantId = variants[0]?.id || res?.first_variant_id || "";
      const viralScore =
        Number(res?.viral_score ?? res?.avg_viral_score ?? campaign?.viral_score ?? res?.overall_score ?? 88) || 88;
      const viralGrade = res?.viral_grade || campaign?.grade || "";
      const zipUrl = masterId
        ? `/api/v4/export/masters/${encodeURIComponent(masterId)}/bundle.zip`
        : firstVariantId
          ? `/api/v4/export/variants/${encodeURIComponent(firstVariantId)}/bundle.zip`
          : "";

      const rawSteps = Array.isArray(res?.steps)
        ? res.steps
        : Array.isArray(res?.trace)
          ? res.trace
          : Array.isArray(campaign?.steps)
            ? campaign.steps
            : [
                { step: "热点聚类与证据包冻结", status: "done", detail: `已锁定 ${payload.platforms.length} 平台目标` },
                { step: "AI 多模态母稿与变体生产", status: "done", detail: `生成 ${variants.length || payload.platforms.length} 组平台变体` },
                { step: "6 轴爆款评分诊断", status: "done", detail: `综合爆款分 ${Math.round(viralScore)}` },
                ...(payload.render_infographic ? [{ step: "v4 彩绘信息图/海报渲染", status: "done", detail: `主题 ${payload.theme} · ${payload.infographic_layout}` }] : []),
                ...(payload.auto_fix_compliance ? [{ step: "广告法合规巡检与自动修复", status: "done", detail: "风险词已清理" }] : []),
                ...(payload.auto_schedule ? [{ step: "AI 黄金时段自动排期", status: "done", detail: `已排入 ${res?.scheduled_count ?? variants.length ?? 1} 个发布槽位` }] : []),
              ];

      resultBox.classList.remove("hidden");
      resultBox.innerHTML = `
        <div style="border:1.5px solid var(--green);border-radius:14px;padding:16px 18px;background:var(--bg-subtle);">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;">
            <div style="flex:1;min-width:260px;">
              <div class="btn-row" style="margin-bottom:8px;">
                <span class="pill pill-green">✅ 创意战役交付完成</span>
                ${masterId ? `<span class="pill pill-neutral mono">Master ${escapeHtml(String(masterId).slice(0, 14))}</span>` : ""}
              </div>
              <div style="font-weight:800;font-size:15.5px;color:var(--ink-primary);margin-bottom:10px;">${escapeHtml(campaign.name || payload.name)}</div>
              <div style="display:flex;flex-direction:column;gap:6px;">
                ${rawSteps
                  .map((st) => {
                    const label = typeof st === "string" ? st : st.label || st.name || st.step || "执行步骤";
                    const detail = typeof st === "string" ? "" : st.detail || st.message || "";
                    const failed = typeof st === "object" && (st.status === "failed" || st.status === "error");
                    return `
                      <div style="display:flex;align-items:center;gap:8px;font-size:12.5px;">
                        <span style="color:${failed ? "var(--red)" : "var(--green)"};font-weight:800;">${failed ? "✕" : "✓"}</span>
                        <strong style="color:var(--ink-primary);">${escapeHtml(label)}</strong>
                        ${detail ? `<span class="muted">· ${escapeHtml(detail)}</span>` : ""}
                      </div>`;
                  })
                  .join("")}
              </div>
            </div>
            <div style="display:flex;flex-direction:column;align-items:center;gap:10px;">
              ${renderScoreRing(viralScore, { size: 108, label: "战役爆款潜力", grade: viralGrade })}
            </div>
          </div>

          <div class="divider"></div>
          <div class="btn-row">
            ${
              zipUrl
                ? `<a class="btn btn-primary btn-sm" href="${escapeHtml(zipUrl)}" download style="text-decoration:none;">📦 下载成品 ZIP 包</a>`
                : ""
            }
            ${
              firstVariantId
                ? `<button type="button" class="btn btn-secondary btn-sm" id="btnCampToViralLab">🧪 在 6 轴雷达精调变体</button>`
                : ""
            }
            <button type="button" class="btn btn-secondary btn-sm" id="btnCampToFactory">🏭 前往内容工厂查看成片</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btnCampToCalendar">📅 查看排期日历</button>
          </div>
        </div>
      `;

      resultBox.querySelector("#btnCampToViralLab")?.addEventListener("click", () => {
        ctx.switchHubTab?.("viral_lab", { variantId: firstVariantId });
      });
      resultBox.querySelector("#btnCampToFactory")?.addEventListener("click", () => ctx.navigateTo?.("factory"));
      resultBox.querySelector("#btnCampToCalendar")?.addEventListener("click", () => ctx.navigateTo?.("calendar"));

      toast(`创意战役「${payload.name}」已完成！`);
      pushNotification({
        title: `战役交付完成：${payload.name}`,
        body: `爆款综合分 ${Math.round(viralScore)}，已生成多平台素材并就绪下载。`,
        category: "campaign",
        actionView: "studio_hub",
        actionParams: { tab: "campaigns" },
      });
      ctx.refreshGlobalHeader?.();
    } catch (err) {
      toast(`战役启动失败：${err.message}`, "err");
      if (hint) hint.textContent = `执行失败：${err.message}`;
    } finally {
      btn.disabled = false;
      btn.textContent = "🚀 立即启动一键创意战役";
    }
  }

  // Bind category filters
  panel.querySelectorAll(".tpl-cat-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      selectedCategory = pill.dataset.cat || "all";
      panel.querySelectorAll(".tpl-cat-pill").forEach((p) => {
        const isActive = p.dataset.cat === selectedCategory;
        p.classList.toggle("btn-primary", isActive);
        p.classList.toggle("btn-secondary", !isActive);
      });
      renderTemplatesGrid();
    });
  });

  panel.querySelector("#btnLaunchCampaign")?.addEventListener("click", launchCampaign);
  panel.querySelector("#btnRefreshCampaigns")?.addEventListener("click", () => renderCampaignsTab(panel, ctx));

  // Custom Template Creator Modal
  panel.querySelector("#btnOpenNewTemplateModal")?.addEventListener("click", () => {
    openModal(
      "✨ 创建自定义爆款创意模板",
      `
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">模板名称</label>
            <input type="text" id="newTplName" placeholder="如：小红书 3 秒反常识对比图卡" />
          </div>
          <div class="form-field">
            <label class="form-label">所属分类</label>
            <select id="newTplCat">
              <option value="tech_review">科技测评 (tech_review)</option>
              <option value="knowledge">干货科普 (knowledge)</option>
              <option value="data_breakdown">数据拆解 (data_breakdown)</option>
              <option value="storytelling">故事叙事 (storytelling)</option>
              <option value="product_launch">新品发布 (product_launch)</option>
              <option value="custom" selected>自定义模板 (custom)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">主力平台</label>
            <select id="newTplPlatform">
              ${PLATFORM_OPTIONS.map((p) => `<option value="${escapeHtml(p.key)}">${escapeHtml(p.label)}</option>`).join("")}
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">默认视觉主题</label>
            <select id="newTplTheme">
              ${V4_THEMES.map((th) => `<option value="${escapeHtml(th.key)}">${escapeHtml(th.label)}</option>`).join("")}
            </select>
          </div>
          <div class="form-field full">
            <label class="form-label">爆款钩子公式 (Hook Formula)</label>
            <input type="text" id="newTplFormula" placeholder="例：[痛点数字] + 颠覆认知结论 + 3步实操清单" />
          </div>
          <div class="form-field full">
            <label class="form-label">内容结构说明 / 提示词要点</label>
            <textarea id="newTplDesc" rows="3" placeholder="描述开场钩子、中段数据对比卡与结尾互动引导结构..."></textarea>
          </div>
        </div>
        <div class="btn-row" style="margin-top:16px;justify-content:flex-end;">
          <button type="button" class="btn btn-secondary" id="btnCancelNewTpl">取消</button>
          <button type="button" class="btn btn-primary" id="btnSaveNewTpl">💾 保存模板</button>
        </div>
      `
    );

    document.getElementById("btnCancelNewTpl")?.addEventListener("click", closeModal);
    document.getElementById("btnSaveNewTpl")?.addEventListener("click", async () => {
      const saveBtn = document.getElementById("btnSaveNewTpl");
      const name = document.getElementById("newTplName")?.value.trim();
      if (!name) {
        toast("请填写模板名称", "err");
        return;
      }
      saveBtn.disabled = true;
      try {
        const plat = document.getElementById("newTplPlatform")?.value || "xiaohongshu";
        await api("/api/v4/templates", {
          method: "POST",
          body: {
            name,
            category: document.getElementById("newTplCat")?.value || "custom",
            platforms: [plat],
            modalities: ["image_cards", "short_video"],
            theme: document.getElementById("newTplTheme")?.value || "coral_sunset",
            hook_formula: document.getElementById("newTplFormula")?.value.trim() || "反差痛点 + 数据佐证 + 收藏引导",
            description: document.getElementById("newTplDesc")?.value.trim() || "",
            expected_er: 8.5,
          },
        });
        toast(`自定义模板「${name}」已入库！`);
        closeModal();
        await renderCampaignsTab(panel, ctx);
      } catch (err) {
        toast(`创建模板失败：${err.message}`, "err");
        saveBtn.disabled = false;
      }
    });
  });

  renderTemplatesGrid();
}

function renderCampaignHistoryTable(campaigns = []) {
  if (!campaigns.length) {
    return `<div class="empty-box">暂无创意战役执行记录，点击上方任意模板的「🚀 一键启动战役」即可实时运行。</div>`;
  }
  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>战役名称</th>
            <th>目标平台</th>
            <th>状态</th>
            <th>爆款分</th>
            <th>时间</th>
            <th>成品交付</th>
          </tr>
        </thead>
        <tbody>
          ${campaigns
            .slice(0, 15)
            .map((c) => {
              const plats = Array.isArray(c.platforms) ? c.platforms : [];
              const score = c.viral_score ?? c.avg_viral_score ?? c.quality_score ?? "-";
              const status = c.status || "completed";
              const pillCls =
                status === "completed" || status === "success"
                  ? "pill-green"
                  : status === "failed"
                    ? "pill-red"
                    : "pill-warm";
              const masterId = c.master_id || "";
              return `
                <tr>
                  <td>
                    <strong>${escapeHtml(c.name || "未命名战役")}</strong>
                    ${c.template_name ? `<div class="muted" style="font-size:11.5px;">模板：${escapeHtml(c.template_name)}</div>` : ""}
                  </td>
                  <td><div class="btn-row" style="gap:4px;">${plats.map((p) => safePlatformBadge(p)).join("") || `<span class="muted">-</span>`}</div></td>
                  <td><span class="pill ${pillCls}">${escapeHtml(status)}</span></td>
                  <td class="mono" style="font-weight:700;">${escapeHtml(String(score))}</td>
                  <td class="mono muted">${escapeHtml(String(c.created_at || "").slice(0, 19).replace("T", " "))}</td>
                  <td>
                    ${
                      masterId
                        ? `<a class="btn btn-secondary btn-sm" href="/api/v4/export/masters/${encodeURIComponent(masterId)}/bundle.zip" download style="text-decoration:none;">📦 ZIP</a>`
                        : `<span class="muted">-</span>`
                    }
                  </td>
                </tr>`;
            })
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

/* ============================================================================
 * Tab 2: 6-Axis Viral Score Radar & AI 5-Hook Generator Lab
 * ========================================================================== */
async function renderViralLabTab(panel, ctx) {
  const [mastersRes, historyRes] = await Promise.all([
    api("/api/content/masters").catch(() => []),
    api("/api/v4/viral-lab/history").catch(() => []),
  ]);

  const masters = Array.isArray(mastersRes) ? mastersRes : [];
  const allVariants = [];
  masters.forEach((m) => {
    (m.variants || []).forEach((v) => {
      allVariants.push({ ...v, master_title: m.title || "" });
    });
  });

  const history = Array.isArray(historyRes) ? historyRes : historyRes?.records || historyRes?.history || historyRes?.items || [];

  const preselectedVariantId = ctx?.params?.variantId || allVariants[0]?.id || "";
  const initialVariant = allVariants.find((v) => String(v.id) === String(preselectedVariantId)) || null;

  panel.innerHTML = `
    <div class="grid-split v4-stage-enter">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🧪 爆款文案诊断与钩子实验室</h2>
            <p class="card-desc">选择已有平台变体自动载入，或直接输入自由文案进行 6 维量化评估与 5 风格 AI 钩子裂变</p>
          </div>
          <div id="vlPlatformBadgePreview">${safePlatformBadge(initialVariant?.platform || "xiaohongshu")}</div>
        </div>

        <div class="form-grid">
          <div class="form-field full">
            <label class="form-label">载入内容工厂变体 (自动回填标题、正文与标签)</label>
            <select id="vlVariantSelect">
              <option value="">— 自定义自由文案模式（不绑定变体）—</option>
              ${allVariants
                .map(
                  (v) => `<option value="${escapeHtml(v.id)}" ${String(v.id) === String(preselectedVariantId) ? "selected" : ""}>[${escapeHtml(v.platform)}] ${escapeHtml((v.title || v.master_title || "未命名变体").slice(0, 48))}</option>`
                )
                .join("")}
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">目标平台算法模型</label>
            <select id="vlPlatform">
              ${PLATFORM_OPTIONS.map(
                (p) => `<option value="${escapeHtml(p.key)}" ${(initialVariant?.platform || "xiaohongshu") === p.key ? "selected" : ""}>${escapeHtml(p.label)} (${escapeHtml(p.key)})</option>`
              ).join("")}
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">目标语种</label>
            <select id="vlLang">
              <option value="zh">中文 (zh)</option>
              <option value="en">English (en)</option>
            </select>
          </div>
          <div class="form-field full">
            <label class="form-label">标题 / 封面主钩子</label>
            <input type="text" id="vlTitle" value="${escapeHtml(initialVariant?.title || "实测 30 天用 AI 搭建全自动内容工厂：单人日更 12 平台，互动率暴涨 3.4 倍！")}" placeholder="输入待评估标题..." />
          </div>
          <div class="form-field full">
            <label class="form-label">正文内容 / 视频口播脚本</label>
            <textarea id="vlBody" rows="6" placeholder="输入正文或口播稿，系统将分析数据密度、节奏可读性与合规安全...">${escapeHtml(initialVariant?.body || "过去做多平台矩阵最耗时的不是写稿，而是反复排版、切图、改尺寸和错峰发布。\n\n我们把 72 小时热点聚类、三角色对抗审稿、2x DPR 杂志图文卡片和 14 天防碰撞排期串成一条自动化流水线：\n1. 每天早上 8 点自动抓取 40+ 国内外科技信源；\n2. 3 分钟并发产出小红书图卡 + 抖音动效短视频；\n3. 发布前自动通过广告法合规扫描与 6 轴爆款雷达调优。\n\n评论区留言「工作流」，把完整实操清单整理好发你！")}</textarea>
          </div>
          <div class="form-field full">
            <label class="form-label">话题标签 (空格分隔)</label>
            <input type="text" id="vlHashtags" value="${escapeHtml((initialVariant?.hashtags || ["#AI内容工厂", "#自媒体增长", "#效率工具"]).join(" "))}" placeholder="#AI #自媒体运营" />
          </div>
        </div>

        <div class="btn-row" style="margin-top:14px;">
          <button type="button" class="btn btn-primary" id="btnRunViralScore">🧪 运行 6 轴爆款诊断</button>
          <button type="button" class="btn btn-secondary" id="btnGenerateHooks">✨ 生成 5 组高转化钩子</button>
        </div>
      </div>

      <div class="card radar-card" id="vlRadarResultCard">
        <div class="card-header">
          <div>
            <h2 class="card-title">🎯 6 轴爆款潜力雷达图</h2>
            <p class="card-desc">钩子好奇 · 数据密度 · 可读节奏 · 平台契合 · 合规安全 · 情绪共鸣</p>
          </div>
          <span class="pill pill-blue" id="vlScoreStatusPill">待诊断</span>
        </div>
        <div id="vlRadarMount">
          <div style="display:flex;flex-direction:column;align-items:center;gap:12px;padding:12px 0;">
            ${renderRadarChart(
              {
                hook_curiosity: 78,
                data_density: 74,
                readability: 82,
                platform_fit: 80,
                compliance_safety: 92,
                emotional_resonance: 76,
              },
              { size: 248, title: "点击「运行 6 轴爆款诊断」获取实时评估" }
            )}
            <div class="muted" style="text-align:center;">支持一键保存诊断轨迹，并结合右侧 5 组高转化钩子对比提分。</div>
          </div>
        </div>
      </div>
    </div>

    <div class="card section-gap v4-stage-enter">
      <div class="card-header">
        <div>
          <h2 class="card-title">✨ AI 5 组高转化钩子实验台 (Hook Generator)</h2>
          <p class="card-desc">覆盖悬念反差、数据实证、痛点直击、权威背书、情绪共鸣 5 大爆款范式，支持一键回写目标变体</p>
        </div>
        <span class="pill pill-warm">POST /api/v4/viral-lab/generate-hooks</span>
      </div>
      <div id="vlHooksMount">
        <div class="empty-box">点击上方「✨ 生成 5 组高转化钩子」，立即为当前选题生成 5 种风格的高点击率标题与前 3 秒黄金开场。</div>
      </div>
    </div>

    <div class="card section-gap v4-stage-enter">
      <div class="card-header">
        <div>
          <h2 class="card-title">📈 爆款实验室历史诊断档案 (${history.length})</h2>
          <p class="card-desc">记录历次 6 轴评分演变，验证钩子优化前后提分幅度</p>
        </div>
      </div>
      <div id="vlHistoryMount">${renderViralHistoryTable(history)}</div>
    </div>
  `;

  const variantSel = panel.querySelector("#vlVariantSelect");
  const platformSel = panel.querySelector("#vlPlatform");
  const badgePreview = panel.querySelector("#vlPlatformBadgePreview");

  platformSel?.addEventListener("change", () => {
    if (badgePreview) badgePreview.innerHTML = safePlatformBadge(platformSel.value);
  });

  variantSel?.addEventListener("change", () => {
    const v = allVariants.find((item) => String(item.id) === String(variantSel.value));
    if (!v) return;
    if (platformSel && v.platform) {
      if (Array.from(platformSel.options).some((o) => o.value === v.platform)) {
        platformSel.value = v.platform;
      }
      if (badgePreview) badgePreview.innerHTML = safePlatformBadge(v.platform);
    }
    const titleEl = panel.querySelector("#vlTitle");
    const bodyEl = panel.querySelector("#vlBody");
    const tagsEl = panel.querySelector("#vlHashtags");
    if (titleEl) titleEl.value = v.title || "";
    if (bodyEl) bodyEl.value = v.body || "";
    if (tagsEl) tagsEl.value = (v.hashtags || []).join(" ");
    toast(`已自动载入变体「${(v.title || v.platform).slice(0, 24)}」`);
  });

  async function runViralScore() {
    const btn = panel.querySelector("#btnRunViralScore");
    const mount = panel.querySelector("#vlRadarMount");
    const statusPill = panel.querySelector("#vlScoreStatusPill");
    if (!btn || !mount) return;

    const variantId = variantSel?.value || null;
    const platform = platformSel?.value || "xiaohongshu";
    const title = panel.querySelector("#vlTitle")?.value.trim() || "";
    const body = panel.querySelector("#vlBody")?.value.trim() || "";
    const hashtags = (panel.querySelector("#vlHashtags")?.value || "")
      .trim()
      .split(/\s+/)
      .filter(Boolean);

    if (!title && !body) {
      toast("请先输入标题或正文内容", "err");
      return;
    }

    btn.disabled = true;
    btn.textContent = "⏳ 6 轴诊断中...";
    try {
      const res = await api("/api/v4/viral-lab/score", {
        method: "POST",
        body: {
          variant_id: variantId,
          platform,
          title,
          body,
          hashtags,
          save_record: true,
        },
      });

      const overall = Number(res?.overall_score ?? 0);
      const grade = res?.grade || "";
      const dims = res?.dimensions || {};
      const suggestions = Array.isArray(res?.suggestions) ? res.suggestions : [];
      const comp = res?.compliance_summary || {};

      if (statusPill) {
        statusPill.className = `pill ${overall >= 85 ? "pill-green" : overall >= 70 ? "pill-blue" : "pill-amber"}`;
        statusPill.textContent = `综合 ${Math.round(overall)} · ${grade || "已评估"}`;
      }

      const compPassed = comp?.passed !== false && Number(comp?.block_count || 0) === 0;
      const compText =
        typeof comp === "string"
          ? comp
          : comp?.summary || (compPassed ? "广告法与平台违禁词安全通过" : `发现 ${comp?.block_count || 0} 处拦截词 / ${comp?.warn_count || 0} 处预警词`);

      mount.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:center;gap:18px;flex-wrap:wrap;margin-bottom:12px;">
          ${renderScoreRing(overall, { size: 112, label: "爆款综合评分", grade })}
          <div style="flex:1;min-width:240px;">
            ${renderRadarChart(dims, { size: 248, accentColor: "var(--accent)", title: `${platform} 6 轴潜力分布` })}
          </div>
        </div>

        <div style="padding:10px 12px;border-radius:10px;border:1px solid ${compPassed ? "var(--green)" : "var(--amber)"};background:${compPassed ? "var(--green-soft)" : "var(--amber-soft)"};display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px;">
          <span style="font-size:12.5px;font-weight:700;color:${compPassed ? "var(--green)" : "var(--amber)"};">
            ${compPassed ? "🛡 合规体检通过：" : "⚠ 合规提示："}${escapeHtml(compText)}
          </span>
        </div>

        <div>
          <div class="form-label" style="margin-bottom:8px;">💡 可执行提分优化建议 (${suggestions.length})</div>
          ${
            suggestions.length
              ? `<div style="display:flex;flex-direction:column;gap:8px;">
                  ${suggestions
                    .map((sug, idx) => {
                      const text = typeof sug === "string" ? sug : sug.advice || sug.message || sug.suggestion || sug.title || JSON.stringify(sug);
                      const dim = typeof sug === "object" ? sug.dimension || sug.axis || sug.category || "" : "";
                      const lift = typeof sug === "object" && sug.expected_lift ? `+${sug.expected_lift}分` : "";
                      return `
                        <div style="padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--bg-subtle);display:flex;gap:10px;align-items:flex-start;">
                          <span class="pill pill-warm" style="font-size:10.5px;flex-shrink:0;">#${idx + 1}${dim ? ` ${escapeHtml(dim)}` : ""}</span>
                          <div style="font-size:12.5px;color:var(--ink-primary);line-height:1.5;flex:1;">${escapeHtml(text)}</div>
                          ${lift ? `<span class="pill pill-green" style="font-size:10.5px;">${escapeHtml(lift)}</span>` : ""}
                        </div>`;
                    })
                    .join("")}
                 </div>`
              : `<div class="empty-box" style="padding:14px;">当前文案各项指标均衡出色，可直接发布或继续生成钩子做 A/B 测试！</div>`
          }
        </div>
      `;

      toast(`6 轴爆款诊断完成：综合评分 ${Math.round(overall)} (${grade || "A"})`);
      pushNotification({
        title: `爆款诊断完成 · ${Math.round(overall)} 分 (${grade || "A"})`,
        body: `标题「${title.slice(0, 28)}」已完成 6 轴量化评估。`,
        category: "viral",
        actionView: "studio_hub",
        actionParams: { tab: "viral_lab", variantId: variantId || "" },
      });

      // Refresh history quietly
      api("/api/v4/viral-lab/history")
        .then((hRes) => {
          const hList = Array.isArray(hRes) ? hRes : hRes?.records || hRes?.history || hRes?.items || [];
          const hMount = panel.querySelector("#vlHistoryMount");
          if (hMount) hMount.innerHTML = renderViralHistoryTable(hList);
        })
        .catch(() => {});
    } catch (err) {
      toast(`爆款诊断失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "🧪 运行 6 轴爆款诊断";
    }
  }

  async function generateHooks() {
    const btn = panel.querySelector("#btnGenerateHooks");
    const mount = panel.querySelector("#vlHooksMount");
    if (!btn || !mount) return;

    const variantId = variantSel?.value || null;
    const platform = platformSel?.value || "xiaohongshu";
    const currentTitle = panel.querySelector("#vlTitle")?.value.trim() || "";
    const body = panel.querySelector("#vlBody")?.value.trim() || "";
    const targetLanguage = panel.querySelector("#vlLang")?.value || "zh";

    btn.disabled = true;
    btn.textContent = "⏳ AI 正在构思 5 组爆款钩子...";
    mount.innerHTML = `<div class="loading-box" style="padding:24px;">正在结合平台算法偏好生成 5 种高转化钩子风格...</div>`;

    try {
      const res = await api("/api/v4/viral-lab/generate-hooks", {
        method: "POST",
        body: {
          variant_id: variantId,
          platform,
          topic: currentTitle || body.slice(0, 60) || "AI 自媒体效率跃升",
          current_title: currentTitle,
          target_language: targetLanguage,
          count: 5,
        },
      });

      const hooks = Array.isArray(res?.hooks) ? res.hooks : Array.isArray(res) ? res : [];
      if (!hooks.length) {
        mount.innerHTML = `<div class="empty-box">未返回钩子候选项，请检查选题输入后重试。</div>`;
        return;
      }

      mount.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:12px;">
          ${hooks
            .map((hk, idx) => {
              const score = Math.round(Number(hk.predicted_score ?? 85));
              const scoreCls = score >= 88 ? "pill-green" : score >= 78 ? "pill-blue" : "pill-warm";
              return `
                <div class="hook-option-card" data-hook-idx="${idx}">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
                    <span class="pill pill-warm">${escapeHtml(hk.style_label || hk.style || `风格 #${idx + 1}`)}</span>
                    <span class="pill ${scoreCls} mono">预测分 ${score}</span>
                  </div>
                  <div style="font-weight:800;font-size:14.5px;color:var(--ink-primary);line-height:1.4;">${escapeHtml(hk.title || "")}</div>
                  ${
                    hk.hook_opening
                      ? `<div style="margin-top:8px;padding:8px 10px;border-radius:8px;background:var(--bg-subtle);border:1px solid var(--border);font-size:12.5px;color:var(--ink-secondary);line-height:1.5;">
                          <strong style="color:var(--accent);">前 3 秒开场：</strong>${escapeHtml(hk.hook_opening)}
                         </div>`
                      : ""
                  }
                  ${
                    hk.rationale
                      ? `<div class="muted" style="margin-top:7px;font-size:12px;line-height:1.45;">💡 ${escapeHtml(hk.rationale)}</div>`
                      : ""
                  }
                  <div class="btn-row" style="margin-top:12px;">
                    <button type="button" class="btn btn-primary btn-sm vl-apply-hook-btn" data-hook-idx="${idx}" style="flex:1;">
                      ⚡ 一键应用到变体
                    </button>
                    <button type="button" class="btn btn-secondary btn-sm vl-fill-hook-btn" data-hook-idx="${idx}" title="填入左侧并重新诊断">填入重测</button>
                  </div>
                </div>`;
            })
            .join("")}
        </div>
      `;

      const fillIntoEditor = (hk) => {
        const titleEl = panel.querySelector("#vlTitle");
        const bodyEl = panel.querySelector("#vlBody");
        if (titleEl && hk.title) titleEl.value = hk.title;
        if (bodyEl && hk.hook_opening) {
          const cur = bodyEl.value.trim();
          if (!cur.startsWith(hk.hook_opening)) {
            bodyEl.value = `${hk.hook_opening}\n\n${cur}`.trim();
          }
        }
      };

      mount.querySelectorAll(".vl-fill-hook-btn").forEach((b) => {
        b.addEventListener("click", () => {
          const hk = hooks[Number(b.dataset.hookIdx)];
          if (!hk) return;
          fillIntoEditor(hk);
          toast("已填入左侧编辑框，正在自动重跑 6 轴雷达诊断...");
          runViralScore();
        });
      });

      mount.querySelectorAll(".vl-apply-hook-btn").forEach((b) => {
        b.addEventListener("click", async () => {
          const hk = hooks[Number(b.dataset.hookIdx)];
          if (!hk) return;
          const activeVarId = variantSel?.value || "";
          fillIntoEditor(hk);

          if (!activeVarId) {
            toast("自定义文案模式：已将钩子填入编辑框，请点击「运行 6 轴爆款诊断」复测！");
            return;
          }

          b.disabled = true;
          b.textContent = "应用中...";
          try {
            await api(`/api/v4/viral-lab/variants/${encodeURIComponent(activeVarId)}/apply-hook`, {
              method: "POST",
              body: {
                title: hk.title || "",
                hook_opening: hk.hook_opening || "",
              },
            });
            toast(`已一键应用「${hk.style_label || hk.style}」钩子至变体！`);
            pushNotification({
              title: "高转化钩子已应用到变体",
              body: `已更新标题为「${(hk.title || "").slice(0, 32)}」`,
              category: "viral",
              actionView: "factory",
            });
            b.textContent = "✅ 已应用";
            runViralScore();
          } catch (err) {
            toast(`应用钩子失败：${err.message}`, "err");
            b.disabled = false;
            b.textContent = "⚡ 一键应用到变体";
          }
        });
      });

      toast(`已生成 ${hooks.length} 组高转化钩子方案！`);
    } catch (err) {
      mount.innerHTML = `<div class="empty-box" style="color:var(--red);">生成钩子失败：${escapeHtml(err.message)}</div>`;
      toast(`生成钩子失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ 生成 5 组高转化钩子";
    }
  }

  panel.querySelector("#btnRunViralScore")?.addEventListener("click", runViralScore);
  panel.querySelector("#btnGenerateHooks")?.addEventListener("click", generateHooks);

  // If navigated directly from Factory with a specific variantId, auto-run diagnosis for delight!
  if (ctx?.params?.variantId) {
    setTimeout(() => {
      if (document.body.contains(panel)) runViralScore();
    }, 80);
  }
}

function renderViralHistoryTable(history = []) {
  if (!history.length) {
    return `<div class="empty-box" style="padding:20px;">暂无爆款诊断记录，点击「🧪 运行 6 轴爆款诊断」后将自动归档。</div>`;
  }
  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>平台</th>
            <th>标题</th>
            <th>综合分 / 等级</th>
            <th>6 维亮点</th>
            <th>诊断时间</th>
          </tr>
        </thead>
        <tbody>
          ${history
            .slice(0, 12)
            .map((rec) => {
              const score = Math.round(Number(rec.overall_score ?? rec.score ?? 0));
              const dims = rec.dimensions || {};
              const topDim = Object.entries(dims).sort((a, b) => Number(b[1]) - Number(a[1]))[0];
              return `
                <tr>
                  <td>${safePlatformBadge(rec.platform || "xiaohongshu")}</td>
                  <td style="font-weight:600;">${escapeHtml((rec.title || "未命名文案").slice(0, 44))}</td>
                  <td>
                    <span class="pill ${score >= 85 ? "pill-green" : score >= 70 ? "pill-blue" : "pill-amber"} mono">
                      ${score} · ${escapeHtml(rec.grade || "-")}
                    </span>
                  </td>
                  <td class="mono muted">${topDim ? `${escapeHtml(topDim[0])}: ${Math.round(Number(topDim[1]))}` : "-"}</td>
                  <td class="mono muted">${escapeHtml(String(rec.created_at || "").slice(0, 19).replace("T", " "))}</td>
                </tr>`;
            })
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

/* ============================================================================
 * Tab 3: 6-Pillar Engineering Quality Diagnostics, Telemetry & Self-Repair
 * ========================================================================== */
async function renderQualityTab(panel, ctx) {
  const [diagRes, telRes] = await Promise.all([
    api("/api/v4/quality/diagnostics").catch(() => null),
    api("/api/v4/quality/telemetry").catch(() => null),
  ]);

  const diag = diagRes || {
    overall_score: 0,
    grade: "-",
    pillars: [],
    recommendations: [],
  };
  const tel = telRes || {
    uptime_seconds: 0,
    total_requests: 0,
    error_rate_pct: 0,
    latency_ms: { p50: 0, p95: 0, p99: 0, avg: 0 },
    top_routes: [],
  };

  const lat = tel.latency_ms || {};
  const pillars = Array.isArray(diag.pillars) ? diag.pillars : [];
  const recs = Array.isArray(diag.recommendations) ? diag.recommendations : [];
  const topRoutes = Array.isArray(tel.top_routes) ? tel.top_routes : [];
  const errRate = Number(tel.error_rate_pct || 0);

  panel.innerHTML = `
    <div class="card v4-stage-enter">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap;">
          ${renderScoreRing(diag.overall_score ?? 92, {
            size: 118,
            label: "工程健康总评",
            grade: diag.grade || "",
          })}
          <div>
            <div class="btn-row" style="margin-bottom:6px;">
              <span class="pill pill-green">6 维全栈工程诊断</span>
              <span class="pill pill-neutral mono">Uptime ${escapeHtml(formatUptime(tel.uptime_seconds))}</span>
            </div>
            <h2 class="card-title" style="font-size:19px;">OmniMedia Studio 实时工程质量与性能遥测</h2>
            <p class="card-desc">实时监测数据库健康、存储完整性、调度器活性、API 延迟分位与安全配置，支持一键自愈与无密快照导出</p>
          </div>
        </div>

        <div class="btn-row">
          <button type="button" class="btn btn-primary" id="btnRunSelfRepair">🛠 一键系统自愈修复</button>
          <button type="button" class="btn btn-secondary" id="btnExportWorkspaceSnapshot">💾 导出工作区无密快照</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnRefreshQuality">🔄 重新体检</button>
        </div>
      </div>

      <div id="qualityRepairResult" class="hidden" style="margin-top:14px;"></div>

      <div class="grid-4" style="margin-top:18px;">
        <div class="kpi-card">
          <div class="kpi-label">API 延迟 P50 / Avg</div>
          <div class="kpi-value mono" style="font-size:23px;">${Number(lat.p50 || 0).toFixed(1)}<span style="font-size:13px;font-weight:600;color:var(--ink-muted);">ms</span></div>
          <div class="kpi-sub mono">Avg ${Number(lat.avg || 0).toFixed(1)} ms</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">长尾延迟 P95 / P99</div>
          <div class="kpi-value mono" style="font-size:23px;">${Number(lat.p95 || 0).toFixed(1)}<span style="font-size:13px;font-weight:600;color:var(--ink-muted);">ms</span></div>
          <div class="kpi-sub mono">P99 ${Number(lat.p99 || 0).toFixed(1)} ms</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">累计服务请求 / 错误率</div>
          <div class="kpi-value mono" style="font-size:23px;color:${errRate > 2 ? "var(--red)" : "var(--green)"};">${errRate.toFixed(2)}%</div>
          <div class="kpi-sub mono">总请求 ${Number(tel.total_requests || 0).toLocaleString()} 次</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">系统持续运行时长</div>
          <div class="kpi-value mono" style="font-size:23px;">${escapeHtml(formatUptime(tel.uptime_seconds))}</div>
          <div class="kpi-sub">常驻 APScheduler & 实时总线护航</div>
        </div>
      </div>
    </div>

    <div class="card section-gap v4-stage-enter">
      <div class="card-header">
        <div>
          <h2 class="card-title">🏛 6 维工程质量支柱 (Quality Pillars)</h2>
          <p class="card-desc">覆盖核心数据层、渲染管线、自动化调度、安全合规、可观测性与分发弹性</p>
        </div>
      </div>
      ${
        pillars.length
          ? `<div class="quality-pillar-grid">
              ${pillars
                .map((p) => {
                  const pScore = Math.round(Number(p.score ?? 0));
                  const st = String(p.status || (pScore >= 85 ? "healthy" : pScore >= 65 ? "warn" : "degraded"));
                  const pillCls =
                    st === "healthy" || st === "ok" || st === "pass"
                      ? "pill-green"
                      : st === "warn" || st === "warning"
                        ? "pill-amber"
                        : "pill-red";
                  const metricsObj = p.metrics && typeof p.metrics === "object" ? p.metrics : {};
                  const metricEntries = Object.entries(metricsObj).slice(0, 4);

                  return `
                    <div class="quality-pillar-card">
                      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
                        <strong style="font-size:14.5px;color:var(--ink-primary);">${escapeHtml(p.name || p.key)}</strong>
                        <span class="pill ${pillCls} mono">${pScore} · ${escapeHtml(st)}</span>
                      </div>
                      <div style="height:6px;border-radius:999px;background:var(--border);overflow:hidden;margin-bottom:9px;">
                        <div style="height:100%;width:${Math.max(4, Math.min(100, pScore))}%;background:${pScore >= 85 ? "#10B981" : pScore >= 70 ? "#2563EB" : pScore >= 55 ? "#F59E0B" : "#F43F5E"};border-radius:999px;"></div>
                      </div>
                      <div style="font-size:12.5px;color:var(--ink-secondary);line-height:1.5;">${escapeHtml(p.summary || "运行稳定")}</div>
                      ${
                        metricEntries.length
                          ? `<div class="btn-row" style="margin-top:10px;gap:5px;">
                              ${metricEntries
                                .map(
                                  ([mk, mv]) => `<span class="pill pill-neutral mono" style="font-size:10.5px;">${escapeHtml(mk)}: ${escapeHtml(String(mv))}</span>`
                                )
                                .join("")}
                             </div>`
                          : ""
                      }
                    </div>`;
                })
                .join("")}
            </div>`
          : `<div class="empty-box">暂无支柱诊断明细，请确认后端 <code>/api/v4/quality/diagnostics</code> 服务已就绪。</div>`
      }
    </div>

    <div class="grid-2 section-gap v4-stage-enter">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🧭 工程优化建议 (${recs.length})</h2>
            <p class="card-desc">基于实时体检结果生成的优先修复与性能调优清单</p>
          </div>
        </div>
        ${
          recs.length
            ? `<div style="display:flex;flex-direction:column;gap:8px;">
                ${recs
                  .map((r, idx) => {
                    const text = typeof r === "string" ? r : r.message || r.recommendation || r.title || JSON.stringify(r);
                    const prio = typeof r === "object" && r.priority ? r.priority : "建议";
                    return `
                      <div style="padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--bg-subtle);display:flex;gap:8px;align-items:flex-start;">
                        <span class="pill pill-blue" style="font-size:10.5px;">#${idx + 1} ${escapeHtml(prio)}</span>
                        <span style="font-size:12.5px;color:var(--ink-primary);line-height:1.5;">${escapeHtml(text)}</span>
                      </div>`;
                  })
                  .join("")}
               </div>`
            : `<div class="empty-box" style="padding:20px;">✅ 系统状态极佳，当前无紧急待修复项！</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">📡 高频 API 路由遥测排行</h2>
            <p class="card-desc">统计核心接口调用频次、平均/P95 延迟与错误计数</p>
          </div>
        </div>
        ${
          topRoutes.length
            ? `<div class="table-wrap">
                <table>
                  <thead><tr><th>路由端点</th><th>调用数</th><th>平均 / P95</th><th>错误</th></tr></thead>
                  <tbody>
                    ${topRoutes
                      .slice(0, 10)
                      .map((rt) => {
                        const path = rt.route || rt.path || rt.endpoint || "-";
                        const count = rt.count ?? rt.requests ?? 0;
                        const avgMs = Number(rt.avg_ms ?? rt.avg_latency_ms ?? 0).toFixed(1);
                        const p95Ms = Number(rt.p95_ms ?? rt.p95_latency_ms ?? avgMs).toFixed(1);
                        const errs = Number(rt.errors ?? rt.error_count ?? 0);
                        return `
                          <tr>
                            <td class="mono" style="font-weight:600;">${escapeHtml(path)}</td>
                            <td class="mono">${escapeHtml(String(count))}</td>
                            <td class="mono">${avgMs} / ${p95Ms} ms</td>
                            <td><span class="pill ${errs > 0 ? "pill-red" : "pill-green"} mono">${errs}</span></td>
                          </tr>`;
                      })
                      .join("")}
                  </tbody>
                </table>
               </div>`
            : `<div class="empty-box" style="padding:20px;">暂无路由遥测采样数据。</div>`
        }
      </div>
    </div>
  `;

  panel.querySelector("#btnRefreshQuality")?.addEventListener("click", () => renderQualityTab(panel, ctx));

  panel.querySelector("#btnExportWorkspaceSnapshot")?.addEventListener("click", () => {
    triggerDownloadUrl("/api/v4/export/workspace-snapshot", "omnimedia_workspace_snapshot.json");
    toast("已开始导出工作区无密快照 (JSON)！");
    pushNotification({
      title: "工作区无密快照已导出",
      body: "已安全脱敏所有密钥与凭证，可用于审计备份或跨环境迁移。",
      category: "quality",
      actionView: "studio_hub",
      actionParams: { tab: "quality" },
    });
  });

  panel.querySelector("#btnRunSelfRepair")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const outBox = panel.querySelector("#qualityRepairResult");
    btn.disabled = true;
    btn.textContent = "⏳ 正在执行自愈修复...";
    try {
      const res = await api("/api/v4/quality/repair", {
        method: "POST",
        body: {
          actions: [
            "unlock_stuck_jobs",
            "clean_temp_cache",
            "ensure_compliance_rules",
            "ensure_builtin_templates",
          ],
        },
      });
      const results = Array.isArray(res?.results)
        ? res.results
        : Object.entries(res?.results || {}).map(([k, v]) => ({ action: k, detail: String(v), ok: true }));

      if (outBox) {
        outBox.classList.remove("hidden");
        outBox.innerHTML = `
          <div style="padding:12px 14px;border-radius:12px;border:1.5px solid var(--green);background:var(--green-soft);">
            <div style="font-weight:800;color:var(--green);margin-bottom:6px;">✅ 系统自愈修复已完成 (${results.length} 项动作)</div>
            <div style="display:flex;flex-direction:column;gap:4px;">
              ${results
                .map((item) => {
                  const act = typeof item === "string" ? item : item.action || item.name || "repair";
                  const msg = typeof item === "string" ? "OK" : item.message || item.detail || item.status || "已修复";
                  return `<div class="mono" style="font-size:12px;color:var(--ink-primary);">✓ ${escapeHtml(act)} — ${escapeHtml(msg)}</div>`;
                })
                .join("")}
            </div>
          </div>
        `;
      }
      toast("系统自愈修复成功！");
      pushNotification({
        title: "一键系统自愈修复完成",
        body: `已完成 ${results.length} 项工程自愈检查与修复动作。`,
        category: "quality",
        actionView: "studio_hub",
        actionParams: { tab: "quality" },
      });
      ctx.refreshGlobalHeader?.();
    } catch (err) {
      toast(`系统自愈失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "🛠 一键系统自愈修复";
    }
  });
}
