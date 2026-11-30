// Monash login renewal — runs only on home.student.monash.
// Finds the portal's own Firebase login (what portal-login.sh used to ask you to copy) and hands
// only {apiKey, refreshToken, uid} to the extension's background worker. Reads, never writes.

(() => {
  const pick = (u) =>
    u && u.apiKey && u.uid && u.stsTokenManager && u.stsTokenManager.refreshToken
      ? { apiKey: u.apiKey, refreshToken: u.stsTokenManager.refreshToken, uid: u.uid }
      : null;

  function fromWebStorage() {
    for (const store of [localStorage, sessionStorage]) {
      for (const key of Object.keys(store)) {
        if (!key.startsWith("firebase:authUser:")) continue;
        try {
          const found = pick(JSON.parse(store.getItem(key)));
          if (found) return found;
        } catch (e) { /* not JSON */ }
      }
    }
    return null;
  }

  async function fromIndexedDb() {
    // Newer Firebase versions keep the login in IndexedDB. Only open the database if it
    // already exists, so the page's storage is never changed.
    if (!indexedDB.databases) return null;
    const dbs = await indexedDB.databases();
    if (!dbs.some((d) => d.name === "firebaseLocalStorageDb")) return null;
    return new Promise((resolve) => {
      const req = indexedDB.open("firebaseLocalStorageDb");
      req.onerror = () => resolve(null);
      req.onsuccess = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("firebaseLocalStorage")) { db.close(); return resolve(null); }
        const all = db.transaction("firebaseLocalStorage", "readonly").objectStore("firebaseLocalStorage").getAll();
        all.onerror = () => { db.close(); resolve(null); };
        all.onsuccess = () => {
          let found = null;
          for (const row of all.result || []) {
            if (String(row.fbase_key || "").startsWith("firebase:authUser:")) found = found || pick(row.value);
          }
          db.close();
          resolve(found);
        };
      };
    });
  }

  let sent = false;
  async function look() {
    if (sent) return;
    const found = fromWebStorage() || (await fromIndexedDb().catch(() => null));
    if (found) {
      sent = true;
      chrome.runtime.sendMessage({ type: "portal", value: JSON.stringify(found) });
    }
  }

  // The portal is a single-page app: the login may appear only after it finishes loading.
  look();
  setTimeout(look, 10000);
  setTimeout(look, 60000);
})();
