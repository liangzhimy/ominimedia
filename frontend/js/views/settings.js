/**
 * View 8: 系统设置中心 (Encrypted LLM/VLM/Embedding Routing, Alert Channels, Connectivity & Alert Testing, Admin API Key Manager)
 */
import { api, escapeHtml, toast } from "../api.js";

export async function renderSettings(container, ctx) {
  const [settingsData, apiKeys] = await Promise.all([
    api("/api/settings"),
    api("/api/auth/api-keys"),
  ]);

  const items = settingsData.items || [];
  const llmItems = items.filter((i) => i.category === "llm");
  const alertItems = items.filter((i) => i.category === "alerts");
  const llmStats = settingsData.llm_stats || {};

  container.innerHTML = `
    <div class="grid-2">
      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🤖 多模型分层路由配置（AES-256-GCM 加密）</h2>
            <p class="card-desc">支持 OpenAI 兼容 / Gemini / Claude / DeepSeek / Qwen · 内置 Prefix Caching（命中 ${llmStats.prefix_cache_hits || 0} 次）</p>
          </div>
          <button class="btn btn-green btn-sm" id="btnTestLlm">🧪 测试大模型连通性</button>
        </div>
        <div class="form-grid">
          ${llmItems
            .map(
              (item) => `
            <div class="form-field full">
              <label class="form-label">${escapeHtml(item.key)} <span class="muted">· ${escapeHtml(item.description)}</span></label>
              <input class="setting-input" data-key="${escapeHtml(item.key)}" data-cat="llm" data-secret="${item.is_secret}"
                     type="${item.is_secret ? "password" : "text"}"
                     value="${escapeHtml(item.display_value)}"
                     placeholder="${item.is_secret ? "留空或保持掩码则不修改原密钥" : "输入配置值..."}" />
            </div>`
            )
            .join("")}
        </div>
        <div class="btn-row" style="margin-top:14px;">
          <button class="btn btn-primary" id="btnSaveSettings">AES-256-GCM 加密保存全部配置</button>
        </div>
        <div id="llmTestResult" style="margin-top:10px;"></div>
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">🔔 实时风控与运营告警通路配置</h2>
            <p class="card-desc">风控滑块/扫码拦截、账号登录态过期预警将第一时间推送至以下通道</p>
          </div>
          <button class="btn btn-secondary btn-sm" id="btnTestAlert">📣 发送测试告警</button>
        </div>
        <div class="form-grid">
          ${alertItems
            .map(
              (item) => `
            <div class="form-field full">
              <label class="form-label">${escapeHtml(item.key)} <span class="muted">· ${escapeHtml(item.description)}</span></label>
              <input class="setting-input" data-key="${escapeHtml(item.key)}" data-cat="alerts" data-secret="${item.is_secret}"
                     type="${item.is_secret ? "password" : "text"}"
                     value="${escapeHtml(item.display_value)}"
                     placeholder="${escapeHtml(item.description)}" />
            </div>`
            )
            .join("")}
        </div>
        <div id="alertTestResult" style="margin-top:10px;"></div>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">🔐 管理员 API Key 与 MCP 鉴权管理</h2>
          <p class="card-desc">/mcp JSON-RPC 2.0 端点与 omni CLI 强制要求 Bearer Token 或 X-API-Key 认证</p>
        </div>
      </div>
      <div class="btn-row" style="margin-bottom:14px;">
        <input id="newKeyName" type="text" placeholder="新 API Key 名称（例如：Claude Desktop MCP）" style="max-width:340px;" />
        <button class="btn btn-primary" id="btnCreateApiKey">生成新 API Key</button>
      </div>
      <div id="newApiKeyOutput" style="margin-bottom:12px;"></div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>名称</th><th>前缀</th><th>权限范围</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            ${apiKeys
              .map(
                (k) => `<tr>
                <td><strong>${escapeHtml(k.name)}</strong></td>
                <td class="mono">${escapeHtml(k.key_prefix)}...</td>
                <td>${(k.scopes || []).map((s) => `<span class="pill pill-neutral">${escapeHtml(s)}</span>`).join(" ")}</td>
                <td><span class="pill ${k.is_active ? "pill-green" : "pill-red"}">${k.is_active ? "有效" : "已吊销"}</span></td>
                <td>${k.is_active ? `<button class="btn btn-danger btn-sm revoke-key-btn" data-id="${k.id}">吊销</button>` : "-"}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnSaveSettings").onclick = async () => {
    const payloadItems = Array.from(container.querySelectorAll(".setting-input")).map((el) => ({
      key: el.dataset.key,
      value: el.value.trim(),
      category: el.dataset.cat,
      is_secret: el.dataset.secret === "true",
    }));
    try {
      const res = await api("/api/settings", { method: "PUT", body: { items: payloadItems } });
      toast(`已加密保存 ${res.saved.length} 项系统配置`);
      renderSettings(container, ctx);
    } catch (err) {
      toast(`保存失败：${err.message}`, "err");
    }
  };

  document.getElementById("btnTestLlm").onclick = async () => {
    const res = await api("/api/settings/test-llm", { method: "POST" });
    document.getElementById("llmTestResult").innerHTML = `
      <div class="pill ${res.ok ? "pill-green" : "pill-red"}">${res.ok ? "✓ 连通正常" : "✕ 连通异常"} · ${escapeHtml(res.mode)} (${res.latency_ms}ms)</div>
      <p class="muted" style="margin-top:6px;">${escapeHtml(res.message)}</p>`;
    toast(res.ok ? "大模型连通性诊断通过" : "大模型连通性异常", res.ok ? "ok" : "err");
  };

  document.getElementById("btnTestAlert").onclick = async () => {
    const res = await api("/api/settings/test-alert", { method: "POST" });
    document.getElementById("alertTestResult").innerHTML = `<div class="code-box">${escapeHtml(JSON.stringify(res.deliveries, null, 2))}</div>`;
    toast("已发送测试告警至 Web 控制台及已配置外部通道");
  };

  document.getElementById("btnCreateApiKey").onclick = async () => {
    const name = document.getElementById("newKeyName").value.trim() || "MCP Client Key";
    const res = await api("/api/auth/api-keys", {
      method: "POST",
      body: { name, scopes: ["read", "write", "mcp", "publish"] },
    });
    document.getElementById("newApiKeyOutput").innerHTML = `
      <div class="code-box">新 API Key（仅展示一次，请立即复制保存）：
${escapeHtml(res.api_key)}</div>`;
    toast(`已生成 API Key：${name}`);
  };

  container.querySelectorAll(".revoke-key-btn").forEach((btn) => {
    btn.onclick = async () => {
      await api(`/api/auth/api-keys/${btn.dataset.id}`, { method: "DELETE" });
      toast("API Key 已吊销");
      renderSettings(container, ctx);
    };
  });
}
