/**
 * OmniMedia Studio v2.0 API Client, Toast Notification & WebSocket Event Bus.
 */

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function toast(message, type = "ok") {
  const stack = document.getElementById("toastStack");
  if (!stack) return;
  while (stack.children.length >= 3) {
    stack.firstElementChild?.remove();
  }
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

export function openModal(title, htmlContent) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = htmlContent;
  document.getElementById("modalBackdrop").classList.remove("hidden");
}

export function closeModal() {
  document.getElementById("modalBackdrop").classList.add("hidden");
}

export async function api(path, options = {}) {
  const token = localStorage.getItem("omni_jwt_token") || "";
  const apiKey = localStorage.getItem("omni_api_key") || "";
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (apiKey) headers["X-API-Key"] = apiKey;

  const resp = await fetch(path, {
    credentials: "include",
    ...options,
    headers,
    body: options.body && typeof options.body === "object" && !(options.body instanceof FormData)
      ? JSON.stringify(options.body)
      : options.body,
  });

  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!resp.ok) {
    const errMsg = data?.detail || data?.message || `HTTP ${resp.status}`;
    throw new Error(errMsg);
  }
  return data;
}

class ConsoleEventSocket {
  constructor() {
    this.ws = null;
    this.listeners = new Set();
  }

  connect() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const token = localStorage.getItem("omni_jwt_token") || "";
    const url = `${proto}//${location.host}/ws/events${token ? `?token=${encodeURIComponent(token)}` : ""}`;
    try {
      this.ws = new WebSocket(url);
      this.ws.onopen = () => {
        const dot = document.getElementById("wsLiveDot");
        const txt = document.getElementById("wsMetaText");
        if (dot) dot.style.background = "#1B6B46";
        if (txt) txt.textContent = "实时事件总线 · 已连接";
      };
      this.ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          this.listeners.forEach((fn) => fn(msg));
        } catch {}
      };
      this.ws.onclose = () => {
        const txt = document.getElementById("wsMetaText");
        if (txt) txt.textContent = "事件总线重连中...";
        setTimeout(() => this.connect(), 5000);
      };
    } catch {}
  }

  onEvent(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
}

export const eventSocket = new ConsoleEventSocket();
