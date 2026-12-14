/**
 * OmniMedia Studio v4.0 — Apple SF Symbols–Inspired Inline SVG Icon System
 * & Authentic Social Platform Brand Badges.
 */

export const ICONS = {
  // 11 Studio Navigation Views
  studio_hub:
    '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><path d="M17.5 14v7M14 17.5h7"/>',
  overview:
    '<path d="M4 19h16"/><rect x="5" y="11" width="3.5" height="8" rx="1"/><rect x="10.25" y="7" width="3.5" height="12" rx="1"/><rect x="15.5" y="4" width="3.5" height="15" rx="1"/>',
  sources:
    '<circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8M3.6 15h16.8"/><path d="M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
  factory:
    '<path d="M12 3l2.2 4.8L19 10l-4.8 2.2L12 17l-2.2-4.8L5 10l4.8-2.2L12 3z"/><path d="M5 19l1-2 2-1-2-1-1-2-1 2-2 1 2 1 1 2z"/><path d="M19 18l.8-1.6L21.4 15.6l-1.6-.8L19 13.2l-.8 1.6-1.6.8 1.6.8.8 1.6z"/>',
  pipelines:
    '<circle cx="5.5" cy="6" r="2.5"/><circle cx="18.5" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M8 6h8M6.8 8.2L10.7 15.8M17.2 8.2L13.3 15.8"/>',
  calendar:
    '<rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M16 3v4M8 3v4M3 10h18"/><path d="M8 14h2M12 14h4M8 17.5h5"/>',
  intelligence:
    '<path d="M12 3l7.5 3.2v5.4c0 4.6-3.1 8.4-7.5 9.4-4.4-1-7.5-4.8-7.5-9.4V6.2L12 3z"/><path d="M9.5 12l1.8 1.8 3.6-3.8"/>',
  accounts:
    '<circle cx="9" cy="8.5" r="3"/><path d="M3.5 18.5c.6-3 2.8-4.5 5.5-4.5s4.9 1.5 5.5 4.5"/><circle cx="16.5" cy="9.5" r="2.2"/><path d="M16.5 14c1.9 0 3.5 1.1 4 3.5"/>',
  executors:
    '<rect x="4" y="4" width="16" height="6" rx="2"/><rect x="4" y="14" width="16" height="6" rx="2"/><path d="M8 7h.01M8 17h.01M12 7h4M12 17h4"/>',
  publish:
    '<path d="M21 3L10 14"/><path d="M21 3l-6.5 18-3.8-7.7L3 9.5 21 3z"/>',
  settings:
    '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v2.4M12 18.8v2.4M4.9 4.9l1.7 1.7M17.4 17.4l1.7 1.7M2.8 12h2.4M18.8 12h2.4M4.9 19.1l1.7-1.7M17.4 6.6l1.7-1.7"/>',

  // Action & Studio Craft Icons
  sparkles:
    '<path d="M12 3l1.9 4.7L18.6 9.6l-4.7 1.9L12 16.2l-1.9-4.7L5.4 9.6l4.7-1.9L12 3z"/><path d="M18.5 15.5l.9 2.1 2.1.9-2.1.9-.9 2.1-.9-2.1-2.1-.9 2.1-.9.9-2.1z"/>',
  radar:
    '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4"/><path d="M12 12l6.2-6.2"/>',
  shield:
    '<path d="M12 3l7.5 3v5.5c0 4.6-3.1 8.4-7.5 9.5-4.4-1.1-7.5-4.9-7.5-9.5V6L12 3z"/>',
  rocket:
    '<path d="M14.5 9.5l-5 5"/><path d="M12 3c4.5.3 8.7 4.5 9 9-2.3 2.5-5.6 4.4-9.2 5L7 12.2C7.6 8.6 9.5 5.3 12 3z"/><path d="M7 12.2l-3.2 1.2L5 17l3.6 1.2 1.2-3.2"/><circle cx="15" cy="9" r="1.2"/>',
  download:
    '<path d="M12 4v11"/><path d="M7.5 11.5L12 16l4.5-4.5"/><path d="M4 19h16"/>',
  bell:
    '<path d="M6.5 16.5h11l-1.4-2.3V10a4.1 4.1 0 1 0-8.2 0v4.2l-1.4 2.3z"/><path d="M10 19.5a2.2 2.2 0 0 0 4 0"/>',
  globe:
    '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c2.8 2.6 4.2 5.6 4.2 9s-1.4 6.4-4.2 9c-2.8-2.6-4.2-5.6-4.2-9s1.4-6.4 4.2-9z"/>',
  keyboard:
    '<rect x="2.5" y="6" width="19" height="12" rx="2.5"/><path d="M6.5 10h.01M10 10h.01M13.5 10h.01M17 10h.01M7.5 14h9"/>',
  sun:
    '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.9 19.1l1.6-1.6M17.5 6.5l1.6-1.6"/>',
  ocean:
    '<path d="M3 9c2-1.8 4-1.8 6 0s4 1.8 6 0 4-1.8 6 0"/><path d="M3 14.5c2-1.8 4-1.8 6 0s4 1.8 6 0 4-1.8 6 0"/><path d="M5 19.5c1.8-1.4 3.5-1.4 5.2 0s3.5 1.4 5.2 0 2.6-1 3.6-.5"/>',
  moon:
    '<path d="M20 14.5A8 8 0 0 1 9.5 4a8.2 8.2 0 1 0 10.5 10.5z"/>',
  book:
    '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v16.5H6.5A2.5 2.5 0 0 0 4 21V5.5z"/><path d="M4 19a2.5 2.5 0 0 1 2.5-2.5H20"/><path d="M9 7.5h6"/>',
  check:
    '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  bolt:
    '<path d="M13 2.5L4.5 13.5h6.5L10 21.5l9.5-11h-6.5L13 2.5z"/>',
  wand:
    '<path d="M4 20L15.5 8.5"/><path d="M13.5 6.5l4 4"/><path d="M17 3v3M21 7h-3M9 3l.7 1.8L11.5 5.5l-1.8.7L9 8l-.7-1.8L6.5 5.5l1.8-.7L9 3z"/>',
  chart:
    '<path d="M3.5 19.5h17"/><path d="M5.5 15l4-4.5 3.5 3 5.5-7"/><path d="M15.5 6.5h3v3"/>',
  wrench:
    '<path d="M14.7 6.3a4.5 4.5 0 0 0-5.8 5.8L4 17a1.8 1.8 0 0 0 2.6 2.6l4.9-4.9a4.5 4.5 0 0 0 5.8-5.8l-2.6 2.6-2.6-2.6 2.6-2.6z"/>',
  play:
    '<polygon points="7,5 19,12 7,19"/>',
  zip:
    '<rect x="4" y="3" width="16" height="18" rx="2.5"/><path d="M12 3v18M10 7h4M10 11h4M10 15h4"/>',
  calendar_ai:
    '<rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M16 3v4M8 3v4M3 10h18"/><path d="M12 12.2l1.1 2.4 2.4 1.1-2.4 1.1-1.1 2.4-1.1-2.4-2.4-1.1 2.4-1.1 1.1-2.4z"/>',
  trophy:
    '<path d="M7 4h10v5a5 5 0 0 1-10 0V4z"/><path d="M7 6H4.5a2 2 0 0 0 0 4H7M17 6h2.5a2 2 0 0 1 0 4H17"/><path d="M12 14v5M8.5 19h7"/>',
  alert:
    '<path d="M12 3.5L21 19.5H3L12 3.5z"/><path d="M12 9.5v4.5M12 16.8h.01"/>',
  refresh:
    '<path d="M20 11a8 8 0 1 0-2.3 5.6"/><path d="M20 4.5V11h-6.5"/>',
  search:
    '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.8-3.8"/>',
};

function _escapeAttr(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/**
 * Render an Apple SF Symbols–style inline SVG icon.
 * @param {string} name Icon key from ICONS
 * @param {{ size?: number, className?: string }} [options]
 * @returns {string}
 */
export function renderIcon(name, { size = 18, className = "" } = {}) {
  const safeSize = Number.isFinite(Number(size)) ? Math.max(10, Number(size)) : 18;
  const body = ICONS[name] || ICONS.sparkles;
  const cls = className ? ` class="${_escapeAttr(className)}"` : "";
  return (
    `<svg${cls} width="${safeSize}" height="${safeSize}" viewBox="0 0 24 24" ` +
    `fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" ` +
    `stroke-linejoin="round" aria-hidden="true">${body}</svg>`
  );
}

export const PLATFORM_META = {
  xiaohongshu: {
    label: "小红书",
    enLabel: "RedNote",
    color: "#FF2442",
    softBg: "rgba(255, 36, 66, 0.11)",
    short: "XHS",
  },
  douyin: {
    label: "抖音",
    enLabel: "Douyin",
    color: "#FE2C55",
    softBg: "rgba(22, 24, 35, 0.08)",
    short: "DY",
  },
  wechat_mp: {
    label: "微信公众号",
    enLabel: "WeChat MP",
    color: "#07C160",
    softBg: "rgba(7, 193, 96, 0.12)",
    short: "WX",
  },
  bilibili: {
    label: "Bilibili",
    enLabel: "Bilibili",
    color: "#FB7299",
    softBg: "rgba(251, 114, 153, 0.13)",
    short: "B站",
  },
  x_twitter: {
    label: "X (Twitter)",
    enLabel: "X / Twitter",
    color: "#0F1419",
    softBg: "rgba(15, 20, 25, 0.08)",
    short: "X",
  },
  youtube: {
    label: "YouTube",
    enLabel: "YouTube",
    color: "#FF0033",
    softBg: "rgba(255, 0, 51, 0.11)",
    short: "YT",
  },
};

const PLATFORM_ALIASES = {
  xhs: "xiaohongshu",
  rednote: "xiaohongshu",
  tiktok: "douyin",
  wechat: "wechat_mp",
  mp: "wechat_mp",
  bili: "bilibili",
  x: "x_twitter",
  twitter: "x_twitter",
  yt: "youtube",
  youtube_shorts: "youtube",
};

/**
 * Resolve normalized platform key and render a brand-tinted pill badge.
 * @param {string} platform
 * @param {{ lang?: string, compact?: boolean }} [options]
 * @returns {string}
 */
export function renderPlatformBadge(platform, { lang = "zh", compact = false } = {}) {
  const raw = String(platform || "xiaohongshu").trim().toLowerCase();
  const key = PLATFORM_META[raw] ? raw : PLATFORM_ALIASES[raw] || raw;
  const meta = PLATFORM_META[key];
  if (!meta) {
    const label = _escapeAttr(platform || "Platform");
    return `<span class="platform-badge" data-platform="${_escapeAttr(key)}"><span class="platform-badge-dot"></span>${label}</span>`;
  }
  const text = compact ? meta.short : lang === "en" ? meta.enLabel : meta.label;
  return `<span class="platform-badge" data-platform="${key}"><span class="platform-badge-dot"></span>${_escapeAttr(text)}</span>`;
}
