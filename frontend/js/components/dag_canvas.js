/**
 * OmniMedia Studio v3.0 — Interactive Visual Drag-and-Drop DAG Pipeline Canvas.
 * Supports dragging nodes, wiring out-ports to in-ports with curved SVG Bezier edges,
 * adding/removing nodes, resetting layout, and saving the DAG topology via POST /api/pipelines.
 */
import { api, escapeHtml, toast } from "../api.js";

const NODE_META = {
  source: { label: "SOURCE · 信源", color: "var(--blue)", defaultTitle: "全球/国内热点信源", defaultMeta: "RSS / 实时投喂抓取" },
  cluster: { label: "CLUSTER · 聚类", color: "var(--amber)", defaultTitle: "72h 语义去重聚类", defaultMeta: "多源共振 ≥ 85 分流" },
  factory: { label: "FACTORY · 工厂", color: "var(--accent)", defaultTitle: "AI 全模态内容工厂", defaultMeta: "图文卡片 + 分镜短视频" },
  compliance: { label: "COMPLIANCE · 合规", color: "var(--red)", defaultTitle: "广告法 & 违禁词体检", defaultMeta: "拦截高危词 + 自动替换" },
  account: { label: "ACCOUNT · 分发", color: "var(--green)", defaultTitle: "矩阵账号三模发布", defaultMeta: "自动降级链 + 黄金时段" },
};

function makeDefaultTopology(sources = [], accounts = []) {
  const firstSource = sources[0];
  const firstAccount = accounts[0];
  const nodes = [
    {
      id: "n_source_1",
      type: "source",
      title: firstSource ? firstSource.name : "全球 AI 前沿信源池",
      meta: firstSource ? `${firstSource.region} · ${firstSource.source_type}` : "RSS / YouTube / 热点抓取",
      refId: firstSource?.id || "",
      x: 24,
      y: 150,
    },
    {
      id: "n_cluster_1",
      type: "cluster",
      title: "语义去重与共振评分",
      meta: "72h 聚类 · Breaking ≥ 90",
      refId: "",
      x: 236,
      y: 150,
    },
    {
      id: "n_factory_1",
      type: "factory",
      title: "三角色编辑部 + DAG 渲染",
      meta: "3:4 卡片 + 9:16 短视频",
      refId: "",
      x: 448,
      y: 80,
    },
    {
      id: "n_compliance_1",
      type: "compliance",
      title: "合规违禁词 & 防关联校验",
      meta: "自动高亮 + 安全替换",
      refId: "",
      x: 448,
      y: 235,
    },
    {
      id: "n_account_1",
      type: "account",
      title: firstAccount ? firstAccount.display_name : "小红书 / 抖音矩阵分发",
      meta: firstAccount ? `${firstAccount.platform} · ${firstAccount.publish_mode}` : "三模路由自动派发",
      refId: firstAccount?.id || "",
      x: 668,
      y: 150,
    },
  ];

  const edges = [
    { from: "n_source_1", to: "n_cluster_1" },
    { from: "n_cluster_1", to: "n_factory_1" },
    { from: "n_factory_1", to: "n_compliance_1" },
    { from: "n_compliance_1", to: "n_account_1" },
  ];

  return { nodes, edges };
}

export function mountDagCanvas(container, { pipelines = [], sources = [], accounts = [], onSavePipeline } = {}) {
  if (!container) return;

  let state = makeDefaultTopology(sources, accounts);
  let selectedNodeId = null;
  let wiringFromNodeId = null;
  let pointerPos = { x: 0, y: 0 };
  let uidSeq = 10;

  container.innerHTML = `
    <div class="dag-builder-root">
      <div class="btn-row" style="justify-content:space-between;margin-bottom:10px;">
        <div class="btn-row">
          <span class="form-label" style="margin-right:4px;">添加节点：</span>
          <button type="button" class="btn btn-secondary btn-sm dag-add-btn" data-type="source">+ 信源</button>
          <button type="button" class="btn btn-secondary btn-sm dag-add-btn" data-type="cluster">+ 聚类</button>
          <button type="button" class="btn btn-secondary btn-sm dag-add-btn" data-type="factory">+ 内容工厂</button>
          <button type="button" class="btn btn-secondary btn-sm dag-add-btn" data-type="compliance">+ 合规体检</button>
          <button type="button" class="btn btn-secondary btn-sm dag-add-btn" data-type="account">+ 矩阵账号</button>
        </div>
        <div class="btn-row">
          <button type="button" class="btn btn-ghost btn-sm" id="dagDeleteSelBtn" disabled>删除选中节点</button>
          <button type="button" class="btn btn-secondary btn-sm" id="dagResetBtn">↺ 重置默认拓扑</button>
        </div>
      </div>

      <div class="dag-canvas-wrap" id="dagCanvasWrap">
        <svg class="dag-edges-svg" id="dagEdgesSvg"></svg>
        <div id="dagNodesLayer"></div>
      </div>

      <div class="btn-row" style="justify-content:space-between;margin-top:10px;padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--bg-subtle);">
        <div class="btn-row" style="flex:1;min-width:260px;">
          <input type="text" id="dagPipelineName" value="可视化 DAG 自动化管道 v3" placeholder="管道名称" style="max-width:230px;" />
          <select id="dagPipelineTheme" style="width:auto;">
            <option value="editorial_warm">暖白杂志风 (editorial_warm)</option>
            <option value="cyber_dark">赛博暗黑 (cyber_dark)</option>
            <option value="minimal_ink">极简墨白 (minimal_ink)</option>
            <option value="luxury_gold">黑金奢华 (luxury_gold)</option>
          </select>
          <input type="text" id="dagPipelineCron" value="0 */2 * * *" placeholder="Cron" class="mono" style="max-width:120px;" />
        </div>
        <div class="btn-row">
          <span class="muted" id="dagStatusHint" style="font-size:12px;">拖拽移动节点 · 点击右侧出端口→左侧入端口连线 · 点击连线可断开</span>
          <button type="button" class="btn btn-primary btn-sm" id="dagSavePipelineBtn">💾 保存 DAG 为自动管道</button>
        </div>
      </div>
    </div>
  `;

  const wrap = container.querySelector("#dagCanvasWrap");
  const svgEl = container.querySelector("#dagEdgesSvg");
  const nodesLayer = container.querySelector("#dagNodesLayer");
  const statusHint = container.querySelector("#dagStatusHint");
  const delBtn = container.querySelector("#dagDeleteSelBtn");

  function setHint(text) {
    if (statusHint) statusHint.textContent = text;
  }

  function getNodeSize(nodeId) {
    const el = nodesLayer.querySelector(`.dag-node[data-node-id="${nodeId}"]`);
    return {
      w: el ? el.offsetWidth : 176,
      h: el ? el.offsetHeight : 76,
    };
  }

  function bezierPath(x1, y1, x2, y2) {
    const dx = Math.max(48, Math.abs(x2 - x1) * 0.52);
    return `M ${x1.toFixed(1)} ${y1.toFixed(1)} C ${(x1 + dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 - dx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`;
  }

  function renderEdges() {
    const markerDef = `
      <defs>
        <marker id="dagArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent)" />
        </marker>
      </defs>
    `;

    const paths = state.edges
      .map((edge, idx) => {
        const src = state.nodes.find((n) => n.id === edge.from);
        const dst = state.nodes.find((n) => n.id === edge.to);
        if (!src || !dst) return "";
        const sSize = getNodeSize(src.id);
        const dSize = getNodeSize(dst.id);
        const x1 = src.x + sSize.w;
        const y1 = src.y + sSize.h / 2;
        const x2 = dst.x;
        const y2 = dst.y + dSize.h / 2;
        const d = bezierPath(x1, y1, x2, y2);
        return `
          <g class="dag-edge-group" data-edge-idx="${idx}" style="pointer-events:auto;cursor:pointer;">
            <path d="${d}" fill="none" stroke="transparent" stroke-width="14" />
            <path d="${d}" fill="none" stroke="var(--accent)" stroke-width="2.2" marker-end="url(#dagArrow)" opacity="0.88" />
          </g>
        `;
      })
      .join("");

    let previewLine = "";
    if (wiringFromNodeId) {
      const src = state.nodes.find((n) => n.id === wiringFromNodeId);
      if (src) {
        const sSize = getNodeSize(src.id);
        const x1 = src.x + sSize.w;
        const y1 = src.y + sSize.h / 2;
        previewLine = `<path d="${bezierPath(x1, y1, pointerPos.x, pointerPos.y)}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-dasharray="5 5" />`;
      }
    }

    svgEl.innerHTML = `${markerDef}${paths}${previewLine}`;
    svgEl.querySelectorAll(".dag-edge-group").forEach((g) => {
      g.onclick = (e) => {
        e.stopPropagation();
        const idx = Number(g.dataset.edgeIdx);
        if (!Number.isNaN(idx)) {
          state.edges.splice(idx, 1);
          renderEdges();
          setHint("已断开选中连线");
        }
      };
    });
  }

  function renderNodes() {
    nodesLayer.innerHTML = state.nodes
      .map((n) => {
        const meta = NODE_META[n.type] || NODE_META.factory;
        const isSel = n.id === selectedNodeId;
        const isWiringSrc = n.id === wiringFromNodeId;
        return `
          <div class="dag-node ${isSel ? "selected" : ""}" data-node-id="${escapeHtml(n.id)}"
               style="left:${Math.round(n.x)}px;top:${Math.round(n.y)}px;border-top:3px solid ${meta.color};">
            <div class="dag-port in" data-port="in" data-node-id="${escapeHtml(n.id)}" title="点击完成连线接入"></div>
            <div class="dag-node-type" style="color:${meta.color};">${escapeHtml(meta.label)}</div>
            <div class="dag-node-title">${escapeHtml(n.title)}</div>
            <div class="dag-node-meta">${escapeHtml(n.meta)}</div>
            <div class="dag-port out" data-port="out" data-node-id="${escapeHtml(n.id)}"
                 style="${isWiringSrc ? "background:var(--accent);transform:translateY(-50%) scale(1.25);" : ""}"
                 title="点击开始从该节点引出连线"></div>
          </div>
        `;
      })
      .join("");

    if (delBtn) delBtn.disabled = !selectedNodeId;

    nodesLayer.querySelectorAll(".dag-node").forEach((nodeEl) => {
      const nodeId = nodeEl.dataset.nodeId;

      nodeEl.addEventListener("mousedown", (e) => {
        if (e.target.classList.contains("dag-port")) return;
        e.stopPropagation();
        selectedNodeId = nodeId;
        nodesLayer.querySelectorAll(".dag-node").forEach((el) => {
          el.classList.toggle("selected", el.dataset.nodeId === selectedNodeId);
        });
        if (delBtn) delBtn.disabled = false;

        const node = state.nodes.find((x) => x.id === nodeId);
        if (!node) return;
        const wrapRect = wrap.getBoundingClientRect();
        const startX = e.clientX;
        const startY = e.clientY;
        const origX = node.x;
        const origY = node.y;

        const onMove = (mv) => {
          const maxX = Math.max(20, wrapRect.width - nodeEl.offsetWidth - 10);
          const maxY = Math.max(20, wrapRect.height - nodeEl.offsetHeight - 10);
          node.x = Math.max(8, Math.min(maxX, origX + (mv.clientX - startX)));
          node.y = Math.max(8, Math.min(maxY, origY + (mv.clientY - startY)));
          nodeEl.style.left = `${Math.round(node.x)}px`;
          nodeEl.style.top = `${Math.round(node.y)}px`;
          renderEdges();
        };

        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
        };

        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });

      const outPort = nodeEl.querySelector(".dag-port.out");
      const inPort = nodeEl.querySelector(".dag-port.in");

      outPort?.addEventListener("click", (e) => {
        e.stopPropagation();
        wiringFromNodeId = wiringFromNodeId === nodeId ? null : nodeId;
        setHint(wiringFromNodeId ? `连线中：请点击目标节点的左侧入端口（点击空白处取消）` : "已取消连线");
        renderNodes();
      });

      inPort?.addEventListener("click", (e) => {
        e.stopPropagation();
        if (!wiringFromNodeId) {
          setHint("请先点击上游节点的右侧出端口开始连线");
          return;
        }
        if (wiringFromNodeId === nodeId) {
          setHint("不能连接节点自身");
          wiringFromNodeId = null;
          renderNodes();
          return;
        }
        const exists = state.edges.some((ed) => ed.from === wiringFromNodeId && ed.to === nodeId);
        if (!exists) {
          state.edges.push({ from: wiringFromNodeId, to: nodeId });
          setHint(`已建立 DAG 连线 (${state.edges.length} 条)`);
        } else {
          setHint("该连线已存在");
        }
        wiringFromNodeId = null;
        renderNodes();
      });
    });

    renderEdges();
  }

  wrap.addEventListener("mousemove", (e) => {
    if (!wiringFromNodeId) return;
    const rect = wrap.getBoundingClientRect();
    pointerPos = { x: e.clientX - rect.left, y: e.clientY - rect.top };
    renderEdges();
  });

  wrap.addEventListener("click", () => {
    if (wiringFromNodeId) {
      wiringFromNodeId = null;
      setHint("已取消连线");
      renderNodes();
    } else if (selectedNodeId) {
      selectedNodeId = null;
      renderNodes();
    }
  });

  container.querySelectorAll(".dag-add-btn").forEach((btn) => {
    btn.onclick = () => {
      const type = btn.dataset.type;
      const meta = NODE_META[type] || NODE_META.factory;
      uidSeq += 1;
      const idxOfType = state.nodes.filter((n) => n.type === type).length;

      let title = meta.defaultTitle;
      let sub = meta.defaultMeta;
      let refId = "";
      if (type === "source" && sources[idxOfType]) {
        title = sources[idxOfType].name;
        sub = `${sources[idxOfType].region} · ${sources[idxOfType].source_type}`;
        refId = sources[idxOfType].id;
      } else if (type === "account" && accounts[idxOfType]) {
        title = accounts[idxOfType].display_name;
        sub = `${accounts[idxOfType].platform} · ${accounts[idxOfType].publish_mode}`;
        refId = accounts[idxOfType].id;
      }

      const newNode = {
        id: `n_${type}_${uidSeq}`,
        type,
        title,
        meta: sub,
        refId,
        x: Math.min(620, 46 + (state.nodes.length % 4) * 155),
        y: Math.min(310, 32 + (state.nodes.length % 3) * 115),
      };
      state.nodes.push(newNode);
      selectedNodeId = newNode.id;
      renderNodes();
      setHint(`已添加「${title}」节点（共 ${state.nodes.length} 节点）`);
    };
  });

  delBtn?.addEventListener("click", () => {
    if (!selectedNodeId) return;
    state.nodes = state.nodes.filter((n) => n.id !== selectedNodeId);
    state.edges = state.edges.filter((ed) => ed.from !== selectedNodeId && ed.to !== selectedNodeId);
    selectedNodeId = null;
    wiringFromNodeId = null;
    renderNodes();
    setHint("已删除节点及其关联连线");
  });

  container.querySelector("#dagResetBtn")?.addEventListener("click", () => {
    state = makeDefaultTopology(sources, accounts);
    selectedNodeId = null;
    wiringFromNodeId = null;
    renderNodes();
    setHint("已重置为默认 5 阶段 DAG 拓扑");
  });

  container.querySelector("#dagSavePipelineBtn")?.addEventListener("click", async () => {
    const saveBtn = container.querySelector("#dagSavePipelineBtn");
    const name = container.querySelector("#dagPipelineName")?.value.trim() || "可视化 DAG 管道";
    const theme = container.querySelector("#dagPipelineTheme")?.value || "editorial_warm";
    const cron = container.querySelector("#dagPipelineCron")?.value.trim() || "0 */2 * * *";

    const sourceIds = state.nodes
      .filter((n) => n.type === "source" && n.refId)
      .map((n) => n.refId);
    const accountIds = state.nodes
      .filter((n) => n.type === "account" && n.refId)
      .map((n) => n.refId);

    const fallbackSourceIds = sourceIds.length ? sourceIds : sources.slice(0, 2).map((s) => s.id);
    const fallbackAccountIds = accountIds.length ? accountIds : accounts.slice(0, 2).map((a) => a.id);

    const hasCompliance = state.nodes.some((n) => n.type === "compliance");
    const description = `DAG 拓扑(${state.nodes.length}节点/${state.edges.length}连线${hasCompliance ? "/含合规校验" : ""}): ${state.nodes.map((n) => n.title).join(" → ")}`;

    saveBtn.disabled = true;
    saveBtn.textContent = "保存中...";
    try {
      const created = await api("/api/pipelines", {
        method: "POST",
        body: {
          name,
          description,
          source_ids: fallbackSourceIds,
          target_account_ids: fallbackAccountIds,
          target_languages: ["zh"],
          modalities: ["image_cards", "short_video"],
          schedule_cron: cron,
          breaking_sprint_enabled: true,
          ab_testing_enabled: true,
          ab_variants_count: 2,
          quality_threshold: 85,
          theme,
          enabled: true,
        },
      });
      toast(`已保存 DAG 管道「${created.name || name}」！`);
      if (typeof onSavePipeline === "function") {
        onSavePipeline(created);
      }
    } catch (err) {
      toast(`保存管道失败：${err.message}`, "err");
    } finally {
      saveBtn.disabled = false;
      saveBtn.textContent = "💾 保存 DAG 为自动管道";
    }
  });

  renderNodes();
}
