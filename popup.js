const on = document.getElementById("on"), msg = document.getElementById("msg");
chrome.storage.local.get("enabled").then(({ enabled = true }) => on.checked = enabled);
on.onchange = () => chrome.storage.local.set({ enabled: on.checked });
document.getElementById("page").onclick = async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const r = await fetch("http://127.0.0.1:9614/add", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-FastDM": "1" },
      body: JSON.stringify({ url: tab.url, video: true })
    });
    msg.textContent = r.ok ? "Sent to FastDM ✔" : "FastDM refused the link";
  } catch (e) { msg.textContent = "FastDM is not running"; }
};
