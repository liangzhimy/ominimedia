/**
 * OmniMedia Studio v3.0 — Zero-Dependency Pure SVG Chart & Heatmap Builders.
 * All charts adapt automatically to Editorial / Darkroom / Minimal Ink CSS tokens.
 */
import { escapeHtml } from "../api.js";

let chartUidCounter = 0;
function nextUid(prefix) {
  chartUidCounter += 1;
  return `${prefix}_${chartUidCounter}_${Math.random().toString(36).slice(2, 6)}`;
}

function fmtNum(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return "0";
  if (Math.abs(n) >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (Math.abs(n) >= 10_000) return `${(n / 1_000).toFixed(1)}k`;
  if (Number.isInteger(n)) return String(n);
  return n.toFixed(1);
}

/**
 * Smooth SVG Area + Line Chart with gridlines, gradient fill, and point labels.
 */
export function renderAreaTrendChart(
  points = [],
  {
    title = "",
    valueKey = "value",
    labelKey = "label",
    color = "var(--accent)",
    height = 200,
  } = {}
) {
  const list = Array.isArray(points) ? points : [];
  if (!list.length) {
    return `<div class="empty-box" style="padding:20px;">暂无趋势数据</div>`;
  }

  const W = 560;
  const H = Math.max(130, Number(height) || 200);
  const padL = 44;
  const padR = 34;
  const padT = title ? 32 : 18;
  const padB = 30;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const parsed = list.map((item, idx) => {
    const rawVal = typeof item === "number" ? item : item?.[valueKey] ?? item?.value ?? item?.revenue_usd ?? item?.views ?? 0;
    const rawLbl = typeof item === "number" ? `#${idx + 1}` : item?.[labelKey] ?? item?.date ?? item?.day ?? item?.label ?? `#${idx + 1}`;
    return {
      value: Number(rawVal) || 0,
      label: String(rawLbl),
    };
  });

  const values = parsed.map((p) => p.value);
  const rawMax = Math.max(...values, 1);
  const rawMin = Math.min(...values, 0);
  const minVal = rawMin < 0 ? rawMin * 1.1 : 0;
  const maxVal = rawMax === minVal ? minVal + 1 : rawMax * 1.12;
  const range = maxVal - minVal;

  const coords = parsed.map((p, idx) => {
    const x = parsed.length === 1
      ? padL + plotW / 2
      : padL + (idx / (parsed.length - 1)) * plotW;
    const y = padT + plotH - ((p.value - minVal) / range) * plotH;
    return { ...p, x, y };
  });

  // Smooth cubic Bezier path
  let linePath = `M ${coords[0].x.toFixed(1)} ${coords[0].y.toFixed(1)}`;
  for (let i = 1; i < coords.length; i++) {
    const prev = coords[i - 1];
    const curr = coords[i];
    const cpX = ((prev.x + curr.x) / 2).toFixed(1);
    linePath += ` C ${cpX} ${prev.y.toFixed(1)}, ${cpX} ${curr.y.toFixed(1)}, ${curr.x.toFixed(1)} ${curr.y.toFixed(1)}`;
  }

  const baseY = (padT + plotH).toFixed(1);
  const areaPath =
    coords.length === 1
      ? `M ${(coords[0].x - 24).toFixed(1)} ${baseY} L ${(coords[0].x - 24).toFixed(1)} ${coords[0].y.toFixed(1)} L ${(coords[0].x + 24).toFixed(1)} ${coords[0].y.toFixed(1)} L ${(coords[0].x + 24).toFixed(1)} ${baseY} Z`
      : `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${baseY} L ${coords[0].x.toFixed(1)} ${baseY} Z`;

  const gradId = nextUid("areaGrad");
  const gridSteps = 4;
  const gridLines = [];
  for (let i = 0; i <= gridSteps; i++) {
    const frac = i / gridSteps;
    const gy = padT + plotH * (1 - frac);
    const gv = minVal + range * frac;
    gridLines.push(`
      <line x1="${padL}" y1="${gy.toFixed(1)}" x2="${W - padR}" y2="${gy.toFixed(1)}"
            stroke="var(--border)" stroke-width="1" stroke-dasharray="${i === 0 ? "" : "3 3"}" />
      <text x="${padL - 7}" y="${(gy + 3.5).toFixed(1)}" text-anchor="end"
            fill="var(--ink-muted)" font-size="10.5" font-family="var(--font-mono)">${escapeHtml(fmtNum(gv))}</text>
    `);
  }

  // Decide x-axis label stride to avoid overlap
  const maxLabels = 7;
  const stride = Math.max(1, Math.ceil(coords.length / maxLabels));
  const xLabels = coords
    .map((pt, idx) => {
      if (idx !== 0 && idx !== coords.length - 1 && idx % stride !== 0) return "";
      const shortLbl = /^\d{4}-\d{2}-\d{2}$/.test(pt.label)
        ? pt.label.slice(5)
        : pt.label.length > 10
          ? pt.label.slice(-5)
          : pt.label;
      return `<text x="${pt.x.toFixed(1)}" y="${H - 8}" text-anchor="middle"
                    fill="var(--ink-muted)" font-size="10.5" font-family="var(--font-mono)">${escapeHtml(shortLbl)}</text>`;
    })
    .join("");

  const showValueLabels = coords.length <= 10;
  const dots = coords
    .map(
      (pt) => `
      <circle cx="${pt.x.toFixed(1)}" cy="${pt.y.toFixed(1)}" r="3.6"
              fill="var(--bg-card)" stroke="${escapeHtml(color)}" stroke-width="2.2">
        <title>${escapeHtml(pt.label)}: ${escapeHtml(fmtNum(pt.value))}</title>
      </circle>
      ${
        showValueLabels
          ? `<text x="${pt.x.toFixed(1)}" y="${Math.max(padT - 2, pt.y - 8).toFixed(1)}" text-anchor="middle"
                   fill="var(--ink-secondary)" font-size="10" font-weight="700" font-family="var(--font-mono)">${escapeHtml(fmtNum(pt.value))}</text>`
          : ""
      }
    `
    )
    .join("");

  return `
    <div class="svg-chart-wrap">
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${escapeHtml(title || "趋势图")}">
        <defs>
          <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${escapeHtml(color)}" stop-opacity="0.28" />
            <stop offset="100%" stop-color="${escapeHtml(color)}" stop-opacity="0.02" />
          </linearGradient>
        </defs>
        ${
          title
            ? `<text x="${padL}" y="16" fill="var(--ink-primary)" font-size="12.5" font-weight="700">${escapeHtml(title)}</text>`
            : ""
        }
        ${gridLines.join("")}
        <path d="${areaPath}" fill="url(#${gradId})" />
        <path d="${linePath}" fill="none" stroke="${escapeHtml(color)}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
        ${dots}
        ${xLabels}
      </svg>
    </div>
  `;
}

/**
 * Clean Horizontal Comparison Bar Chart (Hook performance, Platform ROI, Category Cost).
 */
export function renderHorizontalBarChart(
  items = [],
  {
    labelKey = "label",
    valueKey = "value",
    color = "var(--accent)",
    suffix = "",
  } = {}
) {
  const list = Array.isArray(items)
    ? items
    : Object.entries(items || {}).map(([k, v]) =>
        typeof v === "object" && v !== null
          ? { [labelKey]: k, ...v }
          : { [labelKey]: k, [valueKey]: Number(v) || 0 }
      );

  if (!list.length) {
    return `<div class="empty-box" style="padding:20px;">暂无对比指标数据</div>`;
  }

  const parsed = list.map((item) => ({
    label: String(item?.[labelKey] ?? item?.platform ?? item?.category ?? item?.name ?? "-"),
    value: Number(item?.[valueKey] ?? item?.value ?? item?.revenue_usd ?? item?.cost_usd ?? 0) || 0,
    color: item?.color || color,
  }));

  const maxVal = Math.max(...parsed.map((p) => Math.abs(p.value)), 1);
  const W = 520;
  const rowH = 34;
  const padT = 8;
  const padB = 8;
  const labelW = 122;
  const valueW = 78;
  const barMaxW = W - labelW - valueW - 16;
  const H = padT + padB + parsed.length * rowH;

  const rows = parsed
    .map((p, i) => {
      const y = padT + i * rowH;
      const barW = Math.max(4, (Math.abs(p.value) / maxVal) * barMaxW);
      const dispLabel = p.label.length > 15 ? `${p.label.slice(0, 14)}…` : p.label;
      return `
        <g transform="translate(0, ${y})">
          <text x="${labelW - 10}" y="20" text-anchor="end"
                fill="var(--ink-secondary)" font-size="12" font-weight="600">${escapeHtml(dispLabel)}</text>
          <rect x="${labelW}" y="7" width="${barMaxW}" height="18" rx="6" fill="var(--bg-subtle)" stroke="var(--border)" stroke-width="1" />
          <rect x="${labelW}" y="7" width="${barW.toFixed(1)}" height="18" rx="6" fill="${escapeHtml(p.color)}" opacity="0.9">
            <title>${escapeHtml(p.label)}: ${escapeHtml(fmtNum(p.value))}${escapeHtml(suffix)}</title>
          </rect>
          <text x="${labelW + barMaxW + 10}" y="20" text-anchor="start"
                fill="var(--ink-primary)" font-size="12" font-weight="700" font-family="var(--font-mono)">${escapeHtml(fmtNum(p.value))}${escapeHtml(suffix)}</text>
        </g>
      `;
    })
    .join("");

  return `
    <div class="svg-chart-wrap">
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="横向对比柱状图">
        ${rows}
      </svg>
    </div>
  `;
}

/**
 * DAG Parallel Execution Flame / Gantt Chart comparing concurrent wall-time vs serial sum.
 */
export function renderDagFlameChart(nodes = []) {
  const list = Array.isArray(nodes) ? nodes : [];
  if (!list.length) {
    return `<div class="empty-box" style="padding:18px;">暂无 DAG 并发节点耗时轨迹</div>`;
  }

  let runningStart = 0;
  const normalized = list.map((n, idx) => {
    const duration = Math.max(10, Number(n.duration_ms ?? n.elapsed_ms ?? n.duration ?? 120));
    const hasStart = n.start_ms !== undefined && n.start_ms !== null;
    const start = hasStart ? Math.max(0, Number(n.start_ms)) : idx === 0 ? 0 : runningStart;
    if (!hasStart && idx === 0) runningStart = duration;
    const end = start + duration;
    return {
      name: String(n.name || n.node || n.stage || `Node ${idx + 1}`),
      start,
      duration,
      end,
      status: String(n.status || "done"),
    };
  });

  const wallTime = Math.max(...normalized.map((n) => n.end), 1);
  const serialSum = normalized.reduce((acc, n) => acc + n.duration, 0);
  const speedup = serialSum > 0 ? (serialSum / wallTime).toFixed(2) : "1.00";

  const W = 580;
  const padL = 136;
  const padR = 24;
  const padT = 36;
  const padB = 24;
  const rowH = 30;
  const plotW = W - padL - padR;
  const H = padT + padB + normalized.length * rowH;

  const palette = ["var(--accent)", "var(--blue)", "var(--green)", "var(--amber)"];

  const rows = normalized
    .map((n, idx) => {
      const y = padT + idx * rowH;
      const x = padL + (n.start / wallTime) * plotW;
      const bw = Math.max(8, (n.duration / wallTime) * plotW);
      const fill = n.status === "error" || n.status === "failed" ? "var(--red)" : palette[idx % palette.length];
      const lbl = n.name.length > 18 ? `${n.name.slice(0, 17)}…` : n.name;
      return `
        <g transform="translate(0, ${y})">
          <text x="${padL - 10}" y="18" text-anchor="end" fill="var(--ink-secondary)" font-size="11.5" font-weight="600">${escapeHtml(lbl)}</text>
          <rect x="${padL}" y="4" width="${plotW}" height="20" rx="5" fill="var(--bg-subtle)" />
          <rect x="${x.toFixed(1)}" y="4" width="${bw.toFixed(1)}" height="20" rx="5" fill="${fill}" opacity="0.9">
            <title>${escapeHtml(n.name)}: ${n.start}ms → ${n.end}ms (${n.duration}ms)</title>
          </rect>
          <text x="${Math.min(W - padR - 4, x + bw + 6).toFixed(1)}" y="18"
                fill="var(--ink-primary)" font-size="10.5" font-family="var(--font-mono)" font-weight="700">${Math.round(n.duration)}ms</text>
        </g>
      `;
    })
    .join("");

  return `
    <div class="svg-chart-wrap">
      <div class="btn-row" style="justify-content:space-between;margin-bottom:8px;">
        <span class="pill pill-warm">并发总耗时 ${Math.round(wallTime)}ms</span>
        <span class="pill pill-neutral">串行等效 ${Math.round(serialSum)}ms</span>
        <span class="pill pill-green">DAG 并发加速 ${speedup}×</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="DAG 并发火焰图">
        <line x1="${padL}" y1="${padT - 6}" x2="${W - padR}" y2="${padT - 6}" stroke="var(--border)" stroke-width="1" />
        <text x="${padL}" y="18" fill="var(--ink-muted)" font-size="10.5" font-family="var(--font-mono)">0ms</text>
        <text x="${padL + plotW / 2}" y="18" text-anchor="middle" fill="var(--ink-muted)" font-size="10.5" font-family="var(--font-mono)">${Math.round(wallTime / 2)}ms</text>
        <text x="${W - padR}" y="18" text-anchor="end" fill="var(--ink-muted)" font-size="10.5" font-family="var(--font-mono)">${Math.round(wallTime)}ms</text>
        ${rows}
      </svg>
    </div>
  `;
}

/**
 * Color-coded Account Health & Quota Heatmap Grid (.heatmap-grid).
 */
export function renderAccountHeatmap(accounts = []) {
  const list = Array.isArray(accounts) ? accounts : [];
  if (!list.length) {
    return `<div class="empty-box" style="padding:20px;">暂无账号健康与配额热力数据</div>`;
  }

  return `
    <div class="heatmap-grid">
      ${list
        .map((acc) => {
          const name = acc.display_name || acc.name || acc.handle || acc.account_id || "未命名账号";
          const platform = acc.platform || "unknown";
          const hasConflict = Boolean(acc.has_conflict || acc.conflict || acc.risk_locked || acc.status === "conflict" || acc.status === "risk_locked");
          const warn = !hasConflict && (acc.status === "warn" || acc.status === "warning" || acc.health_score < 80);
          const used = Number(acc.daily_used ?? acc.used_today ?? 0);
          const limit = Math.max(1, Number(acc.daily_limit ?? acc.quota_limit ?? 10));
          const pct = Math.min(100, Math.round((used / limit) * 100));

          const borderColor = hasConflict
            ? "var(--red)"
            : warn || pct >= 85
              ? "var(--amber)"
              : "var(--green)";
          const bgColor = hasConflict
            ? "var(--red-soft)"
            : warn || pct >= 85
              ? "var(--amber-soft)"
              : "var(--green-soft)";
          const statusLabel = hasConflict
            ? acc.conflict_reason || "关联/风控冲突"
            : warn
              ? "需关注"
              : "指纹健康";

          return `
            <div class="heatmap-cell" style="border-color:${borderColor};background:${bgColor};">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
                <span class="mono" style="font-size:10.5px;font-weight:700;color:${borderColor};">${escapeHtml(platform)}</span>
                <span style="width:7px;height:7px;border-radius:50%;background:${borderColor};display:inline-block;"></span>
              </div>
              <div style="font-weight:700;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${escapeHtml(name)}">${escapeHtml(name)}</div>
              <div style="font-size:11px;color:var(--ink-secondary);margin-top:3px;">${escapeHtml(statusLabel)}</div>
              <div style="margin-top:6px;height:5px;border-radius:99px;background:rgba(0,0,0,0.08);overflow:hidden;">
                <div style="height:100%;width:${pct}%;background:${borderColor};border-radius:99px;"></div>
              </div>
              <div class="mono" style="font-size:10px;color:var(--ink-muted);margin-top:3px;">配额 ${used}/${limit} (${pct}%)</div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}
