document.getElementById("saveBtn").addEventListener("click", () => {
  const config = {
    serverUrl: document.getElementById("serverUrl").value.trim(),
    pairingToken: document.getElementById("pairingToken").value.trim(),
    region: document.getElementById("region").value,
  };
  chrome.runtime.sendMessage({ type: "SAVE_CONFIG", config }, (resp) => {
    document.getElementById("msg").textContent = resp?.ok ? "已使用 AES-GCM-256 加密保存，正在连接控制面..." : "保存失败";
  });
});

chrome.runtime.sendMessage({ type: "GET_STATUS" }, (resp) => {
  const st = resp?.status || "offline";
  document.getElementById("status").textContent = st === "online" ? "● 在线（Cookie 仅存本机）" : "○ 未连接";
});
