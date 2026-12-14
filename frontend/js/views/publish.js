/**
 * View 7: 发布状态机与数据复盘 (Idempotent Publish Jobs, Fallback Chain Trace, Retry, 24h/7d Cross-Platform Analytics)
 */
import { api, escapeHtml, openModal, toast } from "../api.js";

export async function renderPublish(container, ctx) {
  const [jobs, metrics] = await Promise.all([
    api("/api/publish/jobs"),
    api("/api/publish/metrics"),
  ]);

  const byPlat = Object.entries(metrics.by_platform || {});

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">📊 24h / 7d 跨平台表现复盘与选题反哺</h2>
          <p class="card-desc">自动调用各引擎 fetch_metrics() 回流真实播放、点赞、评论、转发与收藏率</p>
        </div>
        <div class="btn-row">
          <button class="btn btn-primary btn-sm" id="btnCollect24h">拉取 24h 数据快照</button>
          <button class="btn btn-secondary btn-sm" id="btnCollect7d">拉取 7d 数据快照</button>
        </div>
      </div>

      ${
        byPlat.length
          ? `<div class="grid-4">
              ${byPlat
                .map(([plat, m]) => {
                  const er = (((m.likes + m.comments + m.shares + m.saves) / Math.max(1, m.views)) * 100).toFixed(2);
                  return `<div class="kpi-card">
                    <div class="kpi-label">${escapeHtml(plat)}（${m.count} 条快照）</div>
                    <div class="kpi-value">${m.views.toLocaleString()}</div>
                    <div class="kpi-sub">赞 ${m.likes} · 评 ${m.comments} · 藏 ${m.saves} · 互动率 ${er}%</div>
                  </div>`;
                })
                .join("")}
            </div>`
          : `<div class="empty-box">暂无指标快照。先完成发布后点击右上角「拉取 24h 数据快照」即可闭环回流。</div>`
      }
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">🧾 幂等发布状态机日志（共 ${jobs.length} 条）</h2>
          <p class="card-desc">完整记录四引擎降级链轨迹、地域隔离拦截、风控暂停与断点重试</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>任务 ID / 幂等键</th>
              <th>平台 / 生效引擎</th>
              <th>状态</th>
              <th>降级链轨迹 / 结果</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            ${
              jobs.length
                ? jobs
                    .map(
                      (j) => `<tr>
                      <td>
                        <div class="mono"><strong>${escapeHtml(j.id)}</strong></div>
                        <div class="mono muted">${escapeHtml(j.idempotency_key)}</div>
                      </td>
                      <td>
                        <span class="pill pill-blue">${escapeHtml(j.platform)}</span>
                        <div class="mono muted" style="margin-top:4px;">${escapeHtml(j.driver_used || "pending")}</div>
                      </td>
                      <td>
                        <span class="pill ${
                          j.status === "published"
                            ? "pill-green"
                            : j.status === "risk_paused"
                            ? "pill-red"
                            : j.status === "failed"
                            ? "pill-amber"
                            : "pill-neutral"
                        }">${escapeHtml(j.status)}</span>
                      </td>
                      <td>
                        <div class="muted">${escapeHtml((j.fallback_trace || []).map((t) => `${t.driver}:${t.result}`).join(" → ") || j.error_message || "-")}</div>
                        ${j.external_url ? `<div class="mono muted">${escapeHtml(j.external_url.slice(0, 56))}</div>` : ""}
                      </td>
                      <td>
                        <div class="btn-row">
                          <button class="btn btn-ghost btn-sm view-trace-btn" data-trace='${escapeHtml(JSON.stringify(j.fallback_trace || []))}'>轨迹</button>
                          ${
                            ["failed", "risk_paused", "awaiting_approval", "pending"].includes(j.status)
                              ? `<button class="btn btn-primary btn-sm retry-job-btn" data-id="${j.id}">重试/续跑</button>`
                              : ""
                          }
                        </div>
                      </td>
                    </tr>`
                    )
                    .join("")
                : `<tr><td colspan="5" class="muted">暂无发布任务，前往「AI 内容工厂」一键派发。</td></tr>`
            }
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnCollect24h").onclick = async () => {
    const res = await api("/api/publish/metrics/collect?horizon=24h", { method: "POST" });
    toast(`已采集 ${res.collected} 条 24h 跨平台表现快照`);
    renderPublish(container, ctx);
  };
  document.getElementById("btnCollect7d").onclick = async () => {
    const res = await api("/api/publish/metrics/collect?horizon=7d", { method: "POST" });
    toast(`已采集 ${res.collected} 条 7d 长尾表现快照`);
    renderPublish(container, ctx);
  };

  container.querySelectorAll(".view-trace-btn").forEach((btn) => {
    btn.onclick = () => {
      openModal(
        "四引擎智能降级链轨迹",
        `<div class="code-box">${escapeHtml(JSON.stringify(JSON.parse(btn.dataset.trace || "[]"), null, 2))}</div>`
      );
    };
  });

  container.querySelectorAll(".retry-job-btn").forEach((btn) => {
    btn.onclick = async () => {
      const res = await api(`/api/publish/jobs/${btn.dataset.id}/retry`, { method: "POST" });
      toast(`任务 ${res.id} 已重新执行：${res.status}`);
      ctx.refreshGlobalHeader();
      renderPublish(container, ctx);
    };
  });
}
