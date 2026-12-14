/**
 * View 3: AI 内容与视频工厂 (DAG Producer + Online Editor + 4-Theme Live Rerender + Partial Rewrite + Card Gallery + Video Player)
 */
import { api, escapeHtml, openModal, toast } from "../api.js";

export async function renderFactory(container, ctx) {
  const [clusters, masters, themes, accounts] = await Promise.all([
    api("/api/sources/clusters"),
    api("/api/content/masters"),
    api("/api/content/themes"),
    api("/api/accounts"),
  ]);

  const preselectedCluster = ctx.params?.clusterId || clusters[0]?.id || "";

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">⚙ 全链路 DAG 并发内容 & 短视频生产台</h2>
          <p class="card-desc">冻结母稿 + 证据包 → 三角色对抗编辑部（Writer × Fact-Checker × Critic）→ 并发渲染 3:4 杂志卡片与 Ken Burns 动效短视频</p>
        </div>
      </div>
      <div class="form-grid">
        <div class="form-field full">
          <label class="form-label">选择语义事件簇 (EventCluster)</label>
          <select id="facCluster">
            ${clusters
              .map(
                (c) => `<option value="${c.id}" ${c.id === preselectedCluster ? "selected" : ""}>[共振 ${c.resonance_score} · ${c.signal_count}源] ${escapeHtml(c.canonical_title)}</option>`
              )
              .join("")}
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">目标语种与流向</label>
          <select id="facLang">
            <option value="zh">中文输出（外转中信息差 / 国内首发）</option>
            <option value="en">英文输出（中转外 / 全球出海）</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">杂志级视觉主题（Playwright 2x DPR）</label>
          <select id="facTheme">
            ${themes.map((t) => `<option value="${t.key}">${escapeHtml(t.name)}</option>`).join("")}
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">生产组合（并发 DAG 执行）</label>
          <select id="facPreset">
            <option value="full">小红书 3:4 卡片 + 抖音多分镜短视频 + 公众号长文 + X Thread</option>
            <option value="cn_dual">小红书 3:4 卡片 + 抖音多分镜短视频（快速双模态）</option>
            <option value="cards_only">小红书 3:4 杂志图文卡片</option>
            <option value="video_dub">外网视频翻译配音二创（双语 ASS + 音画对齐）</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">增长增强选项</label>
          <div class="btn-row" style="padding-top:6px;">
            <label style="display:flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="facAb" checked /> 开启 A/B 封面与钩子赛马 (2组)</label>
            <label style="display:flex;align-items:center;gap:6px;font-size:13px;"><input type="checkbox" id="facSprint" /> 极速抢跑模式</label>
          </div>
        </div>
      </div>
      <div class="btn-row" style="margin-top:14px;">
        <button class="btn btn-primary" id="btnStartProduce">🚀 启动 DAG 并发全模态生产</button>
        <span class="muted" id="produceStatusText"></span>
      </div>
    </div>

    <div class="section-gap">
      ${
        masters.length
          ? masters
              .map((m) => renderMasterBlock(m, themes, accounts))
              .join("")
          : `<div class="empty-box">暂无已生产母稿，点击上方按钮即可实时渲染 3:4 杂志卡片与 1080×1920 动效短视频。</div>`
      }
    </div>
  `;

  document.getElementById("btnStartProduce").onclick = async () => {
    const btn = document.getElementById("btnStartProduce");
    const statusTxt = document.getElementById("produceStatusText");
    btn.disabled = true;
    statusTxt.textContent = "正在并发运行 Writer × Fact-Checker × Critic、Playwright 渲染与 FFmpeg 视频压制...";

    const preset = document.getElementById("facPreset").value;
    let platforms = ["xiaohongshu", "douyin", "wechat_mp", "x_twitter"];
    let modalities = ["image_cards", "short_video", "long_article", "thread"];
    let videoDubUrl = "";
    if (preset === "cn_dual") {
      platforms = ["xiaohongshu", "douyin"];
      modalities = ["image_cards", "short_video"];
    } else if (preset === "cards_only") {
      platforms = ["xiaohongshu"];
      modalities = ["image_cards"];
    } else if (preset === "video_dub") {
      platforms = ["douyin"];
      modalities = ["short_video"];
      videoDubUrl = "https://www.youtube.com/watch?v=demo_omni_v2";
    }

    try {
      const res = await api("/api/content/produce", {
        method: "POST",
        body: {
          cluster_id: document.getElementById("facCluster").value || null,
          platforms,
          modalities,
          target_language: document.getElementById("facLang").value,
          theme: document.getElementById("facTheme").value,
          ab_testing: document.getElementById("facAb").checked,
          ab_variants_count: 2,
          breaking_sprint: document.getElementById("facSprint").checked,
          video_dub_source_url: videoDubUrl,
        },
      });
      toast(`DAG 生产完成！共 ${res.variants.length} 个变体，总耗时 ${res.dag_metrics.dag_total_elapsed_ms}ms`);
      ctx.refreshGlobalHeader();
      renderFactory(container, ctx);
    } catch (err) {
      toast(`生产失败：${err.message}`, "err");
      btn.disabled = false;
      statusTxt.textContent = "";
    }
  };

  bindVariantInteractions(container, ctx);
}

function renderMasterBlock(m, themes, accounts) {
  const dag = m.editorial_report || {};
  return `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="btn-row" style="margin-bottom:6px;">
            <span class="pill pill-warm">冻结母稿 · ${escapeHtml(m.language.toUpperCase())}</span>
            <span class="pill pill-green">综合质检 ${m.quality_score}</span>
            ${m.breaking_sprint ? `<span class="pill pill-red">⚡ Breaking Sprint</span>` : ""}
            <span class="pill pill-neutral">DAG 总耗时 ${dag.dag_total_elapsed_ms || "-"}ms (串行等效 ${dag.sum_node_elapsed_ms || "-"}ms)</span>
            <span class="pill pill-blue">证据源 ${(m.evidence_pack || []).length} 篇</span>
          </div>
          <h2 class="card-title">${escapeHtml(m.title)}</h2>
        </div>
        <button class="btn btn-secondary btn-sm ab-eval-btn" data-master="${m.id}">🏆 A/B 赛马评优</button>
      </div>

      <div style="display:flex;flex-direction:column;gap:16px;">
        ${(m.variants || []).map((v) => renderVariantCard(v, themes, accounts)).join("")}
      </div>
    </div>
  `;
}

function renderVariantCard(v, themes, accounts) {
  const images = (v.media_assets || []).filter((a) => a.kind !== "video" && a.kind !== "video_dub");
  const videos = (v.media_assets || []).filter((a) => a.kind === "video" || a.kind === "video_dub");
  const report = v.editorial_report || {};
  const matchingAccs = accounts.filter((a) => a.platform === v.platform);
  const targetAccs = matchingAccs.length ? matchingAccs : accounts;

  return `
    <div class="variant-box" data-variant="${v.id}" style="border:1.5px solid ${v.ab_winner ? "var(--green)" : "var(--border)"};border-radius:12px;padding:16px;background:var(--bg-subtle);">
      <div class="btn-row" style="justify-content:space-between;margin-bottom:10px;">
        <div class="btn-row">
          <span class="pill pill-blue">${escapeHtml(v.platform)}</span>
          <span class="pill pill-neutral">${escapeHtml(v.modality)}</span>
          <span class="pill ${v.ab_winner ? "pill-green" : "pill-warm"}">${v.ab_winner ? "🏆 胜出组 " : "A/B 组 "}${escapeHtml(v.ab_group)} (${escapeHtml(v.ab_hook_style)})</span>
          <span class="pill ${v.quality_score >= 85 ? "pill-green" : "pill-amber"}">三角色质检 ${v.quality_score} · 重写 ${v.rewrite_rounds} 轮</span>
          <span class="pill pill-neutral">主题 ${escapeHtml(v.theme)}</span>
        </div>
        <button class="btn btn-ghost btn-sm show-report-btn" data-report='${escapeHtml(JSON.stringify(report))}'>查看三角色审稿报告</button>
      </div>

      <div class="grid-split">
        <div>
          <div class="form-field">
            <label class="form-label">在线微调标题</label>
            <input class="var-title-input" type="text" value="${escapeHtml(v.title)}" />
          </div>
          <div class="form-field" style="margin-top:8px;">
            <label class="form-label">在线微调正文</label>
            <textarea class="var-body-input" rows="5">${escapeHtml(v.body)}</textarea>
          </div>
          <div class="form-field" style="margin-top:8px;">
            <label class="form-label">标签 (空格分隔)</label>
            <input class="var-tags-input" type="text" value="${escapeHtml((v.hashtags || []).join(" "))}" />
          </div>

          <div class="btn-row" style="margin-top:10px;">
            <button class="btn btn-primary btn-sm save-var-btn" data-id="${v.id}">保存编辑</button>
            <button class="btn btn-secondary btn-sm rewrite-var-btn" data-id="${v.id}" data-field="title">✨ 局部重写标题</button>
            <button class="btn btn-secondary btn-sm rewrite-var-btn" data-id="${v.id}" data-field="hook">✨ 局部强化开头</button>
            <select class="theme-switch-select" data-id="${v.id}" style="width:auto;padding:5px 8px;font-size:12px;">
              ${themes.map((t) => `<option value="${t.key}" ${t.key === v.theme ? "selected" : ""}>${escapeHtml(t.name)}</option>`).join("")}
            </select>
            <button class="btn btn-secondary btn-sm rerender-theme-btn" data-id="${v.id}">🎨 切换主题实时重渲染</button>
          </div>

          <div class="divider"></div>
          <div class="btn-row">
            <select class="pub-acc-select" style="width:auto;min-width:200px;padding:6px 9px;font-size:12px;">
              ${targetAccs.map((a) => `<option value="${a.id}">${escapeHtml(a.display_name)} (${escapeHtml(a.platform)} · ${escapeHtml(a.publish_mode)})</option>`).join("")}
            </select>
            <button class="btn btn-green btn-sm dispatch-pub-btn" data-id="${v.id}" data-risk="">🚀 一键发布</button>
            <button class="btn btn-secondary btn-sm dispatch-pub-btn" data-id="${v.id}" data-risk="slider">🛡 测试风控拦截接管</button>
          </div>
        </div>

        <div>
          ${
            videos.length
              ? videos
                  .map(
                    (vid) => `
                  <div>
                    <div class="form-label" style="margin-bottom:6px;">🎬 多分镜动效 MP4 (${vid.width}×${vid.height} · ${vid.duration}s · ${escapeHtml(vid.tts_engine || "audio")})</div>
                    <video class="video-player" controls preload="metadata" src="${escapeHtml(vid.signed_url)}"></video>
                    <div class="mono muted" style="margin-top:4px;">ffprobe: ${vid.ffprobe?.ok ? "PASS" : "FAIL"} · sha256: ${escapeHtml((vid.sha256 || "").slice(0, 14))}...</div>
                  </div>`
                  )
                  .join("")
              : ""
          }
          ${
            images.length
              ? `
                <div class="form-label" style="margin-top:${videos.length ? "12px" : "0"};">🖼 杂志级高清卡片画廊 (${images.length} 张 · Playwright 2x DPR)</div>
                <div class="card-gallery">
                  ${images
                    .map(
                      (img) => `
                    <div class="card-thumb">
                      <img src="${escapeHtml(img.signed_url)}" alt="${escapeHtml(img.filename)}" class="preview-img-click" />
                      <div class="card-thumb-meta">
                        <span>${escapeHtml(img.filename)}</span>
                        <span>${img.width}×${img.height}</span>
                      </div>
                    </div>`
                    )
                    .join("")}
                </div>`
              : ""
          }
        </div>
      </div>
    </div>
  `;
}

function bindVariantInteractions(container, ctx) {
  container.querySelectorAll(".save-var-btn").forEach((btn) => {
    btn.onclick = async () => {
      const box = btn.closest(".variant-box");
      const title = box.querySelector(".var-title-input").value.trim();
      const body = box.querySelector(".var-body-input").value.trim();
      const hashtags = box.querySelector(".var-tags-input").value.trim().split(/\s+/).filter(Boolean);
      try {
        await api(`/api/content/variants/${btn.dataset.id}`, {
          method: "PATCH",
          body: { title, body, hashtags },
        });
        toast("已保存在线微调内容");
      } catch (err) {
        toast(`保存失败：${err.message}`, "err");
      }
    };
  });

  container.querySelectorAll(".rewrite-var-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await api(`/api/content/variants/${btn.dataset.id}/partial-rewrite`, {
          method: "POST",
          body: { field: btn.dataset.field, instruction: "增强前 3 秒钩子、提高数据密度、消除 AI 腔" },
        });
        toast("局部重写完成！");
        renderFactory(container, ctx);
      } catch (err) {
        toast(`重写失败：${err.message}`, "err");
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll(".rerender-theme-btn").forEach((btn) => {
    btn.onclick = async () => {
      const box = btn.closest(".variant-box");
      const newTheme = box.querySelector(".theme-switch-select").value;
      btn.disabled = true;
      btn.textContent = "重渲染中...";
      try {
        await api(`/api/content/variants/${btn.dataset.id}/rerender-theme`, {
          method: "POST",
          body: { theme: newTheme },
        });
        toast(`已切换至「${newTheme}」主题并重新渲染高清素材`);
        renderFactory(container, ctx);
      } catch (err) {
        toast(`重渲染失败：${err.message}`, "err");
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll(".dispatch-pub-btn").forEach((btn) => {
    btn.onclick = async () => {
      const box = btn.closest(".variant-box");
      const accountId = box.querySelector(".pub-acc-select").value;
      const risk = btn.dataset.risk || "";
      btn.disabled = true;
      try {
        const res = await api("/api/publish/dispatch", {
          method: "POST",
          body: { variant_id: btn.dataset.id, account_id: accountId, simulate_risk: risk, execute_now: true },
        });
        const st = res.job.status;
        if (st === "risk_paused") {
          toast(`已触发风控暂停 (${res.job.risk_type})！账号已锁，正在跳转实时接管台...`, "err");
          ctx.refreshGlobalHeader();
          ctx.navigateTo("executors");
        } else {
          toast(`发布任务状态：${st}（驱动引擎：${res.job.driver_used || "queued"}）`);
          ctx.refreshGlobalHeader();
        }
      } catch (err) {
        toast(`派发失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
      }
    };
  });

  container.querySelectorAll(".ab-eval-btn").forEach((btn) => {
    btn.onclick = async () => {
      try {
        const res = await api(`/api/content/masters/${btn.dataset.master}/ab-evaluate`, { method: "POST" });
        toast(`A/B 赛马胜出：${res.winner.ab_group} 组 (${res.winner.ab_hook_style})，已晋升爆款基因库！`);
        renderFactory(container, ctx);
      } catch (err) {
        toast(`评优失败：${err.message}`, "err");
      }
    };
  });

  container.querySelectorAll(".show-report-btn").forEach((btn) => {
    btn.onclick = () => {
      const rep = JSON.parse(btn.dataset.report || "{}");
      openModal(
        "三角色对抗编辑部审稿报告 (Writer × Fact-Checker × Red-Team Critic)",
        `<div class="code-box">${escapeHtml(JSON.stringify(rep, null, 2))}</div>`
      );
    };
  });

  container.querySelectorAll(".preview-img-click").forEach((img) => {
    img.onclick = () => {
      openModal("高清杂志卡片原图预览", `<img src="${escapeHtml(img.src)}" style="width:100%;border-radius:10px;" />`);
    };
  });
}
