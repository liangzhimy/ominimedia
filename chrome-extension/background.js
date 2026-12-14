/**
 * OmniMedia Studio v2.0 Chrome MV3 Background Service Worker.
 * Connects outbound via WebSocket using pairing_token (stored AES-GCM-256 encrypted locally).
 */
import { decryptLocal, encryptLocal } from "./vault.js";

let ws = null;
let reconnectTimer = null;

async function getConfig() {
  const data = await chrome.storage.local.get("omni_vault_config");
  if (!data.omni_vault_config) return null;
  return decryptLocal(data.omni_vault_config);
}

async function connectWebSocket() {
  const cfg = await getConfig();
  if (!cfg || !cfg.serverUrl || !cfg.pairingToken) return;
  if (ws && ws.readyState === WebSocket.OPEN) return;

  const wsUrl =
    cfg.serverUrl.replace(/^http/, "ws").replace(/\/$/, "") +
    `/api/executors/ws?pairing_token=${encodeURIComponent(cfg.pairingToken)}`;

  ws = new WebSocket(wsUrl);
  ws.onopen = () => {
    ws.send(
      JSON.stringify({
        type: "hello",
        region: cfg.region || "china",
        capabilities: ["chrome_ext"],
        node_type: "chrome_ext",
      })
    );
    chrome.storage.local.set({ omni_ws_status: "online" });
  };

  ws.onmessage = async (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "rpc_request" && msg.command === "chrome_ext.publish") {
      const result = await executePublishInTab(msg.payload);
      ws.send(
        JSON.stringify({
          type: "rpc_response",
          request_id: msg.request_id,
          result,
        })
      );
    }
  };

  ws.onclose = () => {
    chrome.storage.local.set({ omni_ws_status: "offline" });
    clearTimeout(reconnectTimer);
    reconnectTimer = setTimeout(connectWebSocket, 5000);
  };
}

async function executePublishInTab(payload) {
  const creatorUrl = payload?.adapter_plan?.creator_url;
  if (!creatorUrl) return { ok: false, error: "Missing creator_url in adapter_plan" };

  const tab = await chrome.tabs.create({ url: creatorUrl, active: true });
  await new Promise((resolve) => setTimeout(resolve, 2500));
  try {
    const response = await chrome.tabs.sendMessage(tab.id, {
      type: "OMNI_EXECUTE_PUBLISH",
      payload,
    });
    return response || { ok: false, error: "No response from content injector" };
  } catch (err) {
    return { ok: false, error: String(err) };
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "SAVE_CONFIG") {
    encryptLocal(msg.config).then(async (cipher) => {
      await chrome.storage.local.set({ omni_vault_config: cipher });
      if (ws) ws.close();
      connectWebSocket();
      sendResponse({ ok: true });
    });
    return true;
  }
  if (msg.type === "GET_STATUS") {
    chrome.storage.local.get(["omni_ws_status"]).then((d) => sendResponse({ status: d.omni_ws_status || "offline" }));
    return true;
  }
});

chrome.alarms.create("omni_keepalive", { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(() => connectWebSocket());
connectWebSocket();
