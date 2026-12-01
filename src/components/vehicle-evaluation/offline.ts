"use client";
const databaseName = "edson-vehicle-evaluation-private-v1",
  prefix = "edson-evaluation-key/";
let epoch = 0;
function scopeKey(userId: string, id: string) {
  let tab = sessionStorage.getItem(prefix + "tab");
  if (!tab) {
    tab = crypto.randomUUID();
    sessionStorage.setItem(prefix + "tab", tab);
  }
  return tab + "/" + userId + "/" + id;
}
function open() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1);
    request.onupgradeneeded = () => request.result.createObjectStore("drafts");
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close();
      resolve(request.result);
    };
  });
}
async function key(userId: string) {
  let encoded = sessionStorage.getItem(prefix + userId);
  if (!encoded) {
    const bytes = crypto.getRandomValues(new Uint8Array(32));
    encoded = btoa(String.fromCharCode(...bytes));
    sessionStorage.setItem(prefix + userId, encoded);
  }
  return crypto.subtle.importKey(
    "raw",
    Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0)),
    { name: "AES-GCM" },
    false,
    ["encrypt", "decrypt"],
  );
}
async function store(
  scope: string,
  value: unknown | undefined,
  generation?: number,
) {
  const db = await open();
  try {
    if (generation !== undefined && generation !== epoch) return;
    return await new Promise<unknown>((resolve, reject) => {
      const tx = db.transaction(
          "drafts",
          value === undefined ? "readonly" : "readwrite",
        ),
        request =
          value === undefined
            ? tx.objectStore("drafts").get(scope)
            : value === null
              ? tx.objectStore("drafts").delete(scope)
              : tx.objectStore("drafts").put(value, scope);
      let result: unknown;
      request.onsuccess = () => {
        result = request.result;
      };
      tx.oncomplete = () => resolve(result);
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}
export async function savePrivateDraft(
  userId: string,
  id: string,
  value: unknown,
) {
  const generation = epoch;
  const scope = scopeKey(userId, id),
    iv = crypto.getRandomValues(new Uint8Array(12)),
    cipher = await crypto.subtle.encrypt(
      { name: "AES-GCM", iv, additionalData: new TextEncoder().encode(scope) },
      await key(userId),
      new TextEncoder().encode(JSON.stringify(value)),
    );
  if (generation === epoch)
    await store(scope, { iv: [...iv], cipher }, generation);
}
export async function readPrivateDraft<T>(
  userId: string,
  id: string,
): Promise<T | null> {
  const generation = epoch;
  const scope = scopeKey(userId, id),
    entry = (await store(scope, undefined)) as
      { iv: number[]; cipher: ArrayBuffer } | undefined;
  if (!entry || generation !== epoch) return null;
  try {
    const plain = await crypto.subtle.decrypt(
      {
        name: "AES-GCM",
        iv: new Uint8Array(entry.iv),
        additionalData: new TextEncoder().encode(scope),
      },
      await key(userId),
      entry.cipher,
    );
    return generation === epoch
      ? (JSON.parse(new TextDecoder().decode(plain)) as T)
      : null;
  } catch {
    await store(scope, null);
    return null;
  }
}
export async function removePrivateDraft(userId: string, id: string) {
  await store(scopeKey(userId, id), null);
}
export async function clearLocalEvaluationData(broadcast = true) {
  if (typeof window === "undefined") return;
  epoch++;
  try {
    for (const k of Object.keys(sessionStorage))
      if (k.startsWith(prefix) || k.startsWith("edson-evaluation-offline/"))
        sessionStorage.removeItem(k);
  } catch {
    /* Logout must work when browser storage is unavailable. */
  }
  window.dispatchEvent(new Event("edson-evaluation-offline-cleared"));
  if (broadcast && "BroadcastChannel" in window) {
    try {
      const channel = new BroadcastChannel("edson-evaluation-session");
      channel.postMessage("logout");
      channel.close();
    } catch {
      /* Session keys have already been discarded. */
    }
  }
  if (!window.indexedDB) return;
  await new Promise<void>((resolve) => {
    try {
      const r = indexedDB.deleteDatabase(databaseName);
      r.onsuccess = r.onerror = r.onblocked = () => resolve();
    } catch {
      resolve();
    }
  });
}
if (typeof window !== "undefined" && "BroadcastChannel" in window) {
  try {
    const channel = new BroadcastChannel("edson-evaluation-session");
    channel.onmessage = (event) => {
      if (event.data === "logout") void clearLocalEvaluationData(false);
    };
  } catch {
    /* BroadcastChannel is optional. */
  }
}
