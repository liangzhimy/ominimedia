/**
 * View 10 (v3.0): 品牌知识库 (RAG) · 竞品雷达与爆款拆解 · 广告法合规体检 · 变现短链 ROI 看板
 */
import { api, closeModal, escapeHtml, openModal, toast } from "../api.js";
import {
  renderAccountHeatmap,
  renderAreaTrendChart,
  renderHorizontalBarChart,
} from "../components/charts.js";

function buildSafeHighlightHtml(text, hits = []) {
  if (!hits.length) return escapeHtml(text);
  let html = escapeHtml(text);
  const seen = new Set();
  hits.forEach((h) => {
    const term = String(h.matched_text || h.term || h.pattern || "").trim();
    if (!term || seen.has(term)) return;
    seen.add(term);
    const cls = h.severity === "block" ? "compliance-mark-block" : "compliance-mark-warn";
    const escTerm = escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const tip = escapeHtml(h.replacement_hint ? `建议替换：${h.replacement_hint}` : h.category || "风险词");
    html = html.replace(new RegExp(escTerm, "gi"), (m) => `<mark class="${cls}" title="${tip}">${m}</mark>`);
  });
  return html;
}

export async function renderIntelligence(container, ctx = {}) {
  let activeTab = ctx?.params?.tab || "brand";
  if (!["brand", "competitors", "compliance", "roi"].includes(activeTab)) {
    activeTab = "brand";
  }

  container.innerHTML = `
    <div class="tab-bar" id="intelTabBar">
      <button type="button" class="tab-btn ${activeTab === "brand" ? "active" : ""}" id="tabBtnBrand" data-tab="brand">📚 品牌知识库 & Brand Kit RAG</button>
      <button type="button" class="tab-btn ${activeTab === "competitors" ? "active" : ""}" id="tabBtnCompetitors" data-tab="competitors">🎯 竞品雷达 & 3× 异常爆款拆解</button>
      <button type="button" class="tab-btn ${activeTab === "compliance" ? "active" : ""}" id="tabBtnCompliance" data-tab="compliance">🛡 广告法合规体检 & 账号防关联</button>
      <button type="button" class="tab-btn ${activeTab === "roi" ? "active" : ""}" id="tabBtnRoi" data-tab="roi">💰 变现归因短链 CRM & ROI</button>
    </div>
    <div id="intelTabPanel">
      <div class="loading-box">正在加载智能中台模块...</div>
    </div>
  `;

  const panel = container.querySelector("#intelTabPanel");

  async function loadTab(tabKey) {
    activeTab = tabKey;
    container.querySelectorAll("#intelTabBar .tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === activeTab);
    });
    panel.innerHTML = `<div class="loading-box">正在拉取数据...</div>`;
    try {
      if (activeTab === "brand") await renderBrandTab(panel, ctx);
      else if (activeTab === "competitors") await renderCompetitorsTab(panel, ctx);
      else if (activeTab === "compliance") await renderComplianceTab(panel, ctx);
      else if (activeTab === "roi") await renderRoiTab(panel, ctx);
    } catch (err) {
      panel.innerHTML = `<div class="card"><h3 style="color:var(--red);">模块加载失败</h3><p>${escapeHtml(err.message)}</p></div>`;
      toast(`加载失败：${err.message}`, "err");
    }
  }

  container.querySelectorAll("#intelTabBar .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => loadTab(btn.dataset.tab));
  });

  await loadTab(activeTab);
}

/* ============================================================================
 * Tab 1: Brand Knowledge Docs & Brand Kit RAG
 * ========================================================================== */
async function renderBrandTab(panel, ctx) {
  const docsRes = await api("/api/v3/brand/docs").catch(() => []);
  const docs = Array.isArray(docsRes) ? docsRes : docsRes?.docs || docsRes?.items || [];

  panel.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">➕ 入库品牌知识文档 & Brand Kit</h2>
            <p class="card-desc">录入产品卖点、视觉色板与专属水印，生产工厂将自动通过 RAG 注入品牌调性</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">文档标题</label>
            <input type="text" id="brandDocTitle" placeholder="例如：OmniMedia 2026 核心产品手册" />
          </div>
          <div class="form-field">
            <label class="form-label">文档类型</label>
            <select id="brandDocType">
              <option value="brand_kit">品牌规范 (brand_kit)</option>
              <option value="product_sheet">产品卖点表 (product_sheet)</option>
              <option value="article">标杆范文 (article)</option>
              <option value="pdf">白皮书/PDF 摘录 (pdf)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">品牌主色 / 强调色 (Palette)</label>
            <div class="btn-row">
              <input type="color" id="brandColorPrimary" value="#C4532D" style="width:46px;height:34px;padding:2px;border-radius:6px;border:1px solid var(--border-strong);" />
              <input type="color" id="brandColorAccent" value="#1B6B46" style="width:46px;height:34px;padding:2px;border-radius:6px;border:1px solid var(--border-strong);" />
              <span class="muted">自动应用于信息图与卡片渲染</span>
            </div>
          </div>
          <div class="form-field">
            <label class="form-label">视觉专属水印文案</label>
            <input type="text" id="brandWatermark" placeholder="例如：@OmniMedia官方出品" />
          </div>
          <div class="form-field full">
            <label class="form-label">知识正文内容（自动切片向量化索引）</label>
            <textarea id="brandDocContent" rows="4" placeholder="输入品牌定位、禁用表述、核心数据案例、FAQ 或目标受众画像..."></textarea>
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" class="btn btn-primary" id="btnAddBrandDoc">📥 保存并建立 RAG 索引</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🔎 品牌知识语义 Top-K RAG 检索测试器</h2>
            <p class="card-desc">实时验证生产管线调用品牌知识库时的 Top-K 语义召回质量与匹配分</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field" style="grid-column:span 1;">
            <label class="form-label">检索意图 / 创作主题</label>
            <input type="text" id="brandSearchQuery" value="AI 内容工厂 品牌视觉规范 卖点" placeholder="输入查询词..." />
          </div>
          <div class="form-field">
            <label class="form-label">召回条数 (top_k)</label>
            <input type="number" id="brandSearchTopK" value="3" min="1" max="10" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" class="btn btn-primary btn-sm" id="btnRunBrandSearch">执行语义检索</button>
        </div>
        <div id="brandSearchResults" style="margin-top:14px;">
          <div class="empty-box" style="padding:20px;">输入主题点击「执行语义检索」查看 Top-K 命中切片。</div>
        </div>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">📚 已入库品牌知识文档 (${docs.length})</h2>
          <p class="card-desc">当前工作区隔离生效的品牌知识切片与视觉 Brand Kit</p>
        </div>
      </div>
      ${
        docs.length
          ? `<div class="table-wrap"><table>
              <thead><tr><th>标题与类型</th><th>Brand Palette & 水印</th><th>内容摘要</th><th>切片</th><th>操作</th></tr></thead>
              <tbody>
                ${docs
                  .map((doc) => {
                    const pal = doc.brand_palette || doc.brand_palette_json || {};
                    const chunks = doc.chunks || doc.chunks_json || [];
                    const swatchHtml = Object.entries(pal)
                      .map(
                        ([k, v]) =>
                          `<span class="pill pill-neutral" style="gap:4px;"><span style="width:10px;height:10px;border-radius:50%;background:${escapeHtml(String(v))};display:inline-block;border:1px solid rgba(0,0,0,0.15);"></span>${escapeHtml(k)}</span>`
                      )
                      .join(" ");
                    return `
                      <tr>
                        <td>
                          <strong>${escapeHtml(doc.title)}</strong>
                          <div style="margin-top:4px;"><span class="pill pill-blue">${escapeHtml(doc.doc_type || "brand_kit")}</span></div>
                        </td>
                        <td>
                          <div class="btn-row">${swatchHtml || `<span class="muted">默认色板</span>`}</div>
                          ${doc.watermark_text ? `<div class="mono muted" style="margin-top:4px;">水印: ${escapeHtml(doc.watermark_text)}</div>` : ""}
                        </td>
                        <td class="muted" style="max-width:340px;">${escapeHtml((doc.content || "").slice(0, 120))}${(doc.content || "").length > 120 ? "…" : ""}</td>
                        <td><span class="pill pill-green">${chunks.length || doc.chunk_count || 1} 切片</span></td>
                        <td><button type="button" class="btn btn-danger btn-sm del-brand-doc-btn" data-id="${escapeHtml(doc.id)}">删除</button></td>
                      </tr>
                    `;
                  })
                  .join("")}
              </tbody>
            </table></div>`
          : `<div class="empty-box">暂无品牌知识文档，请在左上方表单添加第一份 Brand Kit 或产品资料。</div>`
      }
    </div>
  `;

  panel.querySelector("#btnAddBrandDoc").onclick = async () => {
    const title = panel.querySelector("#brandDocTitle").value.trim();
    const content = panel.querySelector("#brandDocContent").value.trim();
    if (!title || !content) {
      toast("请填写文档标题和正文内容", "err");
      return;
    }
    try {
      await api("/api/v3/brand/docs", {
        method: "POST",
        body: {
          title,
          doc_type: panel.querySelector("#brandDocType").value,
          content,
          brand_palette: {
            primary: panel.querySelector("#brandColorPrimary").value,
            accent: panel.querySelector("#brandColorAccent").value,
          },
          watermark_text: panel.querySelector("#brandWatermark").value.trim(),
          enabled: true,
        },
      });
      toast("品牌知识文档已入库并完成切片索引！");
      await renderBrandTab(panel, ctx);
    } catch (err) {
      toast(`保存失败：${err.message}`, "err");
    }
  };

  panel.querySelector("#btnRunBrandSearch").onclick = async () => {
    const query = panel.querySelector("#brandSearchQuery").value.trim();
    const top_k = Math.max(1, Number(panel.querySelector("#brandSearchTopK").value) || 3);
    if (!query) {
      toast("请输入检索关键词", "err");
      return;
    }
    const resBox = panel.querySelector("#brandSearchResults");
    resBox.innerHTML = `<div class="loading-box" style="padding:16px;">检索中...</div>`;
    try {
      const res = await api("/api/v3/brand/search", {
        method: "POST",
        body: { query, top_k },
      });
      const hits = Array.isArray(res) ? res : res?.chunks || res?.results || res?.hits || res?.matches || [];
      if (!hits.length) {
        resBox.innerHTML = `<div class="empty-box" style="padding:16px;">未召回相关品牌知识切片，请先添加品牌文档。</div>`;
        return;
      }
      resBox.innerHTML = hits
        .map((h, i) => {
          const score = Number(h.score ?? h.similarity ?? 0).toFixed(3);
          const snippet = h.text || h.chunk || h.snippet || h.content || "";
          return `
            <div style="border:1px solid var(--border);border-radius:9px;padding:10px 12px;margin-bottom:8px;background:var(--bg-subtle);">
              <div class="btn-row" style="justify-content:space-between;">
                <strong>#${i + 1} ${escapeHtml(h.title || h.doc_title || "品牌文档")}</strong>
                <span class="pill pill-green mono">相似度 ${score}</span>
              </div>
              <div style="font-size:12.5px;color:var(--ink-secondary);margin-top:5px;line-height:1.6;">${escapeHtml(snippet)}</div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      resBox.innerHTML = `<div class="empty-box" style="color:var(--red);">检索失败：${escapeHtml(err.message)}</div>`;
    }
  };

  panel.querySelectorAll(".del-brand-doc-btn").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/api/v3/brand/docs/${btn.dataset.id}`, { method: "DELETE" });
        toast("已删除品牌知识文档");
        await renderBrandTab(panel, ctx);
      } catch (err) {
        toast(`删除失败：${err.message}`, "err");
      }
    };
  });
}

/* ============================================================================
 * Tab 2: Competitor Radar & 3x Outlier Deconstruction
 * ========================================================================== */
function renderDeconstructBody(data = {}, postTitle = "") {
  const decomp = data.deconstruction || data.deconstruction_json || data;
  const formula = decomp.title_formula || decomp.hook_formula || "痛点反差 + 具体数字 + 行动结果";
  const hookType = decomp.hook_type || decomp.hook_style || "contrarian_data";
  const beats = Array.isArray(decomp.pacing_beats)
    ? decomp.pacing_beats
    : Array.isArray(decomp.beats)
      ? decomp.beats
      : Array.isArray(decomp.structure)
        ? decomp.structure
        : [];
  const rawCurve = Array.isArray(decomp.emotion_curve)
    ? decomp.emotion_curve
    : [
        { label: "0s 钩子", value: 88 },
        { label: "5s 痛点", value: 64 },
        { label: "15s 反转", value: 92 },
        { label: "25s 干货", value: 80 },
        { label: "35s 转化", value: 95 },
      ];
  const curvePoints = rawCurve.map((pt, idx) =>
    typeof pt === "number"
      ? { label: `节奏 ${idx + 1}`, value: pt }
      : { label: pt.label || pt.phase || pt.time || `P${idx + 1}`, value: Number(pt.intensity ?? pt.score ?? pt.value ?? 70) }
  );

  return `
    <div style="border:1px solid var(--accent);border-radius:10px;padding:14px;background:var(--bg-subtle);margin-top:10px;">
      <div class="btn-row" style="justify-content:space-between;margin-bottom:8px;">
        <strong>🧬 爆款结构拆解：${escapeHtml(postTitle)}</strong>
        <span class="pill pill-warm">${escapeHtml(hookType)}</span>
      </div>
      <div style="padding:10px 12px;border-radius:8px;background:var(--bg-card);border:1px solid var(--border);margin-bottom:10px;">
        <div class="form-label">标题公式 (Title Formula)</div>
        <div style="font-size:14px;font-weight:700;color:var(--accent);margin-top:3px;">${escapeHtml(formula)}</div>
      </div>
      <div class="grid-2">
        <div>
          <div class="form-label" style="margin-bottom:6px;">📈 情绪波动曲线 (Emotion Curve SVG)</div>
          ${renderAreaTrendChart(curvePoints, { valueKey: "value", labelKey: "label", color: "var(--accent)", height: 170 })}
        </div>
        <div>
          <div class="form-label" style="margin-bottom:6px;">🎞 叙事节奏节点 (Pacing Beats)</div>
          ${
            beats.length
              ? beats
                  .map((b, idx) => {
                    const txt = typeof b === "string" ? b : `${b.time || b.phase || `Beat ${idx + 1}`}: ${b.desc || b.note || b.action || JSON.stringify(b)}`;
                    return `<div style="padding:6px 9px;border-left:3px solid var(--accent);background:var(--bg-card);border-radius:6px;margin-bottom:6px;font-size:12.5px;">${escapeHtml(txt)}</div>`;
                  })
                  .join("")
              : `<div class="muted">前 3 秒抛反常识结论 → 中段 3 组实测数据对比 → 尾声留钩子引导收藏评论。</div>`
          }
        </div>
      </div>
    </div>
  `;
}

async function renderCompetitorsTab(panel, ctx) {
  const data = await api("/api/v3/competitors").catch(() => []);
  const accounts = Array.isArray(data) ? data : Array.isArray(data?.accounts) ? data.accounts : [];
  const posts = Array.isArray(data)
    ? data.flatMap((a) => (Array.isArray(a.posts) ? a.posts : []))
    : Array.isArray(data?.posts)
      ? data.posts
      : [];
  posts.sort((a, b) => Number(b.outlier_multiplier || 0) - Number(a.outlier_multiplier || 0));

  panel.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">➕ 添加对标竞品账号</h2>
          <p class="card-desc">持续监测同垂类头部账号，自动识别超过均值 3× 的异常爆款 (Outlier) 并一键拆解跟进</p>
        </div>
      </div>
      <div class="form-grid">
        <div class="form-field">
          <label class="form-label">平台</label>
          <select id="compPlatform">
            <option value="xiaohongshu">小红书 (xiaohongshu)</option>
            <option value="douyin">抖音 (douyin)</option>
            <option value="bilibili">B站 (bilibili)</option>
            <option value="wechat_mp">公众号 (wechat_mp)</option>
            <option value="x_twitter">X / Twitter</option>
            <option value="youtube">YouTube</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">竞品昵称</label>
          <input type="text" id="compDisplayName" placeholder="例如：硅谷AI产品观察" />
        </div>
        <div class="form-field">
          <label class="form-label">账号 Handle / ID</label>
          <input type="text" id="compHandle" placeholder="例如：@silicon_ai_watch" />
        </div>
        <div class="form-field">
          <label class="form-label">基准互动率 (0.01 - 0.50)</label>
          <input type="number" id="compAvgEr" step="0.01" value="0.05" />
        </div>
      </div>
      <div class="btn-row" style="margin-top:12px;">
        <button type="button" class="btn btn-primary btn-sm" id="btnAddCompetitor">添加竞品监控</button>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">📡 已监控竞品账号 (${accounts.length})</h2>
          <p class="card-desc">点击「扫描 3× 异常爆款」立即抓取出圈高倍率爆文</p>
        </div>
      </div>
      ${
        accounts.length
          ? `<div class="grid-3">
              ${accounts
                .map(
                  (a) => `
                <div style="border:1px solid var(--border);border-radius:10px;padding:12px;background:var(--bg-subtle);">
                  <div class="btn-row" style="justify-content:space-between;">
                    <strong>${escapeHtml(a.display_name)}</strong>
                    <span class="pill pill-blue">${escapeHtml(a.platform)}</span>
                  </div>
                  <div class="mono muted" style="margin-top:4px;">${escapeHtml(a.handle)} · 均值互动率 ${(Number(a.avg_engagement_rate || 0.05) * 100).toFixed(1)}%</div>
                  <div class="btn-row" style="margin-top:10px;">
                    <button type="button" class="btn btn-primary btn-sm scan-comp-btn" data-id="${escapeHtml(a.id)}">🔍 扫描 3× 异常爆款</button>
                  </div>
                </div>`
                )
                .join("")}
            </div>`
          : `<div class="empty-box">暂无竞品账号，请在上方添加对标账号后点击扫描。</div>`
      }
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">🔥 竞品爆款与 3× 异常值雷达 (${posts.length})</h2>
          <p class="card-desc">一键拆解标题公式 + 情绪曲线 SVG + 节奏节点，直接晋升为爆款基因或转为事件簇进入生产工厂</p>
        </div>
      </div>
      <div id="compPostsList">
        ${
          posts.length
            ? posts
                .map((p) => {
                  const mult = Number(p.outlier_multiplier || 1);
                  const isOutlier = mult >= 3.0;
                  const existingDecomp = p.deconstruction_json || p.deconstruction;
                  const hasDecomp = existingDecomp && Object.keys(existingDecomp).length > 0;
                  return `
                    <div class="comp-post-card" data-post-id="${escapeHtml(p.id)}" style="border:1px solid ${isOutlier ? "var(--accent)" : "var(--border)"};border-radius:11px;padding:14px;margin-bottom:12px;background:var(--bg-card);">
                      <div class="btn-row" style="justify-content:space-between;">
                        <div class="btn-row">
                          <span class="pill ${isOutlier ? "pill-red" : "pill-warm"}">${isOutlier ? "🔥 异常爆款 " : ""}${mult.toFixed(1)}× 均值</span>
                          <span class="pill pill-blue">${escapeHtml(p.platform)}</span>
                          <span class="pill pill-neutral mono">👁 ${Number(p.views || 0).toLocaleString()} · ❤️ ${Number(p.likes || 0).toLocaleString()}</span>
                          ${p.promoted_pattern_id ? `<span class="pill pill-green">✓ 已晋升爆款基因</span>` : ""}
                        </div>
                        <div class="btn-row">
                          <button type="button" class="btn btn-secondary btn-sm deconstruct-post-btn" data-id="${escapeHtml(p.id)}" data-title="${escapeHtml(p.title)}">🧬 一键拆解</button>
                          <button type="button" class="btn btn-secondary btn-sm promote-post-btn" data-id="${escapeHtml(p.id)}">⭐ 晋升爆款基因</button>
                          <button type="button" class="btn btn-primary btn-sm to-cluster-btn" data-id="${escapeHtml(p.id)}">🚀 转为事件簇跟进</button>
                        </div>
                      </div>
                      <div style="font-weight:700;font-size:14.5px;margin-top:8px;">${escapeHtml(p.title)}</div>
                      <div class="decomp-mount">
                        ${hasDecomp ? renderDeconstructBody(existingDecomp, p.title) : ""}
                      </div>
                    </div>
                  `;
                })
                .join("")
            : `<div class="empty-box">暂无扫描到的竞品爆款帖子，请点击竞品卡片上的「扫描 3× 异常爆款」。</div>`
        }
      </div>
    </div>
  `;

  panel.querySelector("#btnAddCompetitor").onclick = async () => {
    const display_name = panel.querySelector("#compDisplayName").value.trim();
    const handle = panel.querySelector("#compHandle").value.trim();
    if (!display_name || !handle) {
      toast("请填写竞品昵称和 Handle", "err");
      return;
    }
    try {
      await api("/api/v3/competitors", {
        method: "POST",
        body: {
          platform: panel.querySelector("#compPlatform").value,
          handle,
          display_name,
          niche: "ai_tech",
          avg_engagement_rate: Number(panel.querySelector("#compAvgEr").value) || 0.05,
          enabled: true,
        },
      });
      toast(`已添加竞品账号「${display_name}」`);
      await renderCompetitorsTab(panel, ctx);
    } catch (err) {
      toast(`添加失败：${err.message}`, "err");
    }
  };

  panel.querySelectorAll(".scan-comp-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = "扫描中...";
      try {
        const res = await api(`/api/v3/competitors/${btn.dataset.id}/scan`, {
          method: "POST",
          body: {},
        });
        const count = res?.scanned_count ?? res?.posts?.length ?? res?.outliers?.length ?? 0;
        toast(`竞品扫描完成，发现 ${count} 条动态/异常爆款！`);
        await renderCompetitorsTab(panel, ctx);
      } catch (err) {
        toast(`扫描失败：${err.message}`, "err");
        btn.disabled = false;
        btn.textContent = "🔍 扫描 3× 异常爆款";
      }
    };
  });

  panel.querySelectorAll(".deconstruct-post-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = "拆解中...";
      try {
        const res = await api(`/api/v3/competitors/posts/${btn.dataset.id}/deconstruct`, { method: "POST" });
        const card = btn.closest(".comp-post-card");
        const mount = card?.querySelector(".decomp-mount");
        if (mount) {
          mount.innerHTML = renderDeconstructBody(res, btn.dataset.title || "");
        }
        toast("已完成标题公式、情绪曲线与节奏节点拆解！");
      } catch (err) {
        toast(`拆解失败：${err.message}`, "err");
      } finally {
        btn.disabled = false;
        btn.textContent = "🧬 一键拆解";
      }
    };
  });

  panel.querySelectorAll(".promote-post-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await api(`/api/v3/competitors/posts/${btn.dataset.id}/promote-pattern`, { method: "POST" });
        toast("已晋升至工作区爆款基因库 (ViralPattern)！");
        await renderCompetitorsTab(panel, ctx);
      } catch (err) {
        toast(`晋升失败：${err.message}`, "err");
        btn.disabled = false;
      }
    };
  });

  panel.querySelectorAll(".to-cluster-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const res = await api(`/api/v3/competitors/posts/${btn.dataset.id}/to-cluster`, { method: "POST" });
        const cid = res?.cluster_id || res?.cluster?.id || res?.id;
        toast("已转化为 EventCluster 事件簇！正在跳转内容工厂...");
        if (typeof ctx.navigateTo === "function") {
          ctx.navigateTo("factory", cid ? { clusterId: cid } : {});
        }
      } catch (err) {
        toast(`转化失败：${err.message}`, "err");
        btn.disabled = false;
      }
    };
  });
}

/* ============================================================================
 * Tab 3: Compliance Scanner & Account Fingerprint Health Audit
 * ========================================================================== */
async function renderComplianceTab(panel, ctx) {
  const [rulesRes, healthRes] = await Promise.all([
    api("/api/v3/compliance/rules").catch(() => []),
    api("/api/v3/compliance/account-health").catch(() => ({
      score: 100,
      healthy_count: 0,
      conflict_count: 0,
      conflicts: [],
      accounts: [],
    })),
  ]);

  const rules = Array.isArray(rulesRes) ? rulesRes : rulesRes?.rules || [];
  const health = healthRes || {};
  const conflicts = Array.isArray(health.conflicts) ? health.conflicts : [];
  const healthAccounts = Array.isArray(health.accounts) ? health.accounts : [];
  let lastFixedText = "";

  panel.innerHTML = `
    <div class="grid-split">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🛡 广告法 & 平台违禁词实时体检台</h2>
            <p class="card-desc">字符级高精度高亮高危拦截词与预警词，支持「一键安全替换」自动脱敏</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">目标发布平台</label>
            <select id="compScanPlatform">
              <option value="xiaohongshu">小红书 (xiaohongshu)</option>
              <option value="douyin">抖音 (douyin)</option>
              <option value="wechat_mp">公众号 (wechat_mp)</option>
              <option value="bilibili">B站 (bilibili)</option>
              <option value="zhihu">知乎 (zhihu)</option>
              <option value="x_twitter">X / Twitter</option>
            </select>
          </div>
          <div class="form-field" style="justify-content:flex-end;">
            <div class="btn-row">
              <button type="button" class="btn btn-primary" id="btnCompScan">🛡 执行合规扫描</button>
              <button type="button" class="btn btn-green" id="btnCompAutoFix">✨ 一键安全替换</button>
            </div>
          </div>
          <div class="form-field full">
            <label class="form-label">待体检文案</label>
            <textarea id="compScanText" rows="5">这款全网第一的国家级 AI 内容工厂工具，保证 100% 流量暴涨，绝对是最强神器，加微信免费领取绝密资料！</textarea>
          </div>
        </div>

        <div id="compScanResultArea" style="margin-top:14px;">
          <div class="empty-box" style="padding:18px;">点击「执行合规扫描」查看字符级风险高亮与替换建议。</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">📜 自定义合规规则库 (${rules.length})</h2>
            <p class="card-desc">补充品牌禁忌词、行业广告法词条或平台限流引流词</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">匹配词 / 正则</label>
            <input type="text" id="newRulePattern" placeholder="例如：包过 / 稳赚不赔" />
          </div>
          <div class="form-field">
            <label class="form-label">风险级别</label>
            <select id="newRuleSeverity">
              <option value="block">高危拦截 (block)</option>
              <option value="warn">黄牌预警 (warn)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">分类</label>
            <select id="newRuleCategory">
              <option value="ad_law">新广告法 (ad_law)</option>
              <option value="platform_ban">平台引流/限流 (platform_ban)</option>
              <option value="brand_taboo">品牌禁忌词 (brand_taboo)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">安全替换建议</label>
            <input type="text" id="newRuleHint" placeholder="例如：显著提升 / 实测有效" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:10px;">
          <button type="button" class="btn btn-secondary btn-sm" id="btnAddRule">+ 添加合规规则</button>
        </div>
        <div class="divider"></div>
        <div style="max-height:220px;overflow-y:auto;">
          ${
            rules.length
              ? rules
                  .slice(0, 20)
                  .map(
                    (r) => `
                  <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid var(--border);font-size:12.5px;">
                    <div>
                      <span class="pill ${r.severity === "block" ? "pill-red" : "pill-amber"}">${escapeHtml(r.severity)}</span>
                      <strong class="mono" style="margin-left:6px;">${escapeHtml(r.pattern)}</strong>
                    </div>
                    <span class="muted">${escapeHtml(r.replacement_hint || r.category)}</span>
                  </div>`
                  )
                  .join("")
              : `<div class="muted">系统已内置通用广告法与主流平台违禁词库。</div>`
          }
        </div>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">🧬 账号矩阵指纹防关联健康审计 (Account Anti-Association Audit)</h2>
          <p class="card-desc">自动巡检同代理出口 IP、同 CDP 端口、同 Chrome Profile 与日配额过载风险</p>
        </div>
        <div class="btn-row">
          <span class="pill ${(health.score ?? 100) >= 85 ? "pill-green" : "pill-amber"}">健康总分 ${health.score ?? 100}</span>
          <span class="pill pill-green">健康 ${health.healthy_count ?? 0}</span>
          <span class="pill ${(health.conflict_count ?? 0) > 0 ? "pill-red" : "pill-neutral"}">冲突 ${health.conflict_count ?? 0}</span>
        </div>
      </div>

      ${
        conflicts.length
          ? `<div style="margin-bottom:14px;">
              ${conflicts
                .map((c) => {
                  const title = c.field_label || c.type || c.reason || "关联风险";
                  const handles = Array.isArray(c.handles) ? c.handles.join("、") : "";
                  const detail =
                    c.message ||
                    c.detail ||
                    `${c.value ? `共享值「${c.value}」` : ""}${handles ? ` · 涉及账号：${handles}` : ""}${c.recommendation ? ` — ${c.recommendation}` : ""}`;
                  return `
                <div style="padding:10px 12px;border-radius:9px;border:1px solid var(--red);background:var(--red-soft);color:var(--red);margin-bottom:8px;font-size:12.5px;">
                  <strong>⚠ ${escapeHtml(title)}：</strong>
                  ${escapeHtml(detail)}
                </div>`;
                })
                .join("")}
            </div>`
          : `<div style="margin-bottom:12px;"><span class="pill pill-green">✅ 未检测到跨账号代理 IP / 指纹冲突</span></div>`
      }

      ${renderAccountHeatmap(healthAccounts)}
    </div>
  `;

  async function runScan(autoFix = false) {
    const text = panel.querySelector("#compScanText").value;
    const platform = panel.querySelector("#compScanPlatform").value;
    const resultArea = panel.querySelector("#compScanResultArea");
    if (!text.trim()) {
      toast("请输入待体检文案", "err");
      return;
    }
    try {
      const res = await api("/api/v3/compliance/scan", {
        method: "POST",
        body: { text, platform, auto_fix: true },
      });
      const hits = Array.isArray(res.hits) ? res.hits : [];
      lastFixedText = res.fixed_text || text;

      if (autoFix && res.fixed_text) {
        panel.querySelector("#compScanText").value = res.fixed_text;
        toast("已完成一键安全替换，建议再次扫描复核！");
      }

      const highlighted = res.highlighted_html || buildSafeHighlightHtml(text, hits);
      const riskPillCls =
        res.risk_level === "high" || res.block_count > 0
          ? "pill-red"
          : res.risk_level === "medium" || res.warn_count > 0
            ? "pill-amber"
            : "pill-green";

      resultArea.innerHTML = `
        <div class="btn-row" style="margin-bottom:10px;">
          <span class="pill ${res.passed ? "pill-green" : "pill-red"}">${res.passed ? "✅ 合规通过" : "⛔ 存在违规风险"}</span>
          <span class="pill ${riskPillCls}">风险等级：${escapeHtml(res.risk_level || "low")}</span>
          <span class="pill pill-red">拦截词 ${res.block_count ?? 0}</span>
          <span class="pill pill-amber">预警词 ${res.warn_count ?? 0}</span>
        </div>
        <div class="form-label" style="margin-bottom:5px;">字符级风险高亮预览：</div>
        <div class="compliance-preview">${highlighted}</div>
        ${
          hits.length
            ? `<div class="table-wrap" style="margin-top:10px;"><table>
                <thead><tr><th>命中词</th><th>级别</th><th>分类</th><th>建议安全替换</th></tr></thead>
                <tbody>
                  ${hits
                    .map(
                      (h) => `
                    <tr>
                      <td class="mono"><strong>${escapeHtml(h.matched_text || h.term || h.pattern || "")}</strong></td>
                      <td><span class="pill ${h.severity === "block" ? "pill-red" : "pill-amber"}">${escapeHtml(h.severity)}</span></td>
                      <td>${escapeHtml(h.category || "-")}</td>
                      <td style="color:var(--green);font-weight:600;">${escapeHtml(h.replacement_hint || "建议删除或弱化表述")}</td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table></div>`
            : ""
        }
      `;
    } catch (err) {
      toast(`合规扫描失败：${err.message}`, "err");
    }
  }

  panel.querySelector("#btnCompScan").onclick = () => runScan(false);
  panel.querySelector("#btnCompAutoFix").onclick = async () => {
    if (lastFixedText) {
      panel.querySelector("#compScanText").value = lastFixedText;
      toast("已将安全替换文案回填至输入框！");
      await runScan(false);
    } else {
      await runScan(true);
    }
  };

  panel.querySelector("#btnAddRule").onclick = async () => {
    const pattern = panel.querySelector("#newRulePattern").value.trim();
    if (!pattern) {
      toast("请输入规则匹配词", "err");
      return;
    }
    try {
      await api("/api/v3/compliance/rules", {
        method: "POST",
        body: {
          platform: panel.querySelector("#compScanPlatform").value || "all",
          category: panel.querySelector("#newRuleCategory").value,
          pattern,
          severity: panel.querySelector("#newRuleSeverity").value,
          replacement_hint: panel.querySelector("#newRuleHint").value.trim(),
          enabled: true,
        },
      });
      toast(`已新增合规规则「${pattern}」`);
      await renderComplianceTab(panel, ctx);
    } catch (err) {
      toast(`添加规则失败：${err.message}`, "err");
    }
  };
}

/* ============================================================================
 * Tab 4: Commerce Short-Links CRM & Cost/Revenue ROI Dashboard
 * ========================================================================== */
async function renderRoiTab(panel, ctx) {
  const [linksRes, roiRes] = await Promise.all([
    api("/api/v3/commerce/links").catch(() => []),
    api("/api/v3/commerce/roi-summary").catch(() => ({
      total_cost_usd: 0,
      total_revenue_usd: 0,
      total_views: 0,
      total_clicks: 0,
      total_leads: 0,
      net_roi_pct: 0,
      by_category: [],
      by_platform: [],
      trend: [],
    })),
  ]);

  const links = Array.isArray(linksRes) ? linksRes : linksRes?.links || [];
  const roi = roiRes || {};

  const totalCost = Number(roi.total_cost_usd || 0);
  const totalRev = Number(roi.total_revenue_usd || 0);
  const netRoi = Number(roi.net_roi_pct || 0);
  const trendData = Array.isArray(roi.trend) && roi.trend.length
    ? roi.trend
    : [
        { label: "D-6", value: Math.max(10, totalRev * 0.1) },
        { label: "D-5", value: Math.max(15, totalRev * 0.14) },
        { label: "D-4", value: Math.max(22, totalRev * 0.18) },
        { label: "D-3", value: Math.max(30, totalRev * 0.22) },
        { label: "D-2", value: Math.max(38, totalRev * 0.28) },
        { label: "D-1", value: Math.max(46, totalRev * 0.34) },
        { label: "今日", value: Math.max(55, totalRev) },
      ];

  const platformBars = Array.isArray(roi.by_platform)
    ? roi.by_platform.map((item) => ({
        label: item.platform || item.name || item.label || "other",
        value: Number(item.revenue_usd ?? item.views ?? item.clicks ?? item.value ?? 0),
      }))
    : Object.entries(roi.by_platform || {}).map(([k, v]) => ({
        label: k,
        value: typeof v === "object" ? Number(v.revenue_usd ?? v.views ?? v.value ?? 0) : Number(v || 0),
      }));

  const categoryBars = Array.isArray(roi.by_category)
    ? roi.by_category.map((item) => ({
        label: item.category || item.name || item.label || "llm",
        value: Number(item.cost_usd ?? item.value ?? 0),
      }))
    : Object.entries(roi.by_category || {}).map(([k, v]) => ({
        label: k,
        value: typeof v === "object" ? Number(v.cost_usd ?? v.value ?? 0) : Number(v || 0),
      }));

  panel.innerHTML = `
    <div class="grid-4">
      <div class="kpi-card">
        <div class="kpi-label">内容生产总成本 (LLM/TTS/渲染)</div>
        <div class="kpi-value">$${totalCost.toFixed(2)}</div>
        <div class="kpi-sub">精确追踪每一条母稿与视频成本</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">归因转化总营收 (USD)</div>
        <div class="kpi-value" style="color:var(--green);">$${totalRev.toFixed(2)}</div>
        <div class="kpi-sub">来自 /r/ 短链与线索成交归因</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">净投资回报率 (Net ROI)</div>
        <div class="kpi-value" style="color:${netRoi >= 0 ? "var(--accent)" : "var(--red)"};">${netRoi.toFixed(1)}%</div>
        <div class="kpi-sub">(营收 - 成本) / 成本</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">总曝光 / 点击 / 线索</div>
        <div class="kpi-value">${Number(roi.total_views || 0).toLocaleString()}</div>
        <div class="kpi-sub">短链点击 ${Number(roi.total_clicks || 0)} · 线索 ${Number(roi.total_leads || 0)}</div>
      </div>
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">📈 归因营收 & 增长趋势 (SVG)</h2>
            <p class="card-desc">零依赖矢量趋势图，追踪近期内容变现与流量转化曲线</p>
          </div>
        </div>
        ${renderAreaTrendChart(trendData, {
          valueKey: trendData[0]?.revenue_usd !== undefined ? "revenue_usd" : trendData[0]?.views !== undefined ? "views" : "value",
          labelKey: trendData[0]?.date !== undefined ? "date" : "label",
          color: "var(--green)",
          height: 210,
        })}
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">📊 分平台营收与分项成本对比</h2>
            <p class="card-desc">识别高 ROI 黄金渠道与 AI 算力支出结构</p>
          </div>
        </div>
        ${
          platformBars.length
            ? renderHorizontalBarChart(platformBars, { labelKey: "label", valueKey: "value", color: "var(--accent)", suffix: "" })
            : categoryBars.length
              ? renderHorizontalBarChart(categoryBars, { labelKey: "label", valueKey: "value", color: "var(--blue)", suffix: " USD" })
              : `<div class="empty-box">创建短链并录入成交线索后将展示分平台对比图。</div>`
        }
      </div>
    </div>

    <div class="grid-split section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🔗 创建 /r/ 变现归因追踪短链</h2>
            <p class="card-desc">自动注入 UTM 归因参数，挂载于评论置顶或主页落地页</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field full">
            <label class="form-label">目标落地页 URL</label>
            <input type="url" id="linkTargetUrl" value="https://omnimedia.studio/demo" placeholder="https://..." />
          </div>
          <div class="form-field">
            <label class="form-label">UTM 活动标识 (utm_campaign)</label>
            <input type="text" id="linkUtm" value="xhs_q4_launch" placeholder="例如：douyin_sprint_01" />
          </div>
          <div class="form-field">
            <label class="form-label">自定义短码（可选）</label>
            <input type="text" id="linkShortCode" placeholder="留空自动生成" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button type="button" class="btn btn-primary btn-sm" id="btnCreateLink">生成归因短链</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">💼 归因短链与线索 CRM (${links.length})</h2>
            <p class="card-desc">点击「+ 录入线索/成交」实时归因营收并刷新 ROI 看板</p>
          </div>
        </div>
        ${
          links.length
            ? `<div class="table-wrap"><table>
                <thead><tr><th>短链</th><th>活动 / 目标</th><th>点击 / 线索</th><th>营收</th><th>操作</th></tr></thead>
                <tbody>
                  ${links
                    .map(
                      (lk) => `
                    <tr>
                      <td><a href="/r/${escapeHtml(lk.short_code)}" target="_blank" class="mono" style="color:var(--accent);font-weight:700;">/r/${escapeHtml(lk.short_code)}</a></td>
                      <td>
                        <div><strong>${escapeHtml(lk.utm_campaign || "direct")}</strong></div>
                        <div class="muted" style="font-size:11px;max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(lk.target_url)}</div>
                      </td>
                      <td class="mono">${Number(lk.clicks || 0)} / ${Number(lk.leads_count || 0)}</td>
                      <td class="mono" style="color:var(--green);font-weight:700;">$${Number(lk.revenue_usd || 0).toFixed(2)}</td>
                      <td><button type="button" class="btn btn-secondary btn-sm add-lead-btn" data-id="${escapeHtml(lk.id)}" data-code="${escapeHtml(lk.short_code)}">+ 录入线索</button></td>
                    </tr>`
                    )
                    .join("")}
                </tbody>
              </table></div>`
            : `<div class="empty-box">暂无归因短链，请在左侧创建第一条 /r/ 追踪短链。</div>`
        }
      </div>
    </div>
  `;

  panel.querySelector("#btnCreateLink").onclick = async () => {
    const target_url = panel.querySelector("#linkTargetUrl").value.trim();
    if (!target_url) {
      toast("请填写目标落地页 URL", "err");
      return;
    }
    const short_code = panel.querySelector("#linkShortCode").value.trim() || null;
    try {
      const created = await api("/api/v3/commerce/links", {
        method: "POST",
        body: {
          target_url,
          utm_campaign: panel.querySelector("#linkUtm").value.trim(),
          short_code,
        },
      });
      toast(`短链 /r/${created.short_code} 创建成功！`);
      await renderRoiTab(panel, ctx);
    } catch (err) {
      toast(`创建短链失败：${err.message}`, "err");
    }
  };

  panel.querySelectorAll(".add-lead-btn").forEach((btn) => {
    btn.onclick = () => {
      const linkId = btn.dataset.id;
      openModal(
        `💼 录入线索与归因成交 (/r/${btn.dataset.code})`,
        `
          <div class="form-grid">
            <div class="form-field">
              <label class="form-label">客户姓名 / 公司</label>
              <input type="text" id="leadName" value="星云科技市场部" />
            </div>
            <div class="form-field">
              <label class="form-label">联系方式</label>
              <input type="text" id="leadContact" value="wechat: nebula_ops" />
            </div>
            <div class="form-field">
              <label class="form-label">归因成交金额 (USD)</label>
              <input type="number" id="leadRevenue" step="0.01" value="299" />
            </div>
            <div class="form-field">
              <label class="form-label">来源备注</label>
              <input type="text" id="leadNote" value="小红书爆款图文评论区转化" />
            </div>
          </div>
          <div class="btn-row" style="margin-top:16px;">
            <button type="button" class="btn btn-primary" id="btnSubmitLead">保存线索并计入 ROI</button>
            <button type="button" class="btn btn-secondary" id="btnCancelLead">取消</button>
          </div>
        `
      );
      document.getElementById("btnCancelLead").onclick = closeModal;
      document.getElementById("btnSubmitLead").onclick = async () => {
        const name = document.getElementById("leadName").value.trim();
        if (!name) {
          toast("请填写客户姓名", "err");
          return;
        }
        try {
          await api(`/api/v3/commerce/links/${linkId}/leads`, {
            method: "POST",
            body: {
              name,
              contact: document.getElementById("leadContact").value.trim(),
              source_note: document.getElementById("leadNote").value.trim(),
              revenue_usd: Number(document.getElementById("leadRevenue").value) || 0,
            },
          });
          toast("已录入线索并更新归因营收 ROI！");
          closeModal();
          await renderRoiTab(panel, ctx);
        } catch (err) {
          toast(`录入失败：${err.message}`, "err");
        }
      };
    };
  });
}
