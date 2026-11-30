const NAMES = { okta: "Okta（OnTrack）", moodle: "Moodle", portal: "学生门户" };
const LABELS = {
  kept: ["服务器仍有效", "ok"],
  installed: ["已自动续期", "ok"],
  rejected: ["这台 Chrome 的登录也失效了", "bad"],
  error: ["出错", "bad"],
  offline: ["本机续期程序没运行", "bad"],
  none: ["这台 Chrome 里没有这项登录", ""],
};

function ago(ms) {
  const m = Math.round((Date.now() - ms) / 60000);
  return m < 1 ? "刚刚" : m < 90 ? `${m} 分钟前` : `${Math.round(m / 60)} 小时前`;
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
      st.textContent = kind === "portal" ? "打开学生门户后才会检查" : "还没检查过";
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
  e.target.textContent = "检查中…（最多一两分钟）";
  await chrome.runtime.sendMessage({ type: "checkNow" });
  e.target.disabled = false;
  e.target.textContent = "立即检查";
  render();
});

render();
