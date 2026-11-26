const API = "http://127.0.0.1:9614";

async function ping() {
  try { return (await fetch(API + "/ping", { cache: "no-store" })).ok; }
  catch (e) { return false; }
}
async function send(payload) {
  try {
    const r = await fetch(API + "/add", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-FastDM": "1" },
      body: JSON.stringify(payload)
    });
    return r.ok;
  } catch (e) { return false; }
}
async function cookieHeader(url) {
  try {
    const c = await chrome.cookies.getAll({ url });
    return c.map(x => x.name + "=" + x.value).join("; ");
  } catch (e) { return ""; }
}

// Capture normal browser downloads
chrome.downloads.onCreated.addListener(async (item) => {
  const { enabled = true } = await chrome.storage.local.get("enabled");
  if (!enabled) return;
  const url = item.finalUrl || item.url;
  if (!/^https?:/i.test(url)) return;
  if (!(await ping())) return;            // app closed -> let the browser download
  const headers = {};
  if (item.referrer) headers["Referer"] = item.referrer;
  const ck = await cookieHeader(url);
  if (ck) headers["Cookie"] = ck;
  if (await send({ url, headers })) {
    chrome.downloads.cancel(item.id, () => chrome.downloads.erase({ id: item.id }));
  }
});

// Right-click menu
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "fdm-link", title: "Download link with FastDM", contexts: ["link"] });
  chrome.contextMenus.create({ id: "fdm-media", title: "Download media with FastDM", contexts: ["video", "audio"] });
  chrome.contextMenus.create({ id: "fdm-page", title: "Download video from this page (FastDM)", contexts: ["page"] });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  let url = info.linkUrl || info.srcUrl || info.pageUrl;
  let video = info.menuItemId === "fdm-page";
  if (info.menuItemId === "fdm-media" && (!url || url.startsWith("blob:"))) { url = info.pageUrl; video = true; }
  const headers = { Referer: info.pageUrl || "" };
  const ck = await cookieHeader(url);
  if (ck) headers["Cookie"] = ck;
  const ok = await send({ url, video, headers });
  chrome.action.setBadgeText({ text: ok ? "OK" : "!" });
  setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2000);
});

// "Download with FastDM" button shown over videos (content.js)
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.type !== "fdm-video") return;
  (async () => {
    const pageUrl = (sender.tab && sender.tab.url) || msg.frameUrl;
    const direct = !!msg.src;
    const url = direct ? msg.src : pageUrl;
    const headers = { Referer: pageUrl || "" };
    const ck = await cookieHeader(url);
    if (ck) headers["Cookie"] = ck;
    reply({ ok: await send({ url, video: !direct, headers }) });
  })();
  return true; // async reply
});
