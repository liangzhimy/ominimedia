/**
 * View 6: 执行集群与实时风控接管台 (Executor Pairing Tokens + Resource Mutex Locks + Interactive Click/Drag Takeover Canvas + Setup Guides)
 */
import { api, escapeHtml, toast } from "../api.js";

export async function renderExecutors(container, ctx) {
  const [execData, pausedJobs] = await Promise.all([
    api("/api/executors"),
    api("/api/executors/takeover/paused"),
  ]);

  const activeTakeover = pausedJobs[0] || null;

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">🛡 实时风控交互接管画布 (Live Remote Takeover)</h2>
          <p class="card-desc">遇到滑块、验证码、短信或微信扫码时，直接在画布上点击 / 按住拖动滑块 / 输入验证码，透传至远端 Chrome 或 ADB 设备并一键断点续跑</p>
        </div>
        <span class="pill ${pausedJobs.length ? "pill-red" : "pill-green"}">当前风控暂停任务：${pausedJobs.length} 个</span>
      </div>

      ${
        activeTakeover
          ? `
          <div class="grid-split">
            <div>
              <div class="btn-row" style="margin-bottom:10px;">
                <span class="pill pill-red">风控类型：${escapeHtml(activeTakeover.risk_type)}</span>
                <span class="pill pill-blue">${escapeHtml(activeTakeover.platform)} · ${escapeHtml(activeTakeover.account_name)}</span>
                <span class="pill pill-neutral">驱动：${escapeHtml(activeTakeover.driver)}</span>
              </div>
              <div class="takeover-stage" id="takeoverStage" data-job="${activeTakeover.job_id}" data-w="${activeTakeover.frame?.width || 1280}" data-h="${activeTakeover.frame?.height || 800}">
                ${
                  activeTakeover.frame?.screenshot_b64
                    ? `<img id="takeoverImg" src="data:image/png;base64,${activeTakeover.frame.screenshot_b64}" alt="Live risk challenge screen" />`
                    : `<div class="empty-box" style="color:#fff;background:#1E1A17;">等待节点推流截图... 点击下方刷新画面</div>`
                }
              </div>
              <div class="muted" id="takeoverStatusLine" style="margin-top:8px;">
                操作提示：在画面上单击发送 tap/click 坐标；按住拖拽发送滑块 drag/swipe 轨迹。
                ${activeTakeover.frame?.status_text ? ` | 最新状态：${escapeHtml(activeTakeover.frame.status_text)}` : ""}
              </div>
            </div>

            <div>
              <div class="form-field">
                <label class="form-label">验证码 / 短信码输入透传</label>
                <div class="btn-row">
                  <input id="takeoverCodeInput" type="text" placeholder="输入 6 位短信验证码或图形码..." style="flex:1;" />
                  <button class="btn btn-secondary" id="btnSendTakeoverText">发送输入</button>
                </div>
              </div>
              <div class="divider"></div>
              <div class="btn-row">
                <button class="btn btn-secondary btn-sm" id="btnSimSlide">模拟滑块右拖 (430→780)</button>
                <button class="btn btn-secondary btn-sm" id="btnRefreshTakeover">刷新实时画面</button>
              </div>
              <div class="divider"></div>
              <button class="btn btn-green" id="btnResumeTakeover" data-job="${activeTakeover.job_id}" style="width:100%;padding:11px;">
                ▶ 验证已完成 · 一键解锁账号并断点续跑发布
              </button>
            </div>
          </div>`
          : `<div class="empty-box">当前无触发风控的暂停任务，全自动队列运行平稳。如需测试实时接管画布，可在「AI 内容工厂」点击任意变体的「测试风控拦截接管」。</div>`
      }
    </div>

    <div class="grid-2 section-gap">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🔑 生成分布式执行节点配对令牌 (pairing_token)</h2>
            <p class="card-desc">用于 /ws/executor 握手鉴权并绑定当前租户 workspace_id</p>
          </div>
        </div>
        <div class="form-grid">
          <div class="form-field">
            <label class="form-label">节点名称</label>
            <input id="nodeName" type="text" placeholder="例如：上海办公室-MacMini-国内节点" />
          </div>
          <div class="form-field">
            <label class="form-label">网络地域（决定隔离策略）</label>
            <select id="nodeRegion">
              <option value="china">国内网络 (china)</option>
              <option value="global">海外网络 (global)</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">节点类型</label>
            <select id="nodeType">
              <option value="executor_agent">Executor Agent 守护进程 (CDP + ADB)</option>
              <option value="chrome_ext">Chrome MV3 本地伴侣插件</option>
            </select>
          </div>
          <div class="form-field">
            <label class="form-label">支持驱动能力</label>
            <input id="nodeCaps" type="text" value="chrome_cdp,mobile_emu" />
          </div>
        </div>
        <div class="btn-row" style="margin-top:12px;">
          <button class="btn btn-primary" id="btnCreateNode">生成配对令牌</button>
        </div>
        <div id="newPairingOutput" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">📡 已注册执行节点 & 并发互斥锁</h2>
            <p class="card-desc">同一 account_id / device_id / Chrome Profile 严格串行互斥保护</p>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>节点</th><th>地域 / 类型</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              ${
                execData.nodes.length
                  ? execData.nodes
                      .map(
                        (n) => `<tr>
                        <td><strong>${escapeHtml(n.name)}</strong><div class="mono muted">${escapeHtml(n.pairing_token_prefix)}...</div></td>
                        <td><span class="pill ${n.region === "china" ? "pill-warm" : "pill-blue"}">${escapeHtml(n.region)}</span> <span class="pill pill-neutral">${escapeHtml(n.node_type)}</span></td>
                        <td><span class="pill ${n.live_connected ? "pill-green" : n.is_revoked ? "pill-red" : "pill-neutral"}">${n.live_connected ? "● 在线实时" : escapeHtml(n.status)}</span></td>
                        <td>${!n.is_revoked ? `<button class="btn btn-danger btn-sm revoke-node-btn" data-id="${n.id}">吊销令牌</button>` : "-"}</td>
                      </tr>`
                      )
                      .join("")
                  : `<tr><td colspan="4" class="muted">暂无节点，在左侧生成配对令牌即可接入。</td></tr>`
              }
            </tbody>
          </table>
        </div>
        <div class="divider"></div>
        <div class="form-label">Chrome MV3 扩展 & Executor Agent 接入指南</div>
        <div class="code-box" style="margin-top:6px;"># 1. 启动国内/海外分布式 Executor Agent（支持跨网签名素材自动拉取与 SHA-256 校验）：
python3 executor-agent/agent.py --server ${escapeHtml(location.origin)} --token &lt;pairing_token&gt; --region china

# 2. Chrome MV3 本地伴侣插件（Cookie 绝不离机，AES-GCM-256 本地保险库）：
chrome://extensions → 开启开发者模式 → 加载已解压的扩展程序 → 选择项目目录 chrome-extension/</div>
      </div>
    </div>
  `;

  // Bind Interactive Takeover Canvas Mouse Click & Drag
  const stage = document.getElementById("takeoverStage");
  if (stage) {
    const jobId = stage.dataset.job;
    const natW = Number(stage.dataset.w || 1280);
    const natH = Number(stage.dataset.h || 800);
    let downPt = null;

    const mapCoords = (evt) => {
      const rect = stage.getBoundingClientRect();
      return {
        x: Math.round(((evt.clientX - rect.left) / Math.max(1, rect.width)) * natW),
        y: Math.round(((evt.clientY - rect.top) / Math.max(1, rect.height)) * natH),
      };
    };

    const sendAction = async (body) => {
      try {
        const res = await api(`/api/executors/takeover/${jobId}/action`, { method: "POST", body });
        if (res.screenshot_b64) {
          const img = document.getElementById("takeoverImg");
          if (img) img.src = `data:image/png;base64,${res.screenshot_b64}`;
        }
        if (res.status_text) {
          document.getElementById("takeoverStatusLine").textContent = `最新实时画面反馈：${res.status_text}`;
        }
      } catch (err) {
        toast(`操作透传失败：${err.message}`, "err");
      }
    };

    stage.addEventListener("mousedown", (e) => {
      downPt = mapCoords(e);
    });
    stage.addEventListener("mouseup", async (e) => {
      if (!downPt) return;
      const upPt = mapCoords(e);
      const dist = Math.hypot(upPt.x - downPt.x, upPt.y - downPt.y);
      if (dist > 18) {
        await sendAction({ action: "drag", x: downPt.x, y: downPt.y, end_x: upPt.x, end_y: upPt.y });
      } else {
        await sendAction({ action: "click", x: upPt.x, y: upPt.y });
      }
      downPt = null;
    });

    document.getElementById("btnSendTakeoverText").onclick = async () => {
      const text = document.getElementById("takeoverCodeInput").value.trim();
      if (!text) return;
      await sendAction({ action: "type", text });
      toast("验证码已透传输入");
    };
    document.getElementById("btnSimSlide").onclick = async () => {
      await sendAction({ action: "drag", x: 430, y: 405, end_x: 780, end_y: 405 });
      toast("已发送滑块拖拽轨迹");
    };
    document.getElementById("btnRefreshTakeover").onclick = () => sendAction({ action: "refresh" });
    document.getElementById("btnResumeTakeover").onclick = async () => {
      const res = await api(`/api/executors/takeover/${jobId}/resume`, { method: "POST" });
      toast(`断点续跑完成！状态：${res.status}（驱动 ${res.driver_used}）`);
      ctx.refreshGlobalHeader();
      renderExecutors(container, ctx);
    };
  }

  document.getElementById("btnCreateNode").onclick = async () => {
    const name = document.getElementById("nodeName").value.trim();
    if (!name) return toast("请输入节点名称", "err");
    const caps = document.getElementById("nodeCaps").value.split(",").map((s) => s.trim()).filter(Boolean);
    try {
      const res = await api("/api/executors", {
        method: "POST",
        body: {
          name,
          region: document.getElementById("nodeRegion").value,
          node_type: document.getElementById("nodeType").value,
          capabilities: caps,
        },
      });
      document.getElementById("newPairingOutput").innerHTML = `
        <div class="code-box">配对令牌（仅展示一次，请妥善保存）：
${escapeHtml(res.pairing_token)}

启动命令：
${escapeHtml(res.launch_command)}</div>`;
      toast(`节点「${name}」配对令牌已生成`);
    } catch (err) {
      toast(`生成失败：${err.message}`, "err");
    }
  };

  container.querySelectorAll(".revoke-node-btn").forEach((btn) => {
    btn.onclick = async () => {
      await api(`/api/executors/${btn.dataset.id}/revoke`, { method: "POST" });
      toast("已吊销该节点配对令牌");
      renderExecutors(container, ctx);
    };
  });
}
