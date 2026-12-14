/**
 * OmniMedia Studio v3.0 — Realistic Multi-Platform Phone Simulator & Anti-Occlusion Safe-Zone Preview.
 * Supports live switching between Xiaohongshu (3:4 carousel), Douyin (9:16 + red safe-zone overlay),
 * and WeChat MP (editorial long-form reader).
 */
import { escapeHtml, openModal } from "../api.js";

function inferMode(platform = "") {
  const p = String(platform || "").toLowerCase();
  if (p.includes("douyin") || p.includes("tiktok") || p.includes("shorts") || p.includes("reel")) {
    return "douyin";
  }
  if (p.includes("wechat") || p.includes("zhihu") || p.includes("medium") || p.includes("substack")) {
    return "wechat_mp";
  }
  return "xiaohongshu";
}

function getAssets(variant = {}) {
  const assets = Array.isArray(variant.media_assets) ? variant.media_assets : [];
  const images = assets.filter((a) => a && a.kind !== "video" && a.kind !== "video_dub" && (a.signed_url || a.url));
  const videos = assets.filter((a) => a && (a.kind === "video" || a.kind === "video_dub") && (a.signed_url || a.url));
  return { images, videos };
}

function formatHashtags(tags) {
  if (!Array.isArray(tags)) return [];
  return tags
    .map((t) => String(t || "").trim())
    .filter(Boolean)
    .map((t) => (t.startsWith("#") ? t : `#${t}`));
}

function renderXiaohongshuScreen(variant, slideIndex = 0) {
  const { images } = getAssets(variant);
  const title = variant.title || "未命名图文笔记";
  const body = variant.body || "";
  const tags = formatHashtags(variant.hashtags);
  const total = Math.max(1, images.length);
  const safeIdx = ((slideIndex % total) + total) % total;
  const activeImg = images[safeIdx];

  const slideVisual = activeImg
    ? `<img src="${escapeHtml(activeImg.signed_url || activeImg.url)}" alt="slide ${safeIdx + 1}" style="width:100%;height:100%;object-fit:cover;display:block;" />`
    : `
      <div style="width:100%;height:100%;background:linear-gradient(145deg,#F6ECE0 0%,#E8D5C4 100%);color:#1F1A17;padding:24px 20px;display:flex;flex-direction:column;justify-content:space-between;">
        <span style="font-size:10px;font-weight:800;letter-spacing:0.12em;color:#C4532D;">OMNIMEDIA 3:4 CARD</span>
        <div style="font-family:var(--font-serif);font-size:20px;font-weight:800;line-height:1.35;">${escapeHtml(title)}</div>
        <div style="font-size:11px;color:#5C524B;line-height:1.5;">${escapeHtml(body.slice(0, 110))}${body.length > 110 ? "…" : ""}</div>
      </div>
    `;

  const dots =
    total > 1
      ? `<div style="display:flex;justify-content:center;gap:5px;padding:7px 0;background:var(--bg-card);">
          ${Array.from({ length: total })
            .map(
              (_, i) =>
                `<span style="width:${i === safeIdx ? "14px" : "6px"};height:6px;border-radius:99px;background:${i === safeIdx ? "#FF2442" : "var(--border-strong)"};transition:all 0.15s;"></span>`
            )
            .join("")}
         </div>`
      : "";

  return `
    <div class="phone-screen" style="display:flex;flex-direction:column;">
      <div style="display:flex;align-items:center;justify-content:space-between;padding:8px 12px;border-bottom:1px solid var(--border);font-size:12px;">
        <div style="display:flex;align-items:center;gap:7px;">
          <span style="width:22px;height:22px;border-radius:50%;background:var(--accent);color:#fff;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:800;">OM</span>
          <strong>OmniMedia 精选</strong>
        </div>
        <span style="padding:2px 9px;border-radius:99px;border:1px solid #FF2442;color:#FF2442;font-size:11px;font-weight:700;">+ 关注</span>
      </div>

      <div style="position:relative;width:100%;aspect-ratio:3/4;background:#1A1816;overflow:hidden;flex-shrink:0;">
        ${slideVisual}
        <span style="position:absolute;top:10px;right:10px;background:rgba(0,0,0,0.58);color:#fff;font-size:10.5px;padding:2px 8px;border-radius:99px;font-family:var(--font-mono);">${safeIdx + 1}/${total}</span>
        ${
          total > 1
            ? `
            <button type="button" id="phoneCarouselPrev" aria-label="上一张"
              style="position:absolute;left:8px;top:50%;transform:translateY(-50%);width:28px;height:28px;border-radius:50%;border:none;background:rgba(0,0,0,0.5);color:#fff;cursor:pointer;font-size:14px;">‹</button>
            <button type="button" id="phoneCarouselNext" aria-label="下一张"
              style="position:absolute;right:8px;top:50%;transform:translateY(-50%);width:28px;height:28px;border-radius:50%;border:none;background:rgba(0,0,0,0.5);color:#fff;cursor:pointer;font-size:14px;">›</button>
          `
            : ""
        }
      </div>
      ${dots}

      <div style="padding:10px 13px 16px;flex:1;">
        <div style="font-size:14.5px;font-weight:800;line-height:1.4;color:var(--ink-primary);">${escapeHtml(title)}</div>
        <div style="font-size:12.5px;line-height:1.65;color:var(--ink-secondary);margin-top:6px;white-space:pre-wrap;">${escapeHtml(body)}</div>
        ${
          tags.length
            ? `<div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:5px;">
                ${tags.map((t) => `<span style="color:#2563EB;font-size:12px;font-weight:600;">${escapeHtml(t)}</span>`).join("")}
               </div>`
            : ""
        }
        <div style="margin-top:10px;font-size:10.5px;color:var(--ink-muted);">发布于刚刚 · 3:4 杂志图文仿真</div>
      </div>

      <div style="position:sticky;bottom:0;background:var(--bg-card);border-top:1px solid var(--border);padding:8px 12px;display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:11.5px;">
        <div style="flex:1;background:var(--bg-subtle);border-radius:99px;padding:5px 10px;color:var(--ink-muted);font-size:11px;">说点什么...</div>
        <span>❤️ 1.2k</span>
        <span>⭐ 648</span>
        <span>💬 92</span>
      </div>
    </div>
  `;
}

function renderDouyinScreen(variant, showSafeZone = true) {
  const { images, videos } = getAssets(variant);
  const title = variant.title || "9:16 沉浸式短视频预览";
  const body = variant.body || "";
  const tags = formatHashtags(variant.hashtags);
  const video = videos[0];
  const posterImg = images[0];

  const mediaStage = video
    ? `<video src="${escapeHtml(video.signed_url || video.url)}" controls playsinline loop style="width:100%;height:100%;object-fit:cover;display:block;"></video>`
    : posterImg
      ? `<img src="${escapeHtml(posterImg.signed_url || posterImg.url)}" alt="vertical preview" style="width:100%;height:100%;object-fit:cover;display:block;" />`
      : `
        <div style="width:100%;height:100%;background:radial-gradient(circle at 30% 25%, #2D2638 0%, #0D0F16 70%);display:flex;flex-direction:column;justify-content:center;align-items:center;padding:32px 26px;text-align:center;">
          <div style="font-size:11px;letter-spacing:0.14em;color:#E27147;font-weight:800;margin-bottom:12px;">9:16 VERTICAL STUDIO</div>
          <div style="font-family:var(--font-serif);font-size:21px;font-weight:800;color:#fff;line-height:1.4;">${escapeHtml(title)}</div>
          <div style="font-size:12px;color:rgba(255,255,255,0.72);margin-top:12px;line-height:1.6;">${escapeHtml(body.slice(0, 120))}${body.length > 120 ? "…" : ""}</div>
        </div>
      `;

  return `
    <div class="phone-screen immersive">
      <div style="position:absolute;inset:0;">${mediaStage}</div>

      <!-- Top Douyin Navigation Bar -->
      <div style="position:absolute;top:12px;left:0;right:0;z-index:8;display:flex;justify-content:center;gap:18px;font-size:13px;font-weight:700;text-shadow:0 1px 4px rgba(0,0,0,0.75);pointer-events:none;">
        <span style="opacity:0.65;">关注</span>
        <span style="border-bottom:2px solid #fff;padding-bottom:2px;">推荐</span>
      </div>

      <!-- Right-side Interaction Icons -->
      <div style="position:absolute;right:10px;bottom:108px;z-index:10;display:flex;flex-direction:column;align-items:center;gap:14px;text-shadow:0 1px 4px rgba(0,0,0,0.8);pointer-events:none;">
        <div style="width:38px;height:38px;border-radius:50%;border:2px solid #fff;background:var(--accent);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12px;">OM</div>
        <div style="text-align:center;"><div style="font-size:20px;">❤️</div><div style="font-size:10px;">4.8w</div></div>
        <div style="text-align:center;"><div style="font-size:20px;">💬</div><div style="font-size:10px;">1.1k</div></div>
        <div style="text-align:center;"><div style="font-size:20px;">⭐</div><div style="font-size:10px;">6.3k</div></div>
        <div style="text-align:center;"><div style="font-size:20px;">↗</div><div style="font-size:10px;">890</div></div>
      </div>

      <!-- Bottom Caption -->
      <div style="position:absolute;left:12px;right:62px;bottom:14px;z-index:10;background:linear-gradient(0deg,rgba(0,0,0,0.72),rgba(0,0,0,0));padding-top:16px;pointer-events:none;">
        <div style="font-weight:800;font-size:13px;">@OmniMedia主笔</div>
        <div style="font-size:12px;line-height:1.45;margin-top:4px;color:rgba(255,255,255,0.95);">${escapeHtml(title)}</div>
        <div style="font-size:11px;color:#93C5FD;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(tags.slice(0, 4).join(" "))}</div>
        <div style="font-size:10px;color:rgba(255,255,255,0.72);margin-top:5px;">♪ 原声 - OmniMedia Studio AI 配音</div>
      </div>

      <!-- Anti-Occlusion Red Safety-Zone Overlay -->
      <div class="safe-zone-overlay ${showSafeZone ? "" : "hidden"}" id="phoneSafeZoneOverlay">
        <div class="safe-zone-top">顶部状态栏与推荐 Tab 遮挡区 (11%)</div>
        <div class="safe-zone-right">右侧互动按钮遮挡区 (18%)</div>
        <div class="safe-zone-bottom">底部标题 / 字幕 / 进度条遮挡区 (22%)</div>
      </div>
    </div>
  `;
}

function renderWechatMpScreen(variant) {
  const { images } = getAssets(variant);
  const title = variant.title || "微信公众号深度长文";
  const body = variant.body || "";
  const tags = formatHashtags(variant.hashtags);
  const paragraphs = body
    .split(/\n+/)
    .map((p) => p.trim())
    .filter(Boolean);

  return `
    <div class="phone-screen" style="background:var(--bg-card);padding:16px 16px 24px;">
      <div style="font-family:var(--font-serif);font-size:18px;font-weight:800;line-height:1.4;color:var(--ink-primary);">${escapeHtml(title)}</div>
      <div style="display:flex;align-items:center;gap:8px;margin-top:8px;font-size:11.5px;color:var(--ink-muted);">
        <span style="color:#576B95;font-weight:700;">OmniMedia 深度观察</span>
        <span>原创</span>
        <span>刚刚</span>
      </div>
      <div class="divider"></div>
      ${
        images[0]
          ? `<img src="${escapeHtml(images[0].signed_url || images[0].url)}" alt="article hero" style="width:100%;border-radius:8px;margin-bottom:12px;display:block;" />`
          : ""
      }
      <article style="font-size:13.5px;line-height:1.85;color:var(--ink-primary);">
        ${
          paragraphs.length
            ? paragraphs.map((p) => `<p style="margin:0 0 12px;text-align:justify;">${escapeHtml(p)}</p>`).join("")
            : `<p class="muted">暂无正文内容</p>`
        }
      </article>
      ${
        tags.length
          ? `<div style="margin-top:12px;display:flex;flex-wrap:wrap;gap:6px;">
              ${tags.map((t) => `<span class="pill pill-neutral">${escapeHtml(t)}</span>`).join("")}
             </div>`
          : ""
      }
      <div class="divider"></div>
      <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--ink-muted);">
        <span>阅读 1.8万</span>
        <span>👍 386 · ✨ 在看 142</span>
      </div>
    </div>
  `;
}

/**
 * Pure HTML builder for the phone frame simulator.
 */
export function renderPhonePreviewHtml(variant = {}, mode = "xiaohongshu", showSafeZone = false, slideIndex = 0) {
  const safeMode = ["xiaohongshu", "douyin", "wechat_mp"].includes(mode) ? mode : inferMode(variant.platform);
  let screenHtml = "";
  if (safeMode === "douyin") {
    screenHtml = renderDouyinScreen(variant, showSafeZone);
  } else if (safeMode === "wechat_mp") {
    screenHtml = renderWechatMpScreen(variant);
  } else {
    screenHtml = renderXiaohongshuScreen(variant, slideIndex);
  }

  return `
    <div class="phone-frame" data-mode="${escapeHtml(safeMode)}">
      <div class="phone-notch"></div>
      ${screenHtml}
    </div>
  `;
}

/**
 * Opens an interactive multi-platform phone preview modal with live mode switch,
 * Xiaohongshu carousel swipe controls, and Douyin red anti-occlusion safe-zone toggle.
 */
export function openPhonePreview(variant = {}) {
  let activeMode = inferMode(variant.platform);
  let showSafeZone = activeMode === "douyin";
  let slideIndex = 0;

  const buildShell = () => `
    <div class="phone-sim-shell">
      <div class="btn-row" style="justify-content:center;width:100%;">
        <button type="button" class="btn btn-sm ${activeMode === "xiaohongshu" ? "btn-primary" : "btn-secondary"} phone-mode-btn" data-mode="xiaohongshu">📕 小红书 3:4 轮播</button>
        <button type="button" class="btn btn-sm ${activeMode === "douyin" ? "btn-primary" : "btn-secondary"} phone-mode-btn" data-mode="douyin">🎬 抖音 9:16 沉浸</button>
        <button type="button" class="btn btn-sm ${activeMode === "wechat_mp" ? "btn-primary" : "btn-secondary"} phone-mode-btn" data-mode="wechat_mp">📰 公众号长文</button>
        <button type="button" id="toggleSafeZoneBtn" class="btn btn-sm ${showSafeZone ? "btn-danger" : "btn-secondary"}">
          ${showSafeZone ? "🛡 隐藏防遮挡红线区" : "🛡 显示抖音防遮挡安全区"}
        </button>
      </div>
      <div id="phoneFrameMount">
        ${renderPhonePreviewHtml(variant, activeMode, showSafeZone, slideIndex)}
      </div>
      <div class="muted" style="text-align:center;">
        提示：在「抖音 9:16 沉浸」模式下开启安全区红线，可检查字幕与关键卖点是否被顶部推荐栏、右侧互动按钮或底部文案遮挡。
      </div>
    </div>
  `;

  openModal(`📱 真机平台仿真预览 · ${variant.platform || "multi-platform"}`, buildShell());

  const bindEvents = () => {
    const bodyEl = document.getElementById("modalBody");
    if (!bodyEl) return;

    const rerenderFrame = () => {
      const mount = bodyEl.querySelector("#phoneFrameMount");
      if (mount) {
        mount.innerHTML = renderPhonePreviewHtml(variant, activeMode, showSafeZone, slideIndex);
      }
      bodyEl.querySelectorAll(".phone-mode-btn").forEach((btn) => {
        const isAct = btn.dataset.mode === activeMode;
        btn.classList.toggle("btn-primary", isAct);
        btn.classList.toggle("btn-secondary", !isAct);
      });
      const safeBtn = bodyEl.querySelector("#toggleSafeZoneBtn");
      if (safeBtn) {
        safeBtn.classList.toggle("btn-danger", showSafeZone);
        safeBtn.classList.toggle("btn-secondary", !showSafeZone);
        safeBtn.textContent = showSafeZone ? "🛡 隐藏防遮挡红线区" : "🛡 显示抖音防遮挡安全区";
      }
      bindCarousel();
    };

    const bindCarousel = () => {
      const prevBtn = bodyEl.querySelector("#phoneCarouselPrev");
      const nextBtn = bodyEl.querySelector("#phoneCarouselNext");
      if (prevBtn) {
        prevBtn.onclick = () => {
          slideIndex -= 1;
          rerenderFrame();
        };
      }
      if (nextBtn) {
        nextBtn.onclick = () => {
          slideIndex += 1;
          rerenderFrame();
        };
      }
    };

    bodyEl.querySelectorAll(".phone-mode-btn").forEach((btn) => {
      btn.onclick = () => {
        activeMode = btn.dataset.mode;
        if (activeMode === "douyin" && !showSafeZone) {
          showSafeZone = true;
        }
        rerenderFrame();
      };
    });

    const safeBtn = bodyEl.querySelector("#toggleSafeZoneBtn");
    if (safeBtn) {
      safeBtn.onclick = () => {
        if (activeMode !== "douyin") {
          activeMode = "douyin";
          showSafeZone = true;
        } else {
          showSafeZone = !showSafeZone;
        }
        rerenderFrame();
      };
    }

    bindCarousel();
  };

  bindEvents();
}
