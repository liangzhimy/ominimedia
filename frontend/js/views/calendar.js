/**
 * View 9 (v3.0): 全局排期日历 · 14天拖拽改期 · 冲突保护 · 协作审计与客户只读分享
 */
import { api, closeModal, escapeHtml, openModal, toast } from "../api.js";

const WEEKDAYS_ZH = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function pad2(n) {
  return String(n).padStart(2, "0");
}

function toDateKey(d) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function buildFallbackDays(count = 14) {
  const days = [];
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  for (let i = 0; i < count; i++) {
    const d = new Date(today.getTime() + i * 86400000);
    days.push({
      date: toDateKey(d),
      weekday: WEEKDAYS_ZH[d.getDay()],
      is_today: i === 0,
    });
  }
  return days;
}

function normalizeDays(rawDays) {
  if (!Array.isArray(rawDays) || !rawDays.length) return buildFallbackDays(14);
  return rawDays.slice(0, 14).map((d, idx) => {
    if (typeof d === "string") {
      const dt = new Date(`${d}T00:00:00`);
      return {
        date: d.slice(0, 10),
        weekday: Number.isNaN(dt.getTime()) ? "" : WEEKDAYS_ZH[dt.getDay()],
        is_today: idx === 0,
      };
    }
    const dateStr = String(d.date || d.day || "").slice(0, 10);
    const dt = new Date(`${dateStr}T00:00:00`);
    return {
      date: dateStr,
      weekday: d.weekday || (Number.isNaN(dt.getTime()) ? "" : WEEKDAYS_ZH[dt.getDay()]),
      is_today: Boolean(d.is_today || idx === 0),
    };
  });
}

function extractTimeHHMM(isoStr) {
  if (!isoStr) return "20:00";
  const m = String(isoStr).match(/T(\d{2}:\d{2})/);
  if (m) return m[1];
  const dt = new Date(isoStr);
  if (!Number.isNaN(dt.getTime())) {
    return `${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`;
  }
  return "20:00";
}

function toLocalDatetimeInputValue(isoStr, fallbackDate) {
  if (isoStr) {
    const dt = new Date(isoStr);
    if (!Number.isNaN(dt.getTime())) {
      return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}T${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`;
    }
  }
  return `${fallbackDate || toDateKey(new Date())}T20:00`;
}

/**
 * Dedicated PATCH helper that preserves HTTP 409 conflict payload.
 */
async function patchReschedule(jobId, scheduledAtIso, force = false) {
  const token = localStorage.getItem("omni_jwt_token") || "";
  const apiKey = localStorage.getItem("omni_api_key") || "";
  const headers = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (apiKey) headers["X-API-Key"] = apiKey;

  const resp = await fetch(`/api/v3/calendar/jobs/${encodeURIComponent(jobId)}/reschedule`, {
    method: "PATCH",
    credentials: "include",
    headers,
    body: JSON.stringify({ scheduled_at: scheduledAtIso, force: Boolean(force) }),
  });

  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }

  return { ok: resp.ok, status: resp.status, data };
}

export async function renderCalendar(container, ctx = {}) {
  const [calRes, auditRes, mastersRes] = await Promise.all([
    api("/api/v3/calendar/events").catch(() => ({ days: [], events: [], golden_slots: [] })),
    api("/api/v3/audit/logs").catch(() => []),
    api("/api/content/masters").catch(() => []),
  ]);

  const days = normalizeDays(calRes?.days);
  const events = Array.isArray(calRes?.events) ? calRes.events : [];
  const goldenSlots = Array.isArray(calRes?.golden_slots)
    ? calRes.golden_slots
    : Object.entries(calRes?.golden_slots || {}).map(([platform, hours]) => ({ platform, hours }));
  const auditLogs = Array.isArray(auditRes) ? auditRes : auditRes?.logs || auditRes?.items || [];
  const masters = Array.isArray(mastersRes) ? mastersRes : [];

  const eventsByDay = {};
  days.forEach((d) => {
    eventsByDay[d.date] = [];
  });
  events.forEach((ev) => {
    const dk = String(ev.date || ev.day || ev.scheduled_at || "").slice(0, 10);
    if (eventsByDay[dk]) {
      eventsByDay[dk].push(ev);
    } else if (days.length) {
      eventsByDay[days[0].date].push(ev);
    }
  });

  const totalScheduled = events.length;
  const publishedCount = events.filter((e) => e.status === "published").length;
  const conflictCount = events.filter((e) => e.has_conflict || e.conflict).length;

  const goldenChipsHtml = goldenSlots.length
    ? goldenSlots
        .map((slot) => {
          if (typeof slot === "string") {
            return `<span class="pill pill-warm">✨ ${escapeHtml(slot)}</span>`;
          }
          const plat = slot.platform || slot.name || "全平台";
          const fmtWin = (w) => {
            if (typeof w === "string") return w;
            if (!w || typeof w !== "object") return "";
            const tStr = w.time_local || w.time_utc || w.time || "";
            const lbl = w.label ? `(${w.label})` : "";
            return tStr ? `${tStr}${lbl}` : w.label || "";
          };
          const rawList = Array.isArray(slot.hours)
            ? slot.hours
            : Array.isArray(slot.slots)
              ? slot.slots
              : Array.isArray(slot.windows)
                ? slot.windows
                : null;
          const hrs = rawList
            ? rawList.map(fmtWin).filter(Boolean).join(" / ")
            : slot.window || slot.time || "20:00";
          return `<span class="pill pill-warm">✨ ${escapeHtml(plat)} · ${escapeHtml(hrs)}</span>`;
        })
        .join("")
    : `
      <span class="pill pill-warm">✨ 小红书 · 12:00 / 20:00</span>
      <span class="pill pill-blue">✨ 抖音 · 18:00 / 21:30</span>
      <span class="pill pill-green">✨ 公众号 · 08:30 / 20:30</span>
      <span class="pill pill-neutral">✨ X/YouTube · 14:00 UTC</span>
    `;

  container.innerHTML = `
    <div class="grid-4">
      <div class="kpi-card">
        <div class="kpi-label">14 天排期任务总数</div>
        <div class="kpi-value">${totalScheduled}</div>
        <div class="kpi-sub">支持拖拽至任意日期格即时改期</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">已完成发布任务</div>
        <div class="kpi-value" style="color:var(--green);">${publishedCount}</div>
        <div class="kpi-sub">跨平台已归档状态</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">排期时段冲突提醒</div>
        <div class="kpi-value" style="color:${conflictCount ? "var(--red)" : "var(--green)"};">${conflictCount}</div>
        <div class="kpi-sub">同账号防撞车冷却窗口保护</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">协作审计记录</div>
        <div class="kpi-value">${auditLogs.length}</div>
        <div class="kpi-sub">全链路编辑留痕与只读分享</div>
      </div>
    </div>

    <div id="calConflictBanner" class="risk-banner hidden" style="margin:14px 0 0;"></div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">📅 14 天全局排期日历（拖拽改期 & 平台黄金时段）</h2>
          <p class="card-desc">直接拖放任务卡片到目标日期格，或点击卡片上的「改期」按钮精确调整时间；触发同账号撞车保护 (HTTP 409) 时可确认强制改期</p>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-secondary btn-sm" id="btnCalRefresh">🔄 刷新排期</button>
        </div>
      </div>

      <div class="btn-row" style="margin-bottom:14px;">
        <span class="form-label">平台黄金流量时段：</span>
        ${goldenChipsHtml}
      </div>

      <div class="cal-grid" id="calGrid">
        ${days
          .map((d) => {
            const dayEvs = eventsByDay[d.date] || [];
            return `
              <div class="cal-day" data-date="${escapeHtml(d.date)}">
                <div class="cal-day-head">
                  <span>${escapeHtml(d.date.slice(5))} ${escapeHtml(d.weekday)}</span>
                  ${d.is_today ? `<span class="pill pill-warm" style="padding:1px 6px;font-size:10px;">今天</span>` : `<span class="mono muted" style="font-size:10.5px;">${dayEvs.length}条</span>`}
                </div>
                ${
                  dayEvs.length
                    ? dayEvs
                        .map((ev) => {
                          const jobId = ev.job_id || ev.id;
                          const isPub = ev.status === "published";
                          const isConf = Boolean(ev.has_conflict || ev.conflict);
                          const timeStr = extractTimeHHMM(ev.scheduled_at);
                          const cls = isConf ? "conflict" : isPub ? "published" : "";
                          return `
                            <div class="cal-event ${cls}" draggable="true"
                                 data-job-id="${escapeHtml(jobId)}"
                                 data-scheduled-at="${escapeHtml(ev.scheduled_at || `${d.date}T${timeStr}:00Z`)}"
                                 data-title="${escapeHtml(ev.title || "排期发布任务")}">
                              <div style="display:flex;justify-content:space-between;align-items:center;gap:4px;">
                                <span class="mono" style="font-weight:700;color:var(--accent);">${escapeHtml(timeStr)}</span>
                                <span class="pill pill-neutral" style="padding:1px 6px;font-size:10px;">${escapeHtml(ev.platform || "platform")}</span>
                              </div>
                              <div style="font-weight:700;margin-top:3px;line-height:1.35;color:var(--ink-primary);">${escapeHtml((ev.title || "发布任务").slice(0, 34))}</div>
                              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:5px;gap:4px;">
                                <span class="muted" style="font-size:10.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(ev.account_name || ev.status || "queued")}</span>
                                <button type="button" class="btn btn-ghost btn-sm cal-quick-reschedule-btn"
                                        data-job-id="${escapeHtml(jobId)}"
                                        data-scheduled-at="${escapeHtml(ev.scheduled_at || `${d.date}T${timeStr}:00Z`)}"
                                        data-date="${escapeHtml(d.date)}"
                                        style="padding:2px 6px;font-size:10.5px;">改期</button>
                              </div>
                            </div>
                          `;
                        })
                        .join("")
                    : `<div class="muted" style="font-size:11px;margin:auto;text-align:center;opacity:0.65;">拖放任务至此</div>`
                }
              </div>
            `;
          })
          .join("")}
      </div>
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🧾 协作审计日志 (Audit Logs & Revision Diff)</h2>
            <p class="card-desc">记录内容改期、合规替换、审稿与分享操作；支持在线对比修订前后差异</p>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" id="btnOpenDiffModal">🔍 文本差异对比</button>
        </div>
        ${
          auditLogs.length
            ? `<div class="table-wrap"><table>
                <thead><tr><th>操作人</th><th>动作</th><th>资源</th><th>时间</th></tr></thead>
                <tbody>
                  ${auditLogs
                    .slice(0, 12)
                    .map(
                      (log) => `
                    <tr>
                      <td><strong>${escapeHtml(log.actor_name || "system")}</strong></td>
                      <td><span class="pill pill-blue">${escapeHtml(log.action || "-")}</span></td>
                      <td class="mono muted">${escapeHtml(log.resource_type || "")} ${escapeHtml((log.resource_id || "").slice(0, 14))}</td>
                      <td class="mono muted">${escapeHtml((log.created_at || "").slice(0, 19).replace("T", " "))}</td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table></div>`
            : `<div class="empty-box">暂无审计记录，执行改期、分享或合规扫描后将自动记入审计日志。</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🔗 客户只读审阅分享 (Client Read-Only Share)</h2>
            <p class="card-desc">一键生成免登录只读审阅链接，便于甲方/主编验收排期与图文视频成片</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">资源类型</label>
            <select id="shareResType">
              <option value="master_content">冻结母稿 (master_content)</option>
              <option value="calendar">全局排期表 (calendar)</option>
              <option value="publish_job">发布任务 (publish_job)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">选择或输入资源 ID</label>
            <input type="text" id="shareResId" value="${escapeHtml(masters[0]?.id || events[0]?.job_id || "calendar_14d")}" placeholder="如 mc_xxx 或 calendar_14d" />
          </div>
          <div class="form-field full">
            <label class="form-label">审阅备注（展示给甲方）</label>
            <input type="text" id="shareNote" value="请审阅本周内容排期与成片，确认无误后系统将按黄金时段自动发布。" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" class="btn btn-primary" id="btnCreateShare">🔗 生成客户只读审阅链接</button>
        </div>
        <div id="shareResultBox" class="hidden" style="margin-top:12px;padding:12px;border-radius:10px;border:1px solid var(--green);background:var(--green-soft);"></div>
      </div>
    </div>
  `;

  function showConflictBanner(jobId, scheduledAtIso, detailMsg) {
    const banner = container.querySelector("#calConflictBanner");
    if (!banner) return;
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <span>⚠ 排期冲突 (HTTP 409)：${escapeHtml(detailMsg || "同一账号在临近时间窗已有排期任务，建议错峰或确认强制覆盖。")}</span>
      <div class="btn-row">
        <button type="button" class="btn btn-danger btn-sm" id="btnForceReschedule">强制改期 (Force)</button>
        <button type="button" class="btn btn-secondary btn-sm" id="btnCancelConflict">取消</button>
      </div>
    `;
    banner.querySelector("#btnForceReschedule").onclick = async () => {
      await executeReschedule(jobId, scheduledAtIso, true);
    };
    banner.querySelector("#btnCancelConflict").onclick = () => {
      banner.classList.add("hidden");
    };
  }

  async function executeReschedule(jobId, scheduledAtIso, force = false) {
    const res = await patchReschedule(jobId, scheduledAtIso, force);
    if (res.ok) {
      toast(force ? "已强制完成改期并写入审计日志！" : "排期已更新！");
      container.querySelector("#calConflictBanner")?.classList.add("hidden");
      ctx.refreshGlobalHeader?.();
      await renderCalendar(container, ctx);
      return true;
    }
    if (res.status === 409) {
      const msg =
        typeof res.data?.detail === "string"
          ? res.data.detail
          : res.data?.detail?.message || res.data?.message || "同账号冷却时间窗冲突";
      showConflictBanner(jobId, scheduledAtIso, msg);
      toast(`触发排期冲突保护：${msg}`, "err");
      return false;
    }
    const errMsg =
      typeof res.data?.detail === "string"
        ? res.data.detail
        : res.data?.message || `HTTP ${res.status}`;
    toast(`改期失败：${errMsg}`, "err");
    return false;
  }

  // HTML5 Drag & Drop bindings
  let draggedJob = null;
  container.querySelectorAll(".cal-event[draggable='true']").forEach((card) => {
    card.addEventListener("dragstart", (e) => {
      draggedJob = {
        jobId: card.dataset.jobId,
        scheduledAt: card.dataset.scheduledAt,
      };
      e.dataTransfer?.setData("text/plain", card.dataset.jobId || "");
      if (e.dataTransfer) e.dataTransfer.effectAllowed = "move";
      card.style.opacity = "0.55";
    });
    card.addEventListener("dragend", () => {
      card.style.opacity = "1";
      container.querySelectorAll(".cal-day.drag-over").forEach((el) => el.classList.remove("drag-over"));
    });
  });

  container.querySelectorAll(".cal-day").forEach((dayCell) => {
    dayCell.addEventListener("dragover", (e) => {
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
      dayCell.classList.add("drag-over");
    });
    dayCell.addEventListener("dragleave", () => {
      dayCell.classList.remove("drag-over");
    });
    dayCell.addEventListener("drop", async (e) => {
      e.preventDefault();
      dayCell.classList.remove("drag-over");
      const targetDate = dayCell.dataset.date;
      const jobId = draggedJob?.jobId || e.dataTransfer?.getData("text/plain");
      if (!jobId || !targetDate) return;
      const timeHHMM = extractTimeHHMM(draggedJob?.scheduledAt);
      const newIso = `${targetDate}T${timeHHMM}:00Z`;
      await executeReschedule(jobId, newIso, false);
    });
  });

  // Accessible / quick datetime reschedule button on each card
  container.querySelectorAll(".cal-quick-reschedule-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const jobId = btn.dataset.jobId;
      const initialVal = toLocalDatetimeInputValue(btn.dataset.scheduledAt, btn.dataset.date);
      openModal(
        "🕒 精确调整发布排期时间",
        `
          <div class="form-field">
            <label class="form-label">目标发布时间</label>
            <input type="datetime-local" id="modalReschedInput" value="${escapeHtml(initialVal)}" />
          </div>
          <label style="display:flex;align-items:center;gap:6px;margin-top:10px;font-size:13px;">
            <input type="checkbox" id="modalReschedForce" /> 遇同账号冲突时强制覆盖 (force=true)
          </label>
          <div class="btn-row" style="margin-top:16px;">
            <button type="button" class="btn btn-primary" id="modalReschedSubmit">确认改期</button>
            <button type="button" class="btn btn-secondary" id="modalReschedCancel">取消</button>
          </div>
        `
      );
      document.getElementById("modalReschedCancel").onclick = closeModal;
      document.getElementById("modalReschedSubmit").onclick = async () => {
        const val = document.getElementById("modalReschedInput").value;
        const force = document.getElementById("modalReschedForce").checked;
        if (!val) return;
        const iso = new Date(val).toISOString();
        closeModal();
        await executeReschedule(jobId, iso, force);
      };
    });
  });

  container.querySelector("#btnCalRefresh")?.addEventListener("click", () => renderCalendar(container, ctx));

  // Revision Diff Modal
  container.querySelector("#btnOpenDiffModal")?.addEventListener("click", () => {
    openModal(
      "🔍 协作修订文本差异对比 (POST /api/v3/audit/diff)",
      `
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">修订前文案 (Before)</label>
            <textarea id="diffBefore" rows="5">全网第一 AI 工具，保证 100% 流量翻倍！</textarea>
          </div>
          <div class="form-field">
            <label class="form-label">修订后文案 (After)</label>
            <textarea id="diffAfter" rows="5">实测高效的 AI 内容工厂，助力内容团队显著提升多平台产能。</textarea>
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" class="btn btn-primary btn-sm" id="btnRunDiff">生成 Unified Diff</button>
        </div>
        <div id="diffOutputBox" style="margin-top:12px;"></div>
      `
    );
    document.getElementById("btnRunDiff").onclick = async () => {
      try {
        const res = await api("/api/v3/audit/diff", {
          method: "POST",
          body: {
            before_text: document.getElementById("diffBefore").value,
            after_text: document.getElementById("diffAfter").value,
            label: "editorial_revision",
          },
        });
        const diffText = res.unified_diff || res.diff || JSON.stringify(res, null, 2);
        document.getElementById("diffOutputBox").innerHTML = `<div class="code-box">${escapeHtml(diffText)}</div>`;
      } catch (err) {
        toast(`差异对比失败：${err.message}`, "err");
      }
    };
  });

  // Client Read-Only Share
  container.querySelector("#btnCreateShare")?.addEventListener("click", async () => {
    const btn = container.querySelector("#btnCreateShare");
    const resource_type = container.querySelector("#shareResType").value;
    const resource_id = container.querySelector("#shareResId").value.trim() || "calendar_14d";
    const note = container.querySelector("#shareNote").value.trim();
    btn.disabled = true;
    try {
      const res = await api("/api/v3/audit/shares", {
        method: "POST",
        body: { resource_type, resource_id, note },
      });
      const shareUrl = res.share_url
        ? res.share_url.startsWith("http")
          ? res.share_url
          : `${location.origin}${res.share_url}`
        : `${location.origin}/api/v3/audit/shares/${res.share_token || res.token || ""}`;
      const box = container.querySelector("#shareResultBox");
      box.classList.remove("hidden");
      box.innerHTML = `
        <div style="font-weight:700;color:var(--green);">✅ 只读审阅链接已生成</div>
        <div class="mono" style="margin-top:6px;word-break:break-all;">${escapeHtml(shareUrl)}</div>
        <div class="btn-row" style="margin-top:8px;">
          <button type="button" class="btn btn-secondary btn-sm" id="btnCopyShareUrl">复制链接</button>
          <span class="muted">Token: ${escapeHtml(res.share_token || res.token || "-")}</span>
        </div>
      `;
      box.querySelector("#btnCopyShareUrl").onclick = () => {
        navigator.clipboard?.writeText(shareUrl).catch(() => {});
        toast("已复制只读审阅链接到剪贴板");
      };
      toast("客户只读审阅链接创建成功！");
    } catch (err) {
      toast(`生成分享失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
    }
  });
}
