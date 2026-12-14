/**
 * OmniMedia Studio v4.0 — Pure SVG 6-Axis Viral Radar Chart & Dynamic Score Ring.
 * Zero external dependencies; theme-aware across Prism, Ocean, Midnight & Editorial themes.
 */
import { escapeHtml } from "../api.js";

let _uidSeq = 0;
function nextUid(prefix) {
  _uidSeq += 1;
  return `${prefix}_${_uidSeq}_${Math.random().toString(36).slice(2, 6)}`;
}

const AXES = [
  { key: "hook_curiosity", label: "钩子好奇", short: "钩子" },
  { key: "data_density", label: "数据密度", short: "数据" },
  { key: "readability", label: "可读节奏", short: "节奏" },
  { key: "platform_fit", label: "平台契合", short: "契合" },
  { key: "compliance_safety", label: "合规安全", short: "合规" },
  { key: "emotional_resonance", label: "情绪共鸣", short: "共鸣" },
];

function clampScore(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, Math.round(n)));
}

function resolveScoreColor(score, explicitColor = "") {
  if (explicitColor) return explicitColor;
  if (score >= 85) return "#10B981"; // Emerald
  if (score >= 75) return "#2563EB"; // Cobalt
  if (score >= 60) return "#F59E0B"; // Amber
  return "#F43F5E"; // Rose
}

function resolveScoreBg(score) {
  if (score >= 85) return "rgba(16, 185, 129, 0.14)";
  if (score >= 75) return "rgba(37, 99, 235, 0.14)";
  if (score >= 60) return "rgba(245, 158, 11, 0.16)";
  return "rgba(244, 63, 94, 0.15)";
}

function deriveGrade(score) {
  if (score >= 92) return "S";
  if (score >= 85) return "A+";
  if (score >= 78) return "A";
  if (score >= 70) return "B+";
  if (score >= 60) return "B";
  return "C";
}

function normalizeDimensions(dimensions) {
  const src = dimensions && typeof dimensions === "object" ? dimensions : {};
  return AXES.map((axis, idx) => {
    let raw = src[axis.key];
    if (raw === undefined && Array.isArray(dimensions)) {
      const item = dimensions.find((d) => d?.key === axis.key) || dimensions[idx];
      raw = typeof item === "number" ? item : item?.score ?? item?.value ?? 0;
    }
    return {
      ...axis,
      value: clampScore(raw),
    };
  });
}

/**
 * Pure zero-dependency crisp SVG 6-axis hexagonal radar chart.
 *
 * @param {Record<string, number>} dimensions
 * @param {{ size?: number, accentColor?: string, title?: string }} [options]
 * @returns {string} HTML/SVG markup
 */
export function renderRadarChart(
  dimensions = {},
  { size = 260, accentColor = "var(--accent)", title = "" } = {}
) {
  const items = normalizeDimensions(dimensions);
  const coreSize = Math.max(180, Number(size) || 260);
  const padX = 86;
  const padTop = title ? 56 : 42;
  const padBottom = 44;
  const W = coreSize + padX * 2;
  const H = coreSize + padTop + padBottom;
  const cx = W / 2;
  const cy = padTop + coreSize / 2;
  const radius = coreSize * 0.44;

  const gradId = nextUid("radarFill");
  const glowId = nextUid("radarGlow");

  const pointAt = (axisIdx, ratio) => {
    const angle = (-90 + axisIdx * 60) * (Math.PI / 180);
    return {
      x: cx + Math.cos(angle) * radius * ratio,
      y: cy + Math.sin(angle) * radius * ratio,
      angle,
    };
  };

  // Concentric hexagonal rings at 25%, 50%, 75%, 100%
  const ringLevels = [1.0, 0.75, 0.5, 0.25];
  const ringsSvg = ringLevels
    .map((lvl, idx) => {
      const pts = items
        .map((_, i) => {
          const p = pointAt(i, lvl);
          return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
        })
        .join(" ");
      const isOuter = idx === 0;
      const fill = idx % 2 === 0 ? "var(--bg-subtle)" : "transparent";
      const fillOpacity = idx % 2 === 0 ? "0.55" : "0";
      const topPt = pointAt(0, lvl);
      return `
        <polygon points="${pts}"
                 fill="${fill}" fill-opacity="${fillOpacity}"
                 stroke="${isOuter ? "var(--border-strong)" : "var(--border)"}"
                 stroke-width="${isOuter ? "1.4" : "1"}"
                 stroke-dasharray="${isOuter ? "" : "3 3"}" />
        <text x="${(topPt.x + 5).toFixed(1)}" y="${(topPt.y + 3).toFixed(1)}"
              fill="var(--ink-muted)" font-size="9.5" font-family="var(--font-mono)"
              style="font-variant-numeric:tabular-nums;">${Math.round(lvl * 100)}</text>
      `;
    })
    .join("");

  // Radial spoke axes
  const spokesSvg = items
    .map((_, i) => {
      const p = pointAt(i, 1);
      return `<line x1="${cx.toFixed(1)}" y1="${cy.toFixed(1)}" x2="${p.x.toFixed(1)}" y2="${p.y.toFixed(1)}"
                    stroke="var(--border)" stroke-width="1" />`;
    })
    .join("");

  // Data polygon & luminous corner dots
  const dataPoints = items.map((item, i) => ({
    ...item,
    ...pointAt(i, Math.max(0.06, item.value / 100)),
  }));
  const polygonPts = dataPoints.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");

  const dotsSvg = dataPoints
    .map((p) => {
      const dotColor = resolveScoreColor(p.value, "");
      return `
        <g>
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="8" fill="${dotColor}" fill-opacity="0.22" />
          <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4.3"
                  fill="${dotColor}" stroke="var(--bg-card)" stroke-width="2">
            <title>${escapeHtml(p.label)}: ${p.value} / 100</title>
          </circle>
        </g>
      `;
    })
    .join("");

  // Outer axis labels & crisp numeric score pills
  const labelsSvg = items
    .map((item, i) => {
      const p = pointAt(i, 1.24);
      const cos = Math.cos(p.angle);
      const sin = Math.sin(p.angle);
      let anchor = "middle";
      let dx = 0;
      if (cos > 0.25) {
        anchor = "start";
        dx = 6;
      } else if (cos < -0.25) {
        anchor = "end";
        dx = -6;
      }
      const dy = sin < -0.5 ? -8 : sin > 0.5 ? 10 : 2;
      const lx = p.x + dx;
      const ly = p.y + dy;
      const scoreColor = resolveScoreColor(item.value);
      const badgeBg = resolveScoreBg(item.value);
      const badgeW = 34;
      const badgeH = 16;
      const badgeX =
        anchor === "middle"
          ? lx - badgeW / 2
          : anchor === "start"
            ? lx
            : lx - badgeW;
      const badgeY = ly + 5;

      return `
        <g>
          <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}"
                fill="var(--ink-primary)" font-size="12" font-weight="700"
                font-family="var(--font-sans)">${escapeHtml(item.label)}</text>
          <rect x="${badgeX.toFixed(1)}" y="${badgeY.toFixed(1)}" width="${badgeW}" height="${badgeH}" rx="8"
                fill="${badgeBg}" stroke="${scoreColor}" stroke-opacity="0.35" stroke-width="0.9" />
          <text x="${(badgeX + badgeW / 2).toFixed(1)}" y="${(badgeY + 11.5).toFixed(1)}" text-anchor="middle"
                fill="${scoreColor}" font-size="10.5" font-weight="800"
                font-family="var(--font-mono)" style="font-variant-numeric:tabular-nums;">${item.value}</text>
        </g>
      `;
    })
    .join("");

  return `
    <div class="svg-chart-wrap" style="max-width:${W}px;margin:0 auto;">
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escapeHtml(title || "6 轴爆款潜力雷达图")}">
        <defs>
          <radialGradient id="${gradId}" cx="50%" cy="50%" r="55%">
            <stop offset="0%" stop-color="${escapeHtml(accentColor)}" stop-opacity="0.36" />
            <stop offset="100%" stop-color="${escapeHtml(accentColor)}" stop-opacity="0.14" />
          </radialGradient>
          <filter id="${glowId}" x="-20%" y="-20%" width="140%" height="140%">
            <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="${escapeHtml(accentColor)}" flood-opacity="0.22" />
          </filter>
        </defs>
        ${
          title
            ? `<text x="${cx.toFixed(1)}" y="20" text-anchor="middle" fill="var(--ink-primary)"
                     font-size="13.5" font-weight="800" font-family="var(--font-serif)">${escapeHtml(title)}</text>`
            : ""
        }
        ${ringsSvg}
        ${spokesSvg}
        <polygon points="${polygonPts}"
                 fill="url(#${gradId})"
                 stroke="${escapeHtml(accentColor)}"
                 stroke-width="2.4"
                 stroke-linejoin="round"
                 filter="url(#${glowId})" />
        ${dotsSvg}
        ${labelsSvg}
      </svg>
    </div>
  `;
}

/**
 * Pure SVG circular progress score ring with dynamic vibrant semantic color & grade pill.
 *
 * @param {number} score
 * @param {{ size?: number, label?: string, grade?: string, color?: string }} [options]
 * @returns {string} HTML/SVG markup
 */
export function renderScoreRing(
  score = 0,
  { size = 104, label = "综合评分", grade = "", color = "" } = {}
) {
  const safeScore = clampScore(score);
  const dim = Math.max(76, Number(size) || 104);
  const strokeWidth = Math.max(7, Math.round(dim * 0.095));
  const r = (dim - strokeWidth * 2) / 2;
  const cx = dim / 2;
  const cy = dim / 2;
  const circumference = 2 * Math.PI * r;
  const dashOffset = circumference * (1 - safeScore / 100);
  const strokeColor = resolveScoreColor(safeScore, color);
  const pillBg = resolveScoreBg(safeScore);
  const finalGrade = String(grade || deriveGrade(safeScore));
  const gradId = nextUid("ringGrad");
  const scoreFontSize = Math.round(dim * 0.27);
  const gradeFontSize = Math.max(10, Math.round(dim * 0.115));

  return `
    <div class="v4-score-ring" style="display:inline-flex;flex-direction:column;align-items:center;gap:6px;">
      <div style="position:relative;width:${dim}px;height:${dim}px;display:flex;align-items:center;justify-content:center;">
        <svg width="${dim}" height="${dim}" viewBox="0 0 ${dim} ${dim}" role="img" aria-label="${escapeHtml(label)} ${safeScore}">
          <defs>
            <linearGradient id="${gradId}" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="${escapeHtml(strokeColor)}" stop-opacity="1" />
              <stop offset="100%" stop-color="${escapeHtml(strokeColor)}" stop-opacity="0.72" />
            </linearGradient>
          </defs>
          <circle cx="${cx}" cy="${cy}" r="${r.toFixed(2)}"
                  fill="none" stroke="var(--border)" stroke-opacity="0.55"
                  stroke-width="${strokeWidth}" />
          <circle cx="${cx}" cy="${cy}" r="${r.toFixed(2)}"
                  fill="none" stroke="url(#${gradId})"
                  stroke-width="${strokeWidth}"
                  stroke-linecap="round"
                  stroke-dasharray="${circumference.toFixed(2)}"
                  stroke-dashoffset="${dashOffset.toFixed(2)}"
                  transform="rotate(-90 ${cx} ${cy})" />
        </svg>
        <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;">
          <span style="font-family:var(--font-mono);font-size:${scoreFontSize}px;font-weight:800;line-height:1;color:var(--ink-primary);font-variant-numeric:tabular-nums;">${safeScore}</span>
          <span style="margin-top:4px;padding:1px 7px;border-radius:999px;font-size:${gradeFontSize}px;font-weight:800;letter-spacing:0.03em;background:${pillBg};color:${escapeHtml(strokeColor)};">${escapeHtml(finalGrade)}</span>
        </div>
      </div>
      ${
        label
          ? `<span style="font-size:12px;font-weight:700;color:var(--ink-secondary);text-align:center;">${escapeHtml(label)}</span>`
          : ""
      }
    </div>
  `;
}
