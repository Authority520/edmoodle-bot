// Monash login renewal — background service worker.
// Watches the Okta and Moodle login cookies in this Chrome, and the student-portal login handed
// over by portal.js, and passes them to the renew agent on this Mac (127.0.0.1 only). The agent
// forwards them to the bot's server, which uses one only when its own login has stopped working.

const KINDS = ["okta", "moodle", "portal"];
const OKTA_URL = "https://monashuni.okta.com/";
const MOODLE_URL = "https://learning.monash.edu/";
let cfgPromise = null;

function agentConfig() {
  if (!cfgPromise) {
    cfgPromise = fetch(chrome.runtime.getURL("agent.json")).then((r) => r.json());
  }
  return cfgPromise;
}

async function collect(kind) {
  if (kind === "okta") {
    const cookies = await chrome.cookies.getAll({ url: OKTA_URL });
    return cookies.length ? cookies.map((c) => `${c.name}=${c.value}`).join("; ") : null;
  }
  if (kind === "moodle") {
    const cookies = await chrome.cookies.getAll({ url: MOODLE_URL });
    const session = cookies.find((c) => c.name.startsWith("MoodleSession"));
    return session ? `${session.name}=${session.value}` : null;
  }
  if (kind === "portal") {
    const { portal } = await chrome.storage.session.get("portal");  // memory only, never on disk
    return portal || null;
  }
  return null;
}

async function record(kind, out) {
  const { last = {} } = await chrome.storage.local.get("last");
  const prev = last[kind] || {};
  if (out.action === "skipped") {
    last[kind] = { ...prev, checkedAt: Date.now() };
  } else {
    last[kind] = { action: out.action, ok: !!out.ok, msg: String(out.msg || "").slice(0, 200), at: Date.now() };
  }
  await chrome.storage.local.set({ last });
  await updateBadge(last);
}

async function updateBadge(last) {
  if (!last) ({ last = {} } = await chrome.storage.local.get("last"));
  const bad = KINDS.some((k) => last[k] && (last[k].action === "offline" || last[k].action === "error"));
  await chrome.action.setBadgeText({ text: bad ? "!" : "" });
  if (bad) await chrome.action.setBadgeBackgroundColor({ color: "#c0392b" });
}

async function push(kind, reason) {
  const value = await collect(kind);
  if (!value) {
    if (reason === "manual") await record(kind, { ok: false, action: "none", msg: chrome.i18n.getMessage("msgNoLogin") });
    return;
  }
  let out;
  try {
    const { port, token } = await agentConfig();
    const resp = await fetch(`http://127.0.0.1:${port}/push`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Renew-Token": token },
      body: JSON.stringify({ kind, value, reason }),
    });
    out = await resp.json();
  } catch (e) {
    out = { ok: false, action: "offline", msg: chrome.i18n.getMessage("msgOffline") };
  }
  await record(kind, out);
  return out;
}

function schedule(kind) {
  // Re-creating an alarm with the same name replaces it, so a burst of cookie changes
  // (one sign-in rewrites several cookies) ends in a single push 30 s after the last one.
  chrome.alarms.create(`push:${kind}`, { delayInMinutes: 0.5 });
}

chrome.cookies.onChanged.addListener(({ cookie, removed }) => {
  if (removed) return;
  const domain = cookie.domain.replace(/^\./, "");
  if (domain === "monashuni.okta.com") schedule("okta");
  else if (domain === "learning.monash.edu" && cookie.name.startsWith("MoodleSession")) schedule("moodle");
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === "heartbeat") {
    for (const kind of KINDS) await push(kind, "heartbeat");
  } else if (alarm.name.startsWith("push:")) {
    await push(alarm.name.slice(5), "changed");
  }
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg && msg.type === "portal" && typeof msg.value === "string" && sender.id === chrome.runtime.id) {
    chrome.storage.session.get("portal").then(({ portal }) => {
      if (portal !== msg.value) {
        chrome.storage.session.set({ portal: msg.value }).then(() => schedule("portal"));
      }
    });
    return false;
  }
  if (msg && msg.type === "checkNow") {
    (async () => {
      for (const kind of KINDS) await push(kind, "manual");
      sendResponse({ done: true });
    })();
    return true;  // answer asynchronously
  }
  return false;
});

function start() {
  chrome.alarms.create("heartbeat", { delayInMinutes: 1, periodInMinutes: 30 });
  updateBadge();
}

chrome.runtime.onInstalled.addListener(start);
chrome.runtime.onStartup.addListener(start);
