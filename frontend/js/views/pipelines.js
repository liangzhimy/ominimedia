/**
 * View 4: 全自动管道与 AI MCN 增长引擎 (Pipelines + Auto-Engagement + Warmup Discovery + Self-Evolving Optimizer & Rollback)
 */
import { api, escapeHtml, toast } from "../api.js";

export async function renderPipelines(container, ctx) {
  const [pipelines, engagements, promptVersions, accounts] = await Promise.all([
    api("/api/pipelines"),
    api("/api/pipelines/growth/engagement"),
    api("/api/pipelines/growth/prompt-versions"),
    api("/api/accounts"),
  ]);

  const accMap = Object.fromEntries(accounts.map((a) => [a.id, a]));

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">🔄 全自动内容编排管道（国内外自由流向）</h2>
          <p class="card-desc">支持外转中信息差、中转外、同源双语矩阵；内置 Breaking Sprint 与 A/B 赛马开关</p>
        </div>
      </div>
      <div class="grid-2">
        ${pipelines
          .map(
            (p) => `
          <div style="border:1px solid var(--border);border-radius:11px;padding:15px;background:var(--bg-subtle);">
            <div class="btn-row" style="justify-content:space-between;">
              <strong>${escapeHtml(p.name)}</strong>
              <span class="pill ${p.enabled ? "pill-green" : "pill-neutral"}">${p.enabled ? "已启用" : "暂停"}</span>
            </div>
            <p class="muted" style="margin:6px 0 10px;">${escapeHtml(p.description)}</p>
            <div class="btn-row" style="margin-bottom:10px;">
              <span class="pill pill-neutral mono">${escapeHtml(p.schedule_cron)}</span>
              <span class="pill pill-warm">主题 ${escapeHtml(p.theme)}</span>
              ${p.breaking_sprint_enabled ? `<span class="pill pill-red">⚡ Sprint</span>` : ""}
              ${p.ab_testing_enabled ? `<span class="pill pill-blue">A/B ×${p.ab_variants_count}</span>` : ""}
            </div>
            <button class="btn btn-primary btn-sm run-pip-btn" data-id="${p.id}">立即触发全自动执行</button>
          </div>`
          )
          .join("")}
      </div>
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">💬 发布后自动互动引擎 (Auto-Engagement)</h2>
            <p class="card-desc">基于人设自动回复普通评论；投诉/敏感评论自动拦截转人工待审</p>
          </div>
          <button class="btn btn-primary btn-sm" id="btnRunEngage">执行一次评论巡检</button>
        </div>
        ${
          engagements.length
            ? engagements
                .slice(0, 8)
                .map(
                  (e) => `
                <div style="border:1px solid var(--border);border-radius:9px;padding:10px 12px;margin-bottom:8px;">
                  <div class="btn-row" style="justify-content:space-between;">
                    <div class="btn-row">
                      <span class="pill ${e.requires_approval ? "pill-red" : "pill-green"}">${e.requires_approval ? "⚠ 敏感待人工审批" : escapeHtml(e.status)}</span>
                      <span class="pill pill-neutral">${escapeHtml(e.task_type)}</span>
                      <strong>${escapeHtml(e.comment_author || "系统任务")}</strong>
                    </div>
                    ${
                      e.requires_approval && e.status === "pending"
                        ? `<button class="btn btn-green btn-sm approve-eng-btn" data-id="${e.id}">审批并发送</button>`
                        : ""
                    }
                  </div>
                  <div class="muted" style="margin-top:5px;">原评论：${escapeHtml(e.comment_text)}</div>
                  <div style="margin-top:4px;font-size:12.5px;"><strong>回复/结果：</strong>${escapeHtml(e.proposed_reply)}</div>
                </div>`
                )
                .join("")
            : `<div class="empty-box">点击右上角按钮立即模拟巡检新帖评论并触发自动/待审分流。</div>`
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🌱 养号 + 挖爆款一体化任务 (Warmup & Discovery)</h2>
            <p class="card-desc">低频拟人浏览/点赞养垂类标签，同时将高赞对标内容自动写入 Signal 池</p>
          </div>
        </div>
        <div class="form-field">
          <label class="form-label">垂类养号与挖爆款关键词</label>
          <input id="warmupKeyword" type="text" value="AI Agent 自动化内容工厂" />
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button class="btn btn-primary" id="btnRunWarmup">立即执行养号 + 挖爆款</button>
        </div>
        <div class="divider"></div>
        <div class="card-header" style="padding-bottom:8px;margin-bottom:10px;">
          <div>
            <h2 class="card-title">🧠 自进化优化飞轮 (Self-Evolving Optimizer)</h2>
            <p class="card-desc">复盘 24h/7d 指标自动更新信源权重与账号人设，支持版本历史一键回滚</p>
          </div>
          <button class="btn btn-green btn-sm" id="btnRunOptimizer">运行自进化优化</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>账号</th><th>版本</th><th>优化理由</th><th>状态 / 操作</th></tr></thead>
            <tbody>
              ${promptVersions
                .slice(0, 10)
                .map((pv) => {
                  const acc = accMap[pv.account_id];
                  return `<tr>
                    <td>${escapeHtml(acc ? acc.display_name : pv.account_id)}</td>
                    <td><span class="pill ${pv.is_active ? "pill-green" : "pill-neutral"}">v${pv.version_number}</span></td>
                    <td class="muted">${escapeHtml((pv.rationale || "").slice(0, 72))}</td>
                    <td>
                      ${
                        pv.is_active
                          ? `<span class="pill pill-warm">当前生效</span>`
                          : `<button class="btn btn-secondary btn-sm rollback-pv-btn" data-id="${pv.id}">一键回滚至此版</button>`
                      }
                    </td>
                  </tr>`;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  container.querySelectorAll(".run-pip-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = "全自动运行中...";
      try {
        const res = await api(`/api/pipelines/${btn.dataset.id}/run`, { method: "POST" });
        toast(`管道运行完成：生成 ${res.variants_count} 个变体，派发 ${res.jobs.length} 个任务`);
        ctx.refreshGlobalHeader();
        renderPipelines(container, ctx);
      } catch (err) {
        toast(`管道执行失败：${err.message}`, "err");
        btn.disabled = false;
        btn.textContent = "立即触发全自动执行";
      }
    };
  });

  document.getElementById("btnRunEngage").onclick = async () => {
    try {
      const res = await api("/api/pipelines/growth/engagement/run", { method: "POST" });
      toast(`评论巡检完成：处理 ${res.created} 条互动（敏感投诉已自动隔离待审）`);
      renderPipelines(container, ctx);
    } catch (err) {
      toast(`巡检失败：${err.message}`, "err");
    }
  };

  container.querySelectorAll(".approve-eng-btn").forEach((btn) => {
    btn.onclick = async () => {
      await api(`/api/pipelines/growth/engagement/${btn.dataset.id}/approve`, { method: "POST" });
      toast("已审批并发送回复");
      renderPipelines(container, ctx);
    };
  });

  document.getElementById("btnRunWarmup").onclick = async () => {
    const kw = document.getElementById("warmupKeyword").value.trim() || "AI Agent";
    try {
      const res = await api(`/api/pipelines/growth/warmup/run?keyword=${encodeURIComponent(kw)}`, { method: "POST" });
      toast(`养号完成：覆盖 ${res.accounts_warmed} 个账号，新挖掘 ${res.discovered_signal_ids.length} 条高赞信号入库`);
      renderPipelines(container, ctx);
    } catch (err) {
      toast(`养号失败：${err.message}`, "err");
    }
  };

  document.getElementById("btnRunOptimizer").onclick = async () => {
    try {
      const res = await api("/api/pipelines/growth/optimizer/run", { method: "POST" });
      toast(`自进化完成：已生成 ${res.prompt_versions.length} 个新 Prompt 版本并更新 ${res.updated_source_weights} 个信源权重`);
      renderPipelines(container, ctx);
    } catch (err) {
      toast(`优化失败：${err.message}`, "err");
    }
  };

  container.querySelectorAll(".rollback-pv-btn").forEach((btn) => {
    btn.onclick = async () => {
      try {
        const res = await api(`/api/pipelines/growth/prompt-versions/${btn.dataset.id}/rollback`, { method: "POST" });
        toast(`已回滚至人设版本 v${res.version_number} 及对应信源权重`);
        renderPipelines(container, ctx);
      } catch (err) {
        toast(`回滚失败：${err.message}`, "err");
      }
    };
  });
}
