/**
 * View 2: 全球信源与事件聚类池 (Global & China Sources + Universal Feed + Semantic EventClusters)
 */
import { api, escapeHtml, toast } from "../api.js";

export async function renderSources(container, ctx) {
  const [sources, clusters] = await Promise.all([
    api("/api/sources"),
    api("/api/sources/clusters"),
  ]);

  container.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🌐 万能 URL / YouTube / 热点即时投喂</h2>
            <p class="card-desc">输入任意海外或国内文章/视频 URL，自动提取并做 72h 语义聚类去重</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field full">
            <label class="form-label">目标 URL（支持网页、arXiv、YouTube、B站、X 等）</label>
            <input id="feedUrl" type="url" placeholder="https://arxiv.org/abs/2612.00421" />
          </div>
          <div class="form-field full">
            <label class="form-label">自定义标题（留空则自动解析页面标题）</label>
            <input id="feedTitle" type="text" placeholder="可选：输入专题标题或热点标题" />
          </div>
          <div class="form-field full">
            <label class="form-label">核心摘要 / 原文要点（可选）</label>
            <textarea id="feedContent" placeholder="粘贴原文关键数据与观点，进入 Evidence Pack 证据包..."></textarea>
          </div>
          <div class="form-field">
            <label class="form-label">区域与语种</label>
            <select id="feedRegion">
              <option value="global:en">海外前沿 (Global / EN)</option>
              <option value="china:zh">国内热点 (China / ZH)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">初始热度评分</label>
            <input id="feedHeat" type="number" value="88" min="50" max="99" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button class="btn btn-primary" id="btnUniversalFeed">立即投喂并语义聚类</button>
          <button class="btn btn-secondary" id="btnPollAllSources">全量并发抓取所有信源</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">➕ 新增国内外长期监测信源</h2>
            <p class="card-desc">支持 X / YouTube / Reddit / HN / Product Hunt / GitHub / arXiv / 微博 / 知乎 / 抖音 / 小红书 / 36氪 / RSS</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">信源名称</label>
            <input id="srcName" type="text" placeholder="例如：Substack AI Weekly" />
          </div>
          <div class="form-field">
            <label class="form-label">信源类型</label>
            <select id="srcType">
              <option value="rss">RSS / Atom</option>
              <option value="x_twitter">X / Twitter</option>
              <option value="youtube">YouTube 频道</option>
              <option value="hackernews">Hacker News</option>
              <option value="github_trending">GitHub Trending</option>
              <option value="arxiv">arXiv 论文</option>
              <option value="reddit">Reddit</option>
              <option value="weibo_hot">微博热榜</option>
              <option value="zhihu_hot">知乎热榜</option>
              <option value="douyin_hot">抖音热点</option>
              <option value="xiaohongshu">小红书</option>
              <option value="bilibili">B站</option>
              <option value="kr36">36氪</option>
            </select>
          </div>
          <div class="form-field full">
            <label class="form-label">订阅地址 URL</label>
            <input id="srcUrl" type="url" placeholder="https://example.com/feed.xml" />
          </div>
          <div class="form-field">
            <label class="form-label">地区</label>
            <select id="srcRegion">
              <option value="global">海外 (global)</option>
              <option value="china">国内 (china)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">权重 / 轮询间隔(分)</label>
            <input id="srcInterval" type="number" value="30" min="5" max="720" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button class="btn btn-primary" id="btnAddSource">保存信源</button>
        </div>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">🧩 72h 语义事件聚类池 (EventClusters · 共 ${clusters.length} 个事件)</h2>
          <p class="card-desc">跨平台相似度 > 0.85 自动归并，形成多源 Evidence Pack；共振分 ≥ 90 解锁 Breaking Sprint</p>
        </div>
      </div>
      <div class="grid-2">
        ${clusters
          .map(
            (c) => `
          <div style="border:1px solid var(--border);border-radius:11px;padding:14px 16px;background:${c.breaking_eligible ? "#FFF9F4" : "var(--bg-card)"};">
            <div class="btn-row" style="justify-content:space-between;">
              <div class="btn-row">
                <span class="pill ${c.breaking_eligible ? "pill-warm" : "pill-blue"}">共振分 ${c.resonance_score}</span>
                <span class="pill pill-neutral">${c.signal_count} 篇交叉印证</span>
                <span class="pill pill-green">${escapeHtml(c.primary_language.toUpperCase())}</span>
              </div>
              <span class="mono muted">${escapeHtml(c.status)}</span>
            </div>
            <h3 style="margin:10px 0 6px;font-size:15px;font-family:var(--font-serif);">${escapeHtml(c.canonical_title)}</h3>
            <p class="muted" style="margin:0 0 10px;">${escapeHtml(c.summary.slice(0, 170))}</p>
            <div class="btn-row">
              <button class="btn btn-primary btn-sm produce-cluster-btn" data-id="${c.id}">一键送入 AI 工厂生产</button>
              ${
                c.breaking_eligible
                  ? `<button class="btn btn-green btn-sm sprint-cluster-btn" data-id="${c.id}">⚡ Breaking Sprint 首发</button>`
                  : ""
              }
            </div>
          </div>`
          )
          .join("")}
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">📡 已配置信源清单（共 ${sources.length} 个）</h2>
          <p class="card-desc">自进化优化器会根据 24h/7d 爆款数据自动微调各信源权重</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>信源名称</th><th>区域 / 类型</th><th>语种</th><th>权重</th><th>轮询(分)</th><th>操作</th></tr></thead>
          <tbody>
            ${sources
              .map(
                (s) => `<tr>
                <td><strong>${escapeHtml(s.name)}</strong><div class="mono muted">${escapeHtml(s.url.slice(0, 62))}</div></td>
                <td><span class="pill ${s.region === "china" ? "pill-warm" : "pill-blue"}">${escapeHtml(s.region)}</span> <span class="pill pill-neutral">${escapeHtml(s.source_type)}</span></td>
                <td>${escapeHtml(s.language)}</td>
                <td><strong>${s.weight}</strong></td>
                <td>${s.poll_interval_minutes}m</td>
                <td>
                  <button class="btn btn-secondary btn-sm poll-one-btn" data-id="${s.id}">立即抓取</button>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnUniversalFeed").onclick = async () => {
    const url = document.getElementById("feedUrl").value.trim();
    if (!url) return toast("请填写目标 URL", "err");
    const [region, language] = document.getElementById("feedRegion").value.split(":");
    try {
      const res = await api("/api/sources/universal-feed", {
        method: "POST",
        body: {
          url,
          title: document.getElementById("feedTitle").value.trim(),
          content: document.getElementById("feedContent").value.trim(),
          region,
          language,
          heat_score: Number(document.getElementById("feedHeat").value || 86),
        },
      });
      toast(`投喂成功：归入事件簇 ${res.cluster.canonical_title.slice(0, 24)}（共振分 ${res.cluster.resonance_score}）`);
      renderSources(container, ctx);
    } catch (err) {
      toast(`投喂失败：${err.message}`, "err");
    }
  };

  document.getElementById("btnPollAllSources").onclick = async () => {
    toast("正在并发抓取全部启用信源...");
    try {
      const res = await api("/api/sources/poll-all", { method: "POST" });
      toast(`完成抓取 ${res.polled} 个信源`);
      renderSources(container, ctx);
    } catch (err) {
      toast(`抓取失败：${err.message}`, "err");
    }
  };

  document.getElementById("btnAddSource").onclick = async () => {
    const name = document.getElementById("srcName").value.trim();
    const url = document.getElementById("srcUrl").value.trim();
    if (!name || !url) return toast("请填写信源名称和 URL", "err");
    try {
      await api("/api/sources", {
        method: "POST",
        body: {
          name,
          source_type: document.getElementById("srcType").value,
          url,
          region: document.getElementById("srcRegion").value,
          language: document.getElementById("srcRegion").value === "china" ? "zh" : "en",
          poll_interval_minutes: Number(document.getElementById("srcInterval").value || 30),
        },
      });
      toast(`已新增信源：${name}`);
      renderSources(container, ctx);
    } catch (err) {
      toast(`新增失败：${err.message}`, "err");
    }
  };

  container.querySelectorAll(".poll-one-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const res = await api(`/api/sources/${btn.dataset.id}/poll`, { method: "POST" });
        toast(`${res.source_name} 抓取完成：新增 ${res.ingested_new} 条信号`);
        renderSources(container, ctx);
      } catch (err) {
        toast(`抓取失败：${err.message}`, "err");
      }
    };
  });

  container.querySelectorAll(".produce-cluster-btn").forEach((btn) => {
    btn.onclick = () => ctx.navigateTo("factory", { clusterId: btn.dataset.id });
  });

  container.querySelectorAll(".sprint-cluster-btn").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      btn.textContent = "抢跑中...";
      try {
        const res = await api(`/api/content/breaking-sprint/${btn.dataset.id}`, { method: "POST" });
        toast(`Breaking Sprint 完成！已生成 ${res.variants_count} 个变体并自动派发`);
        ctx.navigateTo("factory");
      } catch (err) {
        toast(`抢跑失败：${err.message}`, "err");
        btn.disabled = false;
      }
    };
  });
}
