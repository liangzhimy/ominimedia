/**
 * View 5: 账号矩阵与三模路由 (18+ Platforms, Smart Fallback Chain, QR Login Wizard Modal, AdsPower CDP / ADB Binding, Health Patrol)
 */
import { api, closeModal, escapeHtml, openModal, toast } from "../api.js";

const PLATFORM_OPTIONS = [
  ["xiaohongshu", "小红书 (china)"],
  ["douyin", "抖音 (china)"],
  ["wechat_mp", "微信公众号 (china)"],
  ["wechat_channels", "微信视频号 (china)"],
  ["bilibili", "B站 (china)"],
  ["zhihu", "知乎 (china)"],
  ["kuaishou", "快手 (china)"],
  ["toutiao", "今日头条 (china)"],
  ["weibo", "微博 (china)"],
  ["x_twitter", "X / Twitter (global)"],
  ["youtube", "YouTube / Shorts (global)"],
  ["tiktok", "TikTok (global)"],
  ["instagram", "Instagram Reels/Carousel (global)"],
  ["linkedin", "LinkedIn (global)"],
  ["threads", "Threads (global)"],
  ["medium", "Medium (global)"],
  ["wordpress", "WordPress (global)"],
  ["telegram", "Telegram Channel (global)"],
  ["discord", "Discord Webhook (global)"],
];

export async function renderAccounts(container, ctx) {
  const [accounts, adbData] = await Promise.all([
    api("/api/accounts"),
    api("/api/accounts/adb-devices"),
  ]);

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">➕ 新增多平台账号 & 三模四引擎降级链</h2>
          <p class="card-desc">严格执行地域网络隔离（国内账号绝不使用海外机房 IP）；支持全自动直发、草稿箱或人工审批开关</p>
        </div>
        <div class="btn-row">
          <span class="pill pill-neutral">本地 ADB 设备：${(adbData.devices || []).length} 台</span>
          <button class="btn btn-secondary btn-sm" id="btnPatrolAll">🔍 全账号多引擎健康巡检</button>
        </div>
      </div>

      <div class="form-grid">
        <div class="form-field">
          <label class="form-label">目标平台（18+ 国内外全覆盖）</label>
          <select id="accPlatform">
            ${PLATFORM_OPTIONS.map(([v, l]) => `<option value="${v}">${escapeHtml(l)}</option>`).join("")}
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">地域隔离分区</label>
          <select id="accRegion">
            <option value="china">国内网络区 (china)</option>
            <option value="global">海外网络区 (global)</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">账号展示名</label>
          <input id="accName" type="text" placeholder="例如：AI 工具前沿笔记" />
        </div>
        <div class="form-field">
          <label class="form-label">账号 Handle / ID</label>
          <input id="accHandle" type="text" placeholder="@omni_ai_notes" />
        </div>
        <div class="form-field">
          <label class="form-label">智能降级路由链（逗号分隔）</label>
          <input id="accChain" type="text" value="chrome_ext,chrome_cdp,mobile_emu" />
        </div>
        <div class="form-field">
          <label class="form-label">发布模式</label>
          <select id="accMode">
            <option value="auto">100% 全自动直发 (auto)</option>
            <option value="draft">自动存草稿箱 (draft)</option>
            <option value="approval">待人工审批 (approval)</option>
          </select>
        </div>
        <div class="form-field">
          <label class="form-label">指纹浏览器 CDP Endpoint（AdsPower / BitBrowser 可选）</label>
          <input id="accCdp" type="text" placeholder="ws://127.0.0.1:9222/devtools/browser/..." />
        </div>
        <div class="form-field">
          <label class="form-label">绑定 Android 设备 Serial（ADB 可选）</label>
          <input id="accAdb" type="text" placeholder="emulator-5554" />
        </div>
      </div>
      <div class="btn-row" style="margin-top:12px;">
        <button class="btn btn-primary" id="btnCreateAccount">添加矩阵账号</button>
      </div>
    </div>

    <div class="card section-gap">
      <div class="card-header">
        <div>
          <h2 class="card-title">👥 已接入账号矩阵（共 ${accounts.length} 个）</h2>
          <p class="card-desc">凭证库使用 AES-256-GCM 加密落盘，绝不向前端回显任何明文 Token / Cookie</p>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>账号 / 平台</th>
              <th>地域与路由降级链</th>
              <th>模式 / 今日配额</th>
              <th>登录态 / 风控状态</th>
              <th>快捷运维</th>
            </tr>
          </thead>
          <tbody>
            ${accounts
              .map(
                (a) => `<tr>
                <td>
                  <strong>${escapeHtml(a.display_name)}</strong>
                  <div class="muted">${escapeHtml(a.platform)} · ${escapeHtml(a.handle)}</div>
                  ${a.cdp_endpoint ? `<div class="mono muted">CDP: ${escapeHtml(a.cdp_endpoint.slice(0, 34))}</div>` : ""}
                  ${a.adb_device_id ? `<div class="mono muted">ADB: ${escapeHtml(a.adb_device_id)}</div>` : ""}
                </td>
                <td>
                  <span class="pill ${a.region === "china" ? "pill-warm" : "pill-blue"}">${escapeHtml(a.region)}</span>
                  <div class="mono" style="margin-top:4px;">${escapeHtml((a.driver_chain || []).join(" → "))}</div>
                </td>
                <td>
                  <span class="pill pill-neutral">${escapeHtml(a.publish_mode)}</span>
                  <div class="muted" style="margin-top:4px;">今日 ${a.published_today} / ${a.daily_limit}</div>
                </td>
                <td>
                  <span class="pill ${a.risk_locked ? "pill-red" : a.session_status === "healthy" ? "pill-green" : "pill-amber"}">
                    ${a.risk_locked ? "🔒 风控锁号中" : escapeHtml(a.session_status)}
                  </span>
                  <div class="muted" style="margin-top:4px;">${a.has_storage_state ? "✓ 已加密保存登录态" : "待扫码/OAuth授权"}</div>
                </td>
                <td>
                  <div class="btn-row">
                    <button class="btn btn-primary btn-sm qr-login-btn" data-id="${a.id}" data-name="${escapeHtml(a.display_name)}">📱 扫码登录向导</button>
                    ${
                      ["x_twitter", "youtube", "linkedin", "tiktok"].includes(a.platform)
                        ? `<button class="btn btn-secondary btn-sm oauth-btn" data-id="${a.id}">🔑 OAuth 授权</button>`
                        : ""
                    }
                    ${
                      a.risk_locked
                        ? `<button class="btn btn-green btn-sm unlock-acc-btn" data-id="${a.id}">解锁账号</button>`
                        : ""
                    }
                  </div>
                </td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnCreateAccount").onclick = async () => {
    const display_name = document.getElementById("accName").value.trim();
    const handle = document.getElementById("accHandle").value.trim();
    if (!display_name || !handle) return toast("请填写账号展示名与 Handle", "err");
    const driver_chain = document.getElementById("accChain").value.split(",").map((s) => s.trim()).filter(Boolean);
    try {
      await api("/api/accounts", {
        method: "POST",
        body: {
          platform: document.getElementById("accPlatform").value,
          region: document.getElementById("accRegion").value,
          display_name,
          handle,
          driver_chain,
          publish_mode: document.getElementById("accMode").value,
          cdp_endpoint: document.getElementById("accCdp").value.trim(),
          adb_device_id: document.getElementById("accAdb").value.trim(),
        },
      });
      toast(`已新增账号：${display_name}`);
      renderAccounts(container, ctx);
    } catch (err) {
      toast(`新增失败：${err.message}`, "err");
    }
  };

  document.getElementById("btnPatrolAll").onclick = async () => {
    const res = await api("/api/accounts/patrol", { method: "POST" });
    toast(`巡检完成：共检测 ${res.checked} 个账号登录态`);
    renderAccounts(container, ctx);
  };

  container.querySelectorAll(".qr-login-btn").forEach((btn) => {
    btn.onclick = async () => {
      const accId = btn.dataset.id;
      const accName = btn.dataset.name;
      openModal(`扫码登录向导 · ${accName}`, `<div class="loading-box">正在从 Chrome CDP 热池拉起登录二维码...</div>`);
      try {
        const res = await api(`/api/accounts/${accId}/qr-login/start`, { method: "POST" });
        openModal(
          `扫码登录向导 · ${accName}`,
          `
          <div style="text-align:center;">
            <img src="data:image/png;base64,${res.qr_screenshot_b64}" style="width:100%;max-width:460px;border-radius:12px;border:1px solid var(--border);" />
            <p class="muted" style="margin:10px 0;">热池上下文获取耗时 ${res.warm_pool_latency_ms}ms · 目标页：${escapeHtml(res.login_url)}</p>
            <div class="btn-row" style="justify-content:center;">
              <button class="btn btn-green" id="confirmQrBtn">✓ 我已用手机完成扫码，加密保存登录态</button>
            </div>
          </div>`
        );
        document.getElementById("confirmQrBtn").onclick = async () => {
          await api(`/api/accounts/${accId}/qr-login/confirm?session_id=${encodeURIComponent(res.session_id)}`, { method: "POST" });
          toast("扫码成功！storage_state 已通过 AES-256-GCM 加密入库");
          closeModal();
          renderAccounts(container, ctx);
        };
      } catch (err) {
        toast(`拉起扫码失败：${err.message}`, "err");
        closeModal();
      }
    };
  });

  container.querySelectorAll(".oauth-btn").forEach((btn) => {
    btn.onclick = async () => {
      const accId = btn.dataset.id;
      const res = await api(`/api/accounts/${accId}/oauth/authorize`);
      openModal(
        "官方 OAuth2 授权跳转",
        `
        <p>请打开下方官方授权链接（或在测试环境点击下方模拟回调换取加密 Token）：</p>
        <div class="code-box">${escapeHtml(res.authorize_url)}</div>
        <div class="btn-row" style="margin-top:14px;">
          <button class="btn btn-primary" id="simOauthCallbackBtn">执行 OAuth2 回调换取 Token</button>
        </div>`
      );
      document.getElementById("simOauthCallbackBtn").onclick = async () => {
        await api(`/api/accounts/${accId}/oauth/callback?code=demo_auth_code`, { method: "POST" });
        toast("OAuth2 Token 已加密保存，支持到期自动 refresh_token");
        closeModal();
        renderAccounts(container, ctx);
      };
    };
  });

  container.querySelectorAll(".unlock-acc-btn").forEach((btn) => {
    btn.onclick = async () => {
      await api(`/api/accounts/${btn.dataset.id}`, { method: "PATCH", body: { risk_locked: false } });
      toast("已手动解除风控锁号");
      ctx.refreshGlobalHeader();
      renderAccounts(container, ctx);
    };
  });
}
