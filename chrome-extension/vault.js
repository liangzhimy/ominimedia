/**
 * Local WebCrypto AES-GCM-256 Vault for Chrome MV3 Extension.
 * Ensures session secrets & pairing tokens are encrypted at rest inside chrome.storage.local
 * and platform cookies NEVER leave the user's machine.
 */

const VAULT_KEY_STORAGE = "omni_local_aes_key_jwk";

async function getOrCreateAesKey() {
  const saved = await chrome.storage.local.get(VAULT_KEY_STORAGE);
  if (saved[VAULT_KEY_STORAGE]) {
    return crypto.subtle.importKey(
      "jwk",
      saved[VAULT_KEY_STORAGE],
      { name: "AES-GCM", length: 256 },
      true,
      ["encrypt", "decrypt"]
    );
  }
  const key = await crypto.subtle.generateKey(
    { name: "AES-GCM", length: 256 },
    true,
    ["encrypt", "decrypt"]
  );
  const jwk = await crypto.subtle.exportKey("jwk", key);
  await chrome.storage.local.set({ [VAULT_KEY_STORAGE]: jwk });
  return key;
}

export async function encryptLocal(plaintext) {
  const key = await getOrCreateAesKey();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encoded = new TextEncoder().encode(JSON.stringify(plaintext));
  const cipherBuf = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, encoded);
  const combined = new Uint8Array(iv.length + cipherBuf.byteLength);
  combined.set(iv, 0);
  combined.set(new Uint8Array(cipherBuf), iv.length);
  return btoa(String.fromCharCode(...combined));
}

export async function decryptLocal(ciphertextB64) {
  if (!ciphertextB64) return null;
  const key = await getOrCreateAesKey();
  const raw = Uint8Array.from(atob(ciphertextB64), (c) => c.charCodeAt(0));
  const iv = raw.slice(0, 12);
  const ct = raw.slice(12);
  const plainBuf = await crypto.subtle.decrypt({ name: "AES-GCM", iv }, key, ct);
  return JSON.parse(new TextDecoder().decode(plainBuf));
}
