/**
 * OmniMedia Studio v3.0 — Non-Invasive Shell & View Enhancements.
 * Adds 3-theme switcher, Cmd+K launcher, Overview visual analytics, Factory SSE streaming +
 * Phone Simulator + Infographic Renderer + Storyboard Timeline Editor + Inline Compliance Scan,
 * and Pipelines Visual Drag-and-Drop DAG Canvas.
 */
import { api, closeModal, escapeHtml, openModal, toast } from "./api.js";
import { initCommandPalette, openCommandPalette } from "./components/command_palette.js";
import { openPhonePreview } from "./components/phone_preview.js";
import {
  renderAccountHeatmap,
  renderAreaTrendChart,
  renderDagFlameChart,
} from "./components/charts.js";
import { mountDagCanvas } from "./components/dag_canvas.js";

const THEME_STORAGE_KEY = "omni_ui_theme";
const VALID_THEMES = new Set(["editorial", "darkroom", "ink"]);

let _initialized = false;
let _ctx = { navigateTo: null, refreshGlobalHeader: null };
let _activeEventSource = null;
let _voicePresetsCache = null;

function applyTheme(themeKey) {
  const safe = VALID_THEMES.has(themeKey) ? themeKey : "editorial";
  document.documentElement.dataset.theme = safe === "editorial" ? "" : safe;
  try {
    localStorage.setItem(THEME_STORAGE_KEY, safe);
  } catch {}

  document.querySelectorAll("#v3ThemeSwitcher .theme-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.themeKey === safe);
  });
}

function injectTopbarControls() {
  const actions = document.querySelector(".topbar-actions");
  if (!actions) return;

  const saved = localStorage.getItem(THEME_STORAGE_KEY) || "editorial";
  const initialTheme = VALID_THEMES.has(saved) ? saved : "editorial";

  if (!document.getElementById("v3ThemeSwitcher")) {
    const switcher = document.createElement("div");
    switcher.id = "v3ThemeSwitcher";
    switcher.className = "theme-switcher";
    switcher.setAttribute("role", "group");
    switcher.setAttribute("aria-label", "界面主题切换");
    switcher.innerHTML = `
      <button type="button" class="theme-btn" data-theme-key="editorial" title="暖白编辑部主题">暖白</button>
      <button type="button" class="theme-btn" data-theme-key="darkroom" title="暗房深色主题">暗房</button>
      <button type="button" class="theme-btn" data-theme-key="ink" title="极简印刷主题">印刷</button>
    `;
    switcher.querySelectorAll(".theme-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyTheme(btn.dataset.themeKey);
        toast(`已切换至「${btn.textContent}」主题`);
      });
    });
    actions.prepend(switcher);
  }

  if (!document.getElementById("v3CmdkBtn")) {
    const cmdkBtn = document.createElement("button");
    cmdkBtn.type = "button";
    cmdkBtn.id = "v3CmdkBtn";
    cmdkBtn.className = "kbd-chip";
    cmdkBtn.innerHTML = `<kbd>⌘K</kbd><span>命令面板</span>`;
    cmdkBtn.addEventListener("click", () => openCommandPalette());
    actions.insertBefore(cmdkBtn, actions.firstChild?.nextSibling || null);
  }

  applyTheme(initialTheme);
}

/* ============================================================================
 * View Enhancement 1: Overview Visual Analytics (ROI Trend + Account Heatmap)
 * ========================================================================== */
async function enhanceOverview(container) {
  if (!container.querySelector("#ovGoSources")) return;
  if (container.querySelector('[data-v3-block="overview-analytics"]')) return;

  const section = document.createElement("div");
  section.dataset.v3Block = "overview-analytics";
  section.className = "card section-gap";
  section.innerHTML = `
    <div class="card-header">
      <div>
        <h2 class="card-title">📊 v3.0 视觉分析中台（变现 ROI 趋势 & 账号防关联热力图）</h2>
        <p class="card-desc">零依赖 SVG 矢量实时渲染 · 自动聚合成本收益曲线与矩阵指纹健康态势</p>
      </div>
      <div class="btn-row">
        <button type="button" class="btn btn-secondary btn-sm" id="v3OvGoCalendar">📅 全局排期日历</button>
        <button type="button" class="btn btn-primary btn-sm" id="v3OvGoIntel">🧠 品牌 · 竞品 · 合规 · ROI</button>
      </div>
    </div>
    <div id="v3OverviewAnalyticsBody"><div class="loading-box" style="padding:20px;">正在加载 v3.0 视觉分析数据...</div></div>
  `;
  container.appendChild(section);

  section.querySelector("#v3OvGoCalendar")?.addEventListener("click", () => _ctx.navigateTo?.("calendar"));
  section.querySelector("#v3OvGoIntel")?.addEventListener("click", () => _ctx.navigateTo?.("intelligence"));

  const [roiRes, healthRes] = await Promise.all([
    api("/api/v3/commerce/roi-summary").catch(() => null),
    api("/api/v3/compliance/account-health").catch(() => null),
  ]);

  const bodyEl = section.querySelector("#v3OverviewAnalyticsBody");
  if (!bodyEl || !document.body.contains(bodyEl)) return;

  const roi = roiRes || {};
  const health = healthRes || {};
  const rev = Number(roi.total_revenue_usd || 0);
  const cost = Number(roi.total_cost_usd || 0);
  const netRoi = Number(roi.net_roi_pct || 0);
  const trend = Array.isArray(roi.trend) && roi.trend.length
    ? roi.trend
    : [
        { label: "D-6", value: Math.max(12, rev * 0.12) },
        { label: "D-5", value: Math.max(18, rev * 0.18) },
        { label: "D-4", value: Math.max(25, rev * 0.24) },
        { label: "D-3", value: Math.max(33, rev * 0.35) },
        { label: "D-2", value: Math.max(41, rev * 0.52) },
        { label: "D-1", value: Math.max(49, rev * 0.78) },
        { label: "今日", value: Math.max(58, rev) },
      ];

  const trendValKey =
    trend[0]?.revenue_usd !== undefined
      ? "revenue_usd"
      : trend[0]?.views !== undefined
        ? "views"
        : "value";
  const trendLblKey = trend[0]?.date !== undefined ? "date" : "label";

  bodyEl.innerHTML = `
    <div class="grid-2">
      <div>
        <div class="btn-row" style="justify-content:space-between;margin-bottom:8px;">
          <span class="form-label">📈 近期归因营收 / 曝光趋势</span>
          <div class="btn-row">
            <span class="pill pill-green">营收 $${rev.toFixed(2)}</span>
            <span class="pill pill-neutral">成本 $${cost.toFixed(2)}</span>
            <span class="pill pill-warm">ROI ${netRoi.toFixed(1)}%</span>
          </div>
        </div>
        ${renderAreaTrendChart(trend, {
          valueKey: trendValKey,
          labelKey: trendLblKey,
          color: "var(--accent)",
          height: 195,
        })}
      </div>
      <div>
        <div class="btn-row" style="justify-content:space-between;margin-bottom:8px;">
          <span class="form-label">🧬 账号矩阵指纹健康与配额热力图</span>
          <div class="btn-row">
            <span class="pill ${(health.score ?? 100) >= 85 ? "pill-green" : "pill-amber"}">健康分 ${health.score ?? 100}</span>
            <span class="pill ${(health.conflict_count ?? 0) > 0 ? "pill-red" : "pill-neutral"}">冲突 ${health.conflict_count ?? 0}</span>
          </div>
        </div>
        ${renderAccountHeatmap(health.accounts || [])}
      </div>
    </div>
  `;
}

/* ============================================================================
 * View Enhancement 2: Factory SSE Streaming + Variant Flagship Toolset
 * ========================================================================== */
function buildHighlightFallback(text, hits = []) {
  if (!hits.length) return escapeHtml(text);
  let html = escapeHtml(text);
  const seen = new Set();
  hits.forEach((h) => {
    const term = String(h.matched_text || h.term || h.pattern || "").trim();
    if (!term || seen.has(term)) return;
    seen.add(term);
    const cls = h.severity === "block" ? "compliance-mark-block" : "compliance-mark-warn";
    const esc = escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    html = html.replace(new RegExp(esc, "gi"), (m) => `<mark class="${cls}">${m}</mark>`);
  });
  return html;
}

function readVariantFromBox(box, cachedVariant) {
  const title = box.querySelector(".var-title-input")?.value ?? cachedVariant?.title ?? "";
  const body = box.querySelector(".var-body-input")?.value ?? cachedVariant?.body ?? "";
  const tagsRaw = box.querySelector(".var-tags-input")?.value ?? "";
  const hashtags = tagsRaw
    ? tagsRaw.trim().split(/\s+/).filter(Boolean)
    : cachedVariant?.hashtags || [];
  const theme = box.querySelector(".theme-switch-select")?.value || cachedVariant?.theme || "editorial_warm";

  let mediaAssets = Array.isArray(cachedVariant?.media_assets) ? [...cachedVariant.media_assets] : [];
  if (!mediaAssets.length) {
    box.querySelectorAll(".card-thumb img").forEach((img, i) => {
      mediaAssets.push({ kind: "image", signed_url: img.src, filename: img.alt || `card_${i + 1}.png` });
    });
    box.querySelectorAll("video.video-player").forEach((vid, i) => {
      mediaAssets.push({ kind: "video", signed_url: vid.src, filename: `video_${i + 1}.mp4` });
    });
  }

  const platformBadge = box.querySelector(".pill.pill-blue")?.textContent?.trim();
  return {
    ...(cachedVariant || {}),
    id: box.dataset.variant,
    platform: cachedVariant?.platform || platformBadge || "xiaohongshu",
    title,
    body,
    hashtags,
    theme,
    media_assets: mediaAssets,
  };
}

async function getVoicePresets() {
  if (_voicePresetsCache) return _voicePresetsCache;
  try {
    const res = await api("/api/v3/studio/voice-presets");
    const list = Array.isArray(res) ? res : res?.presets || res?.voices || [];
    if (list.length) {
      _voicePresetsCache = list;
      return list;
    }
  } catch {}
  return [
    { id: "zh-CN-XiaoxiaoNeural", name: "晓晓 (温暖亲切女声)", bgm_styles: ["warm_pad", "tech_pulse", "cinematic", "none"] },
    { id: "zh-CN-YunxiNeural", name: "云希 (科技解说男声)" },
    { id: "zh-CN-XiaoyiNeural", name: "晓伊 (灵动短视频女声)" },
    { id: "en-US-AriaNeural", name: "Aria (Global English Female)" },
  ];
}

async function openStoryboardEditorModal(variant, container) {
  const presets = await getVoicePresets();
  const initialScenes =
    Array.isArray(variant.script_scenes) && variant.script_scenes.length
      ? variant.script_scenes.map((s) => ({
          headline: s.headline || s.title || "",
          subline: s.subline || "",
          narration: s.narration || s.text || "",
          points: Array.isArray(s.points) ? s.points : [],
          duration: Number(s.duration || 3.0),
          motion: s.motion || "zoom_in",
        }))
      : [
          {
            headline: variant.title || "开场 3 秒高能钩子",
            subline: "痛点反差引入",
            narration: (variant.body || "").slice(0, 60) || "三秒看懂核心变化，这条内容建议先收藏。",
            points: ["核心数据对比", "行业效率跃升"],
            duration: 3.5,
            motion: "zoom_in",
          },
          {
            headline: "深度拆解与方法论",
            subline: "三步可复现路径",
            narration: (variant.body || "").slice(60, 140) || "从选题聚类、三角色审稿到多平台并发分发。",
            points: ["多源共振", "自动化渲染"],
            duration: 4.0,
            motion: "pan_left",
          },
          {
            headline: "总结与行动号召",
            subline: "关注获取完整模板",
            narration: "评论区留言关键词，直接领取同款工作流配置。",
            points: ["收藏复盘", "立即实操"],
            duration: 3.0,
            motion: "zoom_out",
          },
        ];

  let scenes = initialScenes.map((s) => ({ ...s }));

  const voiceOptionsHtml = presets
    .map((p) => {
      const id = typeof p === "string" ? p : p.id || p.voice_id || p.key || p.name;
      const label = typeof p === "string" ? p : p.name || p.label || id;
      return `<option value="${escapeHtml(id)}">${escapeHtml(label)}</option>`;
    })
    .join("");

  const renderModalContent = () => `
    <div class="form-grid">
      <div class="form-field">
        <label class="form-label">AI 配音音色 (Voice Preset)</label>
        <select id="sbVoicePreset">${voiceOptionsHtml}</select>
      </div>
      <div class="form-field">
        <label class="form-label">背景音乐风格 (BGM Style)</label>
        <select id="sbBgmStyle">
          <option value="warm_pad">温润氛围 (warm_pad)</option>
          <option value="tech_pulse">科技律动 (tech_pulse)</option>
          <option value="cinematic">电影史诗 (cinematic)</option>
          <option value="none">纯人声无 BGM (none)</option>
        </select>
      </div>
      <div class="form-field">
        <label class="form-label">语速倍率 (0.75 - 1.5)</label>
        <input type="number" id="sbSpeed" step="0.05" min="0.75" max="1.5" value="1.0" />
      </div>
      <div class="form-field" style="justify-content:flex-end;">
        <div class="btn-row">
          <label style="display:flex;align-items:center;gap:5px;font-size:12.5px;"><input type="checkbox" id="sbDucking" checked /> 自动人声压低 BGM</label>
          <label style="display:flex;align-items:center;gap:5px;font-size:12.5px;"><input type="checkbox" id="sbRerender" checked /> 立即重压制 MP4</label>
        </div>
      </div>
    </div>

    <div class="divider"></div>
    <div class="btn-row" style="justify-content:space-between;">
      <span class="form-label">🎞 分镜时间轴 (${scenes.length} 镜 · 总计 ${scenes.reduce((a, b) => a + Number(b.duration || 3), 0).toFixed(1)}s)</span>
      <button type="button" class="btn btn-secondary btn-sm" id="sbAddSceneBtn">+ 新增分镜</button>
    </div>

    <div class="timeline-track" id="sbTrack">
      ${scenes
        .map(
          (sc, idx) => `
        <div class="scene-card" data-scene-idx="${idx}">
          <div class="scene-badge">#${idx + 1}</div>
          <div style="display:flex;flex-direction:column;gap:6px;">
            <div class="form-grid" style="gap:8px;">
              <input type="text" class="sc-headline" value="${escapeHtml(sc.headline)}" placeholder="分镜主标题" />
              <input type="text" class="sc-subline" value="${escapeHtml(sc.subline)}" placeholder="副标题/字幕标签" />
            </div>
            <textarea class="sc-narration" rows="2" style="min-height:54px;" placeholder="配音口播旁白">${escapeHtml(sc.narration)}</textarea>
            <div class="btn-row">
              <label class="muted" style="font-size:11.5px;">运镜：</label>
              <select class="sc-motion" style="width:auto;padding:4px 8px;font-size:12px;">
                <option value="zoom_in" ${sc.motion === "zoom_in" ? "selected" : ""}>推进 (zoom_in)</option>
                <option value="zoom_out" ${sc.motion === "zoom_out" ? "selected" : ""}>拉远 (zoom_out)</option>
                <option value="pan_left" ${sc.motion === "pan_left" ? "selected" : ""}>左摇 (pan_left)</option>
                <option value="pan_right" ${sc.motion === "pan_right" ? "selected" : ""}>右摇 (pan_right)</option>
              </select>
              <label class="muted" style="font-size:11.5px;">时长(秒)：</label>
              <input type="number" class="sc-duration" step="0.5" min="1" max="15" value="${Number(sc.duration || 3)}" style="width:74px;padding:4px 7px;font-size:12px;" />
            </div>
          </div>
          <button type="button" class="btn btn-ghost btn-sm sc-del-btn" data-idx="${idx}" title="删除分镜">✕</button>
        </div>`
        )
        .join("")}
    </div>

    <div class="btn-row" style="margin-top:16px;">
      <button type="button" class="btn btn-primary" id="sbSaveSubmitBtn">💾 保存分镜时间轴并渲染</button>
      <button type="button" class="btn btn-secondary" id="sbCancelBtn">取消</button>
    </div>
  `;

  function collectScenesFromDom() {
    const bodyEl = document.getElementById("modalBody");
    if (!bodyEl) return scenes;
    const cards = Array.from(bodyEl.querySelectorAll(".scene-card"));
    return cards.map((card, i) => ({
      headline: card.querySelector(".sc-headline")?.value.trim() || `分镜 ${i + 1}`,
      subline: card.querySelector(".sc-subline")?.value.trim() || "",
      narration: card.querySelector(".sc-narration")?.value.trim() || "",
      points: scenes[i]?.points || [],
      duration: Math.max(1, Number(card.querySelector(".sc-duration")?.value) || 3.0),
      motion: card.querySelector(".sc-motion")?.value || "zoom_in",
    }));
  }

  function mountAndBind() {
    openModal(`🎞 分镜时间轴与音画编辑器 · ${variant.platform}`, renderModalContent());
    const bodyEl = document.getElementById("modalBody");
    if (!bodyEl) return;

    bodyEl.querySelector("#sbCancelBtn").onclick = closeModal;
    bodyEl.querySelector("#sbAddSceneBtn").onclick = () => {
      scenes = collectScenesFromDom();
      scenes.push({
        headline: `新增分镜 #${scenes.length + 1}`,
        subline: "补充要点",
        narration: "补充关键解读与案例演示。",
        points: [],
        duration: 3.0,
        motion: "pan_right",
      });
      mountAndBind();
    };
    bodyEl.querySelectorAll(".sc-del-btn").forEach((btn) => {
      btn.onclick = () => {
        scenes = collectScenesFromDom();
        if (scenes.length <= 1) {
          toast("至少保留 1 个分镜", "err");
          return;
        }
        scenes.splice(Number(btn.dataset.idx), 1);
        mountAndBind();
      };
    });

    bodyEl.querySelector("#sbSaveSubmitBtn").onclick = async () => {
      const saveBtn = bodyEl.querySelector("#sbSaveSubmitBtn");
      const updatedScenes = collectScenesFromDom();
      const voice_config = {
        voice_preset: bodyEl.querySelector("#sbVoicePreset")?.value || "zh-CN-XiaoxiaoNeural",
        bgm_style: bodyEl.querySelector("#sbBgmStyle")?.value || "warm_pad",
        speed: Number(bodyEl.querySelector("#sbSpeed")?.value) || 1.0,
        enable_bgm_ducking: Boolean(bodyEl.querySelector("#sbDucking")?.checked),
      };
      const rerender_video = Boolean(bodyEl.querySelector("#sbRerender")?.checked);

      saveBtn.disabled = true;
      saveBtn.textContent = "保存并渲染中...";
      try {
        await api(`/api/v3/studio/variants/${variant.id}/scenes`, {
          method: "PUT",
          body: {
            scenes: updatedScenes,
            voice_config,
            theme: variant.theme || "editorial_warm",
            rerender_video,
          },
        });
        toast("分镜时间轴与音画配置已保存！");
        closeModal();
        document.getElementById("btnRefreshView")?.click();
      } catch (err) {
        toast(`保存分镜失败：${err.message}`, "err");
        saveBtn.disabled = false;
        saveBtn.textContent = "💾 保存分镜时间轴并渲染";
      }
    };
  }

  mountAndBind();
}

function startSseProduce(container) {
  if (_activeEventSource) {
    try {
      _activeEventSource.close();
    } catch {}
    _activeEventSource = null;
  }

  const panel = container.querySelector("#v3SsePanel");
  const stepsEl = container.querySelector("#v3SseSteps");
  const flameEl = container.querySelector("#v3SseFlameMount");
  const sseBtn = container.querySelector("#btnStartSseProduce");
  if (!panel || !stepsEl) return;

  panel.classList.remove("hidden");
  stepsEl.innerHTML = `<div class="sse-step active">⚡ 正在建立 SSE 实时流式连接 (/api/v3/studio/produce-stream)...</div>`;
  if (flameEl) flameEl.innerHTML = "";
  if (sseBtn) {
    sseBtn.disabled = true;
    sseBtn.textContent = "⏳ SSE 流式生产中...";
  }

  const preset = container.querySelector("#facPreset")?.value || "cn_dual";
  let platforms = "xiaohongshu,douyin";
  let modalities = "image_cards,short_video";
  if (preset === "full") {
    platforms = "xiaohongshu,douyin,wechat_mp,x_twitter";
    modalities = "image_cards,short_video,long_article,thread";
  } else if (preset === "cards_only") {
    platforms = "xiaohongshu";
    modalities = "image_cards";
  } else if (preset === "video_dub") {
    platforms = "douyin";
    modalities = "short_video";
  }

  const params = new URLSearchParams();
  const clusterId = container.querySelector("#facCluster")?.value || "";
  if (clusterId) params.set("cluster_id", clusterId);
  params.set("target_language", container.querySelector("#facLang")?.value || "zh");
  params.set("theme", container.querySelector("#facTheme")?.value || "editorial_warm");
  params.set("platforms", platforms);
  params.set("modalities", modalities);
  const token = localStorage.getItem("omni_jwt_token") || "";
  if (token) params.set("token", token);

  const url = `/api/v3/studio/produce-stream?${params.toString()}`;
  const startedAt = Date.now();
  const stepLog = [];
  const flameNodes = [];

  const renderSteps = () => {
    stepsEl.innerHTML = stepLog
      .map(
        (s, idx) => `
        <div class="sse-step ${s.done ? "done" : idx === stepLog.length - 1 ? "active" : "done"}">
          <span>${s.done ? "✅" : "⚡"}</span>
          <span>${escapeHtml(s.text)}</span>
          ${s.elapsed_ms ? `<span class="mono muted">(${Math.round(s.elapsed_ms)}ms)</span>` : ""}
        </div>`
      )
      .join("");
  };

  const handlePayload = (rawData, eventType = "message") => {
    let payload = {};
    try {
      payload = typeof rawData === "string" ? JSON.parse(rawData) : rawData || {};
    } catch {
      payload = { message: String(rawData || "") };
    }

    const stage = payload.stage || payload.step || eventType;
    const msg = payload.message || payload.detail || payload.status || `阶段 ${stage}`;
    const pct = payload.progress !== undefined ? ` [${payload.progress}%]` : "";
    const elapsed = payload.elapsed_ms || Date.now() - startedAt;

    // Mark previous steps done
    stepLog.forEach((s) => {
      s.done = true;
    });

    const isFinal =
      eventType === "done" ||
      eventType === "complete" ||
      stage === "done" ||
      stage === "complete" ||
      payload.done === true;

    stepLog.push({
      text: `${msg}${pct}`,
      done: isFinal,
      elapsed_ms: elapsed,
    });
    renderSteps();

    if (Array.isArray(payload.dag_metrics?.nodes) && payload.dag_metrics.nodes.length) {
      if (flameEl) flameEl.innerHTML = renderDagFlameChart(payload.dag_metrics.nodes);
    } else if (!isFinal) {
      flameNodes.push({
        name: String(stage),
        start_ms: Math.max(0, elapsed - (payload.duration_ms || 120)),
        duration_ms: payload.duration_ms || Math.max(60, elapsed - (flameNodes[flameNodes.length - 1]?.end_ms || 0)),
        status: "done",
      });
    }

    if (isFinal) {
      if (flameEl && !flameEl.innerHTML && flameNodes.length) {
        flameEl.innerHTML = renderDagFlameChart(flameNodes);
      }
      try {
        _activeEventSource?.close();
      } catch {}
      _activeEventSource = null;
      if (sseBtn) {
        sseBtn.disabled = false;
        sseBtn.textContent = "⚡ SSE 实时流式生产";
      }
      toast("SSE 实时流式全模态生产完成！");
      _ctx.refreshGlobalHeader?.();
      setTimeout(() => {
        document.getElementById("btnRefreshView")?.click();
      }, 900);
    }
  };

  try {
    const es = new EventSource(url);
    _activeEventSource = es;

    ["stage", "step", "progress", "done", "complete"].forEach((evName) => {
      es.addEventListener(evName, (evt) => handlePayload(evt.data, evName));
    });
    es.onmessage = (evt) => handlePayload(evt.data, "message");

    es.onerror = () => {
      const hadFinal = stepLog.some((s) => s.done && /完成|done|complete/i.test(s.text));
      try {
        es.close();
      } catch {}
      _activeEventSource = null;
      if (sseBtn) {
        sseBtn.disabled = false;
        sseBtn.textContent = "⚡ SSE 实时流式生产";
      }
      if (!hadFinal) {
        stepLog.push({ text: "SSE 流连接结束（若已完成请刷新列表查看最新母稿）", done: true });
        renderSteps();
      }
    };
  } catch (err) {
    toast(`SSE 初始化失败：${err.message}`, "err");
    if (sseBtn) {
      sseBtn.disabled = false;
      sseBtn.textContent = "⚡ SSE 实时流式生产";
    }
  }
}

async function enhanceFactory(container) {
  const startBtn = container.querySelector("#btnStartProduce");
  if (!startBtn) return;

  // 1. Inject SSE Streaming Produce button & panel
  if (!container.querySelector("#btnStartSseProduce")) {
    const btnRow = startBtn.parentElement;
    if (btnRow) {
      const sseBtn = document.createElement("button");
      sseBtn.type = "button";
      sseBtn.id = "btnStartSseProduce";
      sseBtn.className = "btn btn-secondary";
      sseBtn.textContent = "⚡ SSE 实时流式生产";
      sseBtn.addEventListener("click", () => startSseProduce(container));
      startBtn.insertAdjacentElement("afterend", sseBtn);

      const ssePanel = document.createElement("div");
      ssePanel.id = "v3SsePanel";
      ssePanel.className = "sse-progress-panel hidden";
      ssePanel.innerHTML = `
        <div style="font-weight:700;font-size:12.5px;margin-bottom:6px;">⚡ SSE 实时流式 DAG 进度监视器</div>
        <div id="v3SseSteps"></div>
        <div id="v3SseFlameMount" style="margin-top:10px;"></div>
      `;
      btnRow.insertAdjacentElement("afterend", ssePanel);
    }
  }

  // 2. Enhance each .variant-box
  const boxes = Array.from(container.querySelectorAll(".variant-box")).filter(
    (b) => b.dataset.v3Enhanced !== "1"
  );
  if (!boxes.length) return;

  // Mark immediately to avoid re-entrant duplicate enhancement
  boxes.forEach((b) => {
    b.dataset.v3Enhanced = "1";
  });

  // Fetch masters once to enrich variant metadata (media_assets, script_scenes, etc.)
  const variantMap = new Map();
  try {
    const masters = await api("/api/content/masters");
    (masters || []).forEach((m) => {
      (m.variants || []).forEach((v) => variantMap.set(v.id, v));
    });
  } catch {}

  boxes.forEach((box) => {
    if (!document.body.contains(box)) return;
    const variantId = box.dataset.variant;
    const cachedVariant = variantMap.get(variantId) || null;

    const toolbar = document.createElement("div");
    toolbar.className = "v3-variant-bar";
    toolbar.style.cssText =
      "margin-top:12px;padding-top:10px;border-top:1px dashed var(--border-strong);display:flex;flex-wrap:wrap;align-items:center;gap:8px;";

    toolbar.innerHTML = `
      <span class="pill pill-warm" style="font-size:10.5px;">v3.0 Studio</span>
      <button type="button" class="btn btn-secondary btn-sm v3-phone-preview-btn">📱 真机仿真预览</button>
      <select class="v3-infographic-layout" style="width:auto;padding:4px 8px;font-size:12px;">
        <option value="comparison_chart">对比图表 (comparison_chart)</option>
        <option value="timeline_flow">时间轴流程 (timeline_flow)</option>
        <option value="hero_overlay">头图大字报 (hero_overlay)</option>
      </select>
      <button type="button" class="btn btn-secondary btn-sm v3-infographic-btn">📊 渲染信息图卡片</button>
      <button type="button" class="btn btn-secondary btn-sm v3-storyboard-btn">🎞 分镜时间轴编辑</button>
      <button type="button" class="btn btn-secondary btn-sm v3-compliance-btn">🛡 合规体检</button>
    `;

    const inlineCompResult = document.createElement("div");
    inlineCompResult.className = "v3-inline-compliance hidden";
    inlineCompResult.style.marginTop = "10px";

    box.appendChild(toolbar);
    box.appendChild(inlineCompResult);

    // 2a. Phone Simulator
    toolbar.querySelector(".v3-phone-preview-btn").onclick = () => {
      const liveVariant = readVariantFromBox(box, cachedVariant);
      openPhonePreview(liveVariant);
    };

    // 2b. Infographic Renderer
    toolbar.querySelector(".v3-infographic-btn").onclick = async (e) => {
      const btn = e.currentTarget;
      const layout = toolbar.querySelector(".v3-infographic-layout").value;
      const liveVariant = readVariantFromBox(box, cachedVariant);
      btn.disabled = true;
      btn.textContent = "渲染中...";
      try {
        const res = await api(`/api/v3/studio/variants/${variantId}/infographic`, {
          method: "POST",
          body: {
            layout,
            theme: liveVariant.theme || "editorial_warm",
            watermark_text: "@OmniMedia Studio",
            anti_dup: true,
          },
        });
        const imgUrl = res?.asset?.signed_url || res?.signed_url || res?.url || "";
        toast(`已渲染信息图卡片 (${layout})！`);
        if (imgUrl) {
          openModal(
            `📊 信息图卡片已生成 (${layout})`,
            `
              <img src="${escapeHtml(imgUrl)}" alt="infographic" style="width:100%;border-radius:10px;border:1px solid var(--border);" />
              <div class="mono muted" style="margin-top:8px;">抗去重指纹扰动: anti_dup=true · layout=${escapeHtml(layout)}</div>
            `
          );
        }
      } catch (err) {
        toast(`渲染信息图失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
        btn.textContent = "📊 渲染信息图卡片";
      }
    };

    // 2c. Storyboard Timeline Editor
    toolbar.querySelector(".v3-storyboard-btn").onclick = async () => {
      const liveVariant = readVariantFromBox(box, cachedVariant);
      await openStoryboardEditorModal(liveVariant, container);
    };

    // 2d. Inline Compliance Scan
    toolbar.querySelector(".v3-compliance-btn").onclick = async (e) => {
      const btn = e.currentTarget;
      const liveVariant = readVariantFromBox(box, cachedVariant);
      const fullText = `${liveVariant.title}\n${liveVariant.body}`.trim();
      btn.disabled = true;
      btn.textContent = "扫描中...";
      try {
        const res = await api("/api/v3/compliance/scan", {
          method: "POST",
          body: {
            text: fullText,
            platform: liveVariant.platform || "xiaohongshu",
            auto_fix: true,
          },
        });
        const hits = Array.isArray(res.hits) ? res.hits : [];
        const highlighted = res.highlighted_html || buildHighlightFallback(fullText, hits);
        inlineCompResult.classList.remove("hidden");
        inlineCompResult.innerHTML = `
          <div style="border:1px solid ${res.passed ? "var(--green)" : "var(--red)"};border-radius:10px;padding:10px 12px;background:var(--bg-card);">
            <div class="btn-row" style="justify-content:space-between;margin-bottom:8px;">
              <div class="btn-row">
                <span class="pill ${res.passed ? "pill-green" : "pill-red"}">${res.passed ? "✅ 合规通过" : "⚠ 发现风险词"}</span>
                <span class="pill pill-red">拦截 ${res.block_count ?? 0}</span>
                <span class="pill pill-amber">预警 ${res.warn_count ?? 0}</span>
              </div>
              <div class="btn-row">
                ${res.fixed_text ? `<button type="button" class="btn btn-green btn-sm v3-apply-fix-btn">✨ 一键应用安全替换</button>` : ""}
                <button type="button" class="btn btn-ghost btn-sm v3-close-comp-btn">收起</button>
              </div>
            </div>
            <div class="compliance-preview">${highlighted}</div>
          </div>
        `;
        inlineCompResult.querySelector(".v3-close-comp-btn")?.addEventListener("click", () => {
          inlineCompResult.classList.add("hidden");
        });
        inlineCompResult.querySelector(".v3-apply-fix-btn")?.addEventListener("click", () => {
          const lines = String(res.fixed_text || "").split("\n");
          const titleInput = box.querySelector(".var-title-input");
          const bodyInput = box.querySelector(".var-body-input");
          if (titleInput && lines.length) titleInput.value = lines[0];
          if (bodyInput && lines.length > 1) bodyInput.value = lines.slice(1).join("\n");
          toast("已将安全替换后的文案回填至编辑框，点击「保存编辑」即可持久化");
        });
      } catch (err) {
        toast(`合规体检失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
        btn.textContent = "🛡 合规体检";
      }
    };
  });
}

/* ============================================================================
 * View Enhancement 3: Pipelines Visual Drag-and-Drop DAG Canvas
 * ========================================================================== */
async function enhancePipelines(container) {
  if (!container.querySelector("#btnRunEngage")) return;
  if (container.querySelector('[data-v3-block="pipelines-dag"]')) return;

  const card = document.createElement("div");
  card.dataset.v3Block = "pipelines-dag";
  card.className = "card section-gap";
  card.innerHTML = `
    <div class="card-header">
      <div>
        <h2 class="card-title">🧩 可视化拖拽 DAG 管道编排画布 (v3.0 Flagship)</h2>
        <p class="card-desc">自由拖拽「信源 → 聚类 → 工厂 → 合规 → 账号」节点并点击端口拉出 SVG 贝塞尔连线，一键持久化为定时自动管道</p>
      </div>
    </div>
    <div id="v3DagCanvasHost"><div class="loading-box" style="padding:20px;">正在初始化 DAG 画布...</div></div>
  `;
  container.appendChild(card);

  const [pipelines, sources, accounts] = await Promise.all([
    api("/api/pipelines").catch(() => []),
    api("/api/sources").catch(() => []),
    api("/api/accounts").catch(() => []),
  ]);

  const host = card.querySelector("#v3DagCanvasHost");
  if (!host || !document.body.contains(host)) return;

  mountDagCanvas(host, {
    pipelines,
    sources,
    accounts,
    onSavePipeline: () => {
      document.getElementById("btnRefreshView")?.click();
    },
  });
}

/* ============================================================================
 * Lightweight MutationObserver Coordinator
 * ========================================================================== */
function runViewEnhancers() {
  const container = document.getElementById("viewContainer");
  if (!container) return;
  if (container.querySelector(".loading-box") && container.children.length === 1) return;

  enhanceOverview(container);
  enhanceFactory(container);
  enhancePipelines(container);
}

export function initV3Enhancements({ navigateTo, refreshGlobalHeader } = {}) {
  _ctx = {
    navigateTo: navigateTo || _ctx.navigateTo,
    refreshGlobalHeader: refreshGlobalHeader || _ctx.refreshGlobalHeader,
  };

  injectTopbarControls();

  initCommandPalette({
    navigateTo: _ctx.navigateTo,
    setTheme: applyTheme,
    openQuickProduce: async () => {
      if (typeof _ctx.navigateTo === "function") {
        await _ctx.navigateTo("factory");
      }
      setTimeout(() => {
        const btn = document.getElementById("btnStartSseProduce");
        if (btn) {
          btn.scrollIntoView({ behavior: "smooth", block: "center" });
          btn.click();
        }
      }, 260);
    },
  });

  if (_initialized) {
    runViewEnhancers();
    return;
  }
  _initialized = true;

  const container = document.getElementById("viewContainer");
  if (container) {
    let debounceTimer = null;
    const observer = new MutationObserver(() => {
      if (debounceTimer) clearTimeout(debounceTimer);
      debounceTimer = setTimeout(() => {
        runViewEnhancers();
      }, 45);
    });
    observer.observe(container, { childList: true, subtree: false });
  }

  // Initial pass in case current view is already mounted
  setTimeout(runViewEnhancers, 60);
}
