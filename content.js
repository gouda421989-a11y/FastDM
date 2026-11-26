(() => {
  const btn = document.createElement("div");
  btn.textContent = "⬇ Download with FastDM";
  Object.assign(btn.style, {
    position: "fixed", zIndex: 2147483647, display: "none", cursor: "pointer",
    background: "#1a73e8", color: "#fff", font: "600 13px sans-serif", padding: "7px 12px",
    borderRadius: "6px", boxShadow: "0 2px 8px rgba(0,0,0,.4)", userSelect: "none"
  });
  document.documentElement.appendChild(btn);

  let current = null, hideTimer = null, overBtn = false, lastRun = 0;

  const show = (v) => {
    const r = v.getBoundingClientRect();
    current = v;
    btn.style.top = Math.max(r.top + 10, 4) + "px";
    btn.style.left = Math.max(Math.min(r.right - btn.offsetWidth - 10, innerWidth - btn.offsetWidth - 4), 4) + "px";
    btn.style.display = "block";
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => { if (!overBtn) btn.style.display = "none"; }, 2500);
  };

  document.addEventListener("mousemove", (e) => {
    const now = Date.now();
    if (now - lastRun < 120) return;
    lastRun = now;
    const v = document.elementsFromPoint(e.clientX, e.clientY).find(el => el.tagName === "VIDEO");
    if (v) {
      const r = v.getBoundingClientRect();
      if (r.width >= 200 && r.height >= 120) show(v);
    }
  }, true);

  btn.addEventListener("mouseenter", () => { overBtn = true; clearTimeout(hideTimer); });
  btn.addEventListener("mouseleave", () => { overBtn = false; hideTimer = setTimeout(() => btn.style.display = "none", 800); });

  btn.addEventListener("click", (e) => {
    e.preventDefault(); e.stopPropagation();
    const src = current && (current.currentSrc || current.src || "");
    const direct = /^https?:/i.test(src) && !/\.(m3u8|mpd)(\?|$)/i.test(src);
    chrome.runtime.sendMessage({ type: "fdm-video", src: direct ? src : "", frameUrl: location.href }, (res) => {
      btn.textContent = res && res.ok ? "✔ Sent to FastDM" : "✖ FastDM is not running";
      setTimeout(() => { btn.textContent = "⬇ Download with FastDM"; btn.style.display = "none"; }, 1800);
    });
  }, true);
})();
