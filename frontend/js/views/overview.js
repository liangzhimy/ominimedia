/**
 * View 1: 总览驾驶舱 (Overview Cockpit)
 */
import { api, escapeHtml, toast } from "../api.js";

export async function renderOverview(container, ctx) {
  const [ov, nodesData] = await Promise.all([
    api("/api/publish/overview"),
    api("/api/executors"),
  ]);
  const k = ov.kpis;
  const sched = ov.scheduler || {};

  container.innerHTML = `
    <div class="grid-4">
      <div class="kpi-card">
        <div class="kpi-label">全球 + 国内信源 / 语义事件簇</div>
        <div class="kpi-value">${k.sources} / ${k.clusters}</div>
        <div class="kpi-sub">72h 语义去重与多源证据包</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">内容工厂冻结母稿 / 变体</div>
        <div class="kpi-value">${k.masters} / ${k.variants}</div>
        <div class="kpi-sub">三角色对抗审稿 + DAG 并发渲染</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">矩阵账号 / 已发布任务</div>
        <div class="kpi-value">${k.accounts} / ${k.published_jobs}</div>
        <div class="kpi-sub">三模四引擎降级链 + 地域网络隔离</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">在线执行节点 / 风控待接管</div>
        <div class="kpi-value">${k.online_executors} / <span style="color:${k.risk_paused_jobs ? "var(--red)" : "var(--green)"}">${k.risk_paused_jobs}</span></div>
        <div class="kpi-sub">总注册节点 ${k.total_executors} · 实时可交互接管</div>
      </div>
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">⚡ 热点极速抢跑通道 (Breaking Sprint ≥ 90)</h2>
            <p class="card-desc">多源共振达到 90 分自动进入绿色 DAG 并发通道，极速生成图文与 30s 速报短视频</p>
          </div>
          <button class="btn btn-secondary btn-sm" id="ovGoSources">查看全部聚类</button>
        </div>
        ${
          ov.breaking_candidates.length
            ? ov.breaking_candidates
                .map(
                  (c) => `
                <div style="padding:12px;border:1px solid var(--border);border-radius:10px;margin-bottom:10px;background:var(--bg-subtle);">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
                    <span class="pill pill-warm">共振分 ${c.resonance_score} · ${c.signal_count} 源印证</span>
                    <button class="btn btn-primary btn-sm sprint-trigger-btn" data-id="${c.id}">一键极速抢跑首发</button>
                  </div>
                  <div style="font-weight:700;margin-top:8px;">${escapeHtml(c.canonical_title)}</div>
                </div>`
                )
                .join("")
            : `<div class="empty-box">暂无共振分 ≥ 90 的突发热点，可在「全球信源」投喂多源热点触发。</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🏆 A/B 封面与钩子赛马胜出榜</h2>
            <p class="card-desc">自动追踪多版本钩子早期互动率，胜出公式一键反哺爆款基因库</p>
          </div>
          <button class="btn btn-secondary btn-sm" id="ovGoFactory">前往内容工厂</button>
        </div>
        ${
          ov.ab_winners.length
            ? ov.ab_winners
                .map(
                  (w) => `
                <div style="padding:10px 12px;border:1px solid var(--border);border-radius:9px;margin-bottom:8px;">
                  <div class="btn-row">
                    <span class="pill pill-green">胜出组 ${escapeHtml(w.ab_group)} · ${escapeHtml(w.ab_hook_style)}</span>
                    <span class="pill pill-neutral">${escapeHtml(w.platform)}</span>
                    <span class="pill pill-blue">质检 ${w.quality_score}</span>
                  </div>
                  <div style="font-weight:600;margin-top:6px;">${escapeHtml(w.title)}</div>
                </div>`
                )
                .join("")
            : `<div class="empty-box">在内容工厂开启 A/B 赛马并在管道页点击评优后，胜出钩子将展示在此。</div>`
        }
      </div>
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🖥 三模执行集群实时态势</h2>
            <p class="card-desc">出向 WebSocket 配对认证 · 国内账号严格隔离海外机房 IP</p>
          </div>
          <button class="btn btn-secondary btn-sm" id="ovGoExecutors">管理节点与接管台</button>
        </div>
        ${
          nodesData.nodes.length
            ? `<div class="table-wrap"><table><thead><tr><th>节点名称</th><th>地域</th><th>能力</th><th>状态</th></tr></thead><tbody>
                ${nodesData.nodes
                  .map(
                    (n) => `<tr>
                    <td><strong>${escapeHtml(n.name)}</strong><div class="mono muted">${escapeHtml(n.pairing_token_prefix)}...</div></td>
                    <td><span class="pill ${n.region === "china" ? "pill-warm" : "pill-blue"}">${escapeHtml(n.region)}</span></td>
                    <td>${(n.capabilities || []).map((c) => `<span class="pill pill-neutral">${escapeHtml(c)}</span>`).join(" ")}</td>
                    <td><span class="pill ${n.live_connected ? "pill-green" : "pill-neutral"}">${n.live_connected ? "在线实时" : escapeHtml(n.status)}</span></td>
                  </tr>`
                  )
                  .join("")}
              </tbody></table></div>`
            : `<div class="empty-box">尚未注册远程节点（本地 Chrome CDP 热池与官方 API 已就绪）。</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">⏱ 后台常驻调度引擎 (APScheduler)</h2>
            <p class="card-desc">信源轮询 · 管道定时 · 到期发布派发 · 6h 登录态巡检 · 00:00 配额重置 · 24h/7d 数据回流</p>
          </div>
          <span class="pill ${sched.running ? "pill-green" : "pill-amber"}">${sched.running ? "运行中" : "已停止"}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>常驻任务</th><th>下次执行 (UTC)</th></tr></thead>
            <tbody>
              ${(sched.jobs || [])
                .map(
                  (j) => `<tr><td class="mono">${escapeHtml(j.id)}</td><td class="mono muted">${escapeHtml(j.next_run_time || "-")}</td></tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  document.getElementById("ovGoSources")?.addEventListener("click", () => ctx.navigateTo("sources"));
  document.getElementById("ovGoFactory")?.addEventListener("click", () => ctx.navigateTo("factory"));
  document.getElementById("ovGoExecutors")?.addEventListener("click", () => ctx.navigateTo("executors"));

  container.querySelectorAll(".sprint-trigger-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      btn.textContent = "DAG 极速生产中...";
      try {
        const res = await api(`/api/content/breaking-sprint/${btn.dataset.id}`, { method: "POST" });
        toast(`Breaking Sprint 完成：生成 ${res.variants_count} 个变体，派发 ${res.jobs.length} 个发布任务`);
        ctx.refreshGlobalHeader();
        ctx.navigateTo("factory");
      } catch (err) {
        toast(`极速抢跑失败：${err.message}`, "err");
        btn.disabled = false;
        btn.textContent = "一键极速抢跑首发";
      }
    });
  });
}
