// Texts come from _locales/<lang>/messages.json (Chrome picks the browser's language; English otherwise).
const T = (key, ...args) => chrome.i18n.getMessage(key, args.map(String));
const NAMES = { okta: T("nameOkta"), moodle: T("nameMoodle"), portal: T("namePortal") };
const LABELS = {
  kept: [T("stKept"), "ok"],
  installed: [T("stInstalled"), "ok"],
  rejected: [T("stRejected"), "bad"],
  error: [T("stError"), "bad"],
  offline: [T("stOffline"), "bad"],
  none: [T("stNone"), ""],
};

document.documentElement.lang = chrome.i18n.getUILanguage();
document.getElementById("title").textContent = T("popupTitle");
document.getElementById("check").textContent = T("checkNow");
document.getElementById("note").textContent = T("note");

function ago(ms) {
  const m = Math.round((Date.now() - ms) / 60000);
  return m < 1 ? T("agoJustNow") : m < 90 ? T("agoMinutes", m) : T("agoHours", Math.round(m / 60));
}

async function render() {
  const { last = {} } = await chrome.storage.local.get("last");
  const rows = document.getElementById("rows");
  rows.textContent = "";
  for (const kind of Object.keys(NAMES)) {
    const s = last[kind];
    const row = document.createElement("div");
    row.className = "row";
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = NAMES[kind];
    const st = document.createElement("span");
    st.className = "st";
    if (!s) {
      st.textContent = kind === "portal" ? T("notCheckedPortal") : T("notChecked");
    } else {
      const [label, cls] = LABELS[s.action] || [s.action, ""];
      st.textContent = `${label} · ${ago(s.checkedAt || s.at)}`;
      if (cls) st.classList.add(cls);
      if (s.msg && cls === "bad") st.title = s.msg;
    }
    row.append(name, st);
    rows.append(row);
  }
}

document.getElementById("check").addEventListener("click", async (e) => {
  e.target.disabled = true;
  e.target.textContent = T("checking");
  await chrome.runtime.sendMessage({ type: "checkNow" });
  e.target.disabled = false;
  e.target.textContent = T("checkNow");
  render();
});

render();
