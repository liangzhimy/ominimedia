/**
 * OmniMedia Studio v2.0 Content Injector.
 * Fetches HMAC-signed media URLs -> Blob -> File -> DataTransfer -> real <input type="file"> injection,
 * plus platform-specific DOM steps (Xiaohongshu, Douyin, WeChat MP, Bilibili, Zhihu, YouTube).
 */

async function fetchMediaAsFile(mediaItem) {
  const resp = await fetch(mediaItem.signed_url);
  if (!resp.ok) throw new Error(`Failed to fetch signed media: ${resp.status}`);
  const blob = await resp.blob();
  const filename = mediaItem.filename || `omni_asset_${Date.now()}.png`;
  return new File([blob], filename, { type: blob.type || "application/octet-stream" });
}

async function injectFilesIntoInput(selector, mediaUrls) {
  const input = document.querySelector(selector) || document.querySelector("input[type='file']");
  if (!input) throw new Error(`File input not found for selector: ${selector}`);

  const dt = new DataTransfer();
  for (const item of mediaUrls) {
    const file = await fetchMediaAsFile(item);
    dt.items.add(file);
  }
  input.files = dt.files;
  input.dispatchEvent(new Event("change", { bubbles: true }));
  input.dispatchEvent(new Event("input", { bubbles: true }));
  return dt.files.length;
}

function detectRiskChallenge(indicators = []) {
  const text = (document.body?.innerText || "").toLowerCase();
  for (const ind of indicators) {
    if (text.includes(ind.toLowerCase())) {
      return ind;
    }
  }
  return null;
}

function setEditableValue(selector, value) {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.focus();
  if ("value" in el) {
    el.value = value;
  } else {
    el.innerText = value;
  }
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
}

async function waitForSelector(selector, timeoutMs = 60000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (document.querySelector(selector)) return true;
    await new Promise((r) => setTimeout(r, 800));
  }
  return false;
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type !== "OMNI_EXECUTE_PUBLISH") return;
  (async () => {
    try {
      const { package: pkg, adapter_plan: plan } = msg.payload;
      const steps = plan?.steps || [];
      let uploadedCount = 0;

      for (const step of steps) {
        if (step.action === "check_risk") {
          const hit = detectRiskChallenge(step.indicators || []);
          if (hit) {
            sendResponse({ ok: false, risk_detected: true, risk_type: hit, error: `Risk UI detected: ${hit}` });
            return;
          }
        } else if (step.action === "switch_tab") {
          const tabEl = document.querySelector(step.selector);
          if (tabEl) tabEl.click();
          await new Promise((r) => setTimeout(r, 500));
        } else if (step.action === "upload_files_datatransfer") {
          uploadedCount = await injectFilesIntoInput(step.selector, pkg.media_urls || []);
        } else if (step.action === "wait_upload_100_percent") {
          await waitForSelector(step.selector, (step.timeout_sec || 60) * 1000);
        } else if (step.action === "fill_title") {
          setEditableValue(step.selector, step.value || pkg.title);
        } else if (step.action === "fill_body") {
          setEditableValue(step.selector, step.value || pkg.body);
        } else if (step.action === "insert_hashtags" && Array.isArray(step.tags)) {
          const bodyEl = document.querySelector(step.selector);
          if (bodyEl && step.tags.length) {
            const tagStr = " " + step.tags.join(" ");
            if ("value" in bodyEl) bodyEl.value += tagStr;
            else bodyEl.innerText += tagStr;
            bodyEl.dispatchEvent(new Event("input", { bubbles: true }));
          }
        } else if (step.action === "submit") {
          const btn = document.querySelector(step.selector);
          if (btn) btn.click();
        }
      }

      sendResponse({
        ok: true,
        external_post_id: `ext_${pkg.platform}_${Date.now()}`,
        external_url: window.location.href,
        uploaded_files: uploadedCount,
      });
    } catch (err) {
      sendResponse({ ok: false, error: String(err) });
    }
  })();
  return true;
});
