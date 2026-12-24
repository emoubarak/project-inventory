// Inside the hub (iframe): "in-hub" class, and the theme the hub imposes (never stored as a setting of this app).
(() => {
  const HUB = (window.INVENTORY || {}).embed, root = document.documentElement;
  if (window.top === window || !HUB) return;
  root.classList.add("in-hub");
  addEventListener("message", e => {
    if (e.origin !== HUB || !e.data || e.data.hub !== "theme") return;
    const t = e.data.theme;   // "light", "dark" or null (follow the system)
    if (t === "light" || t === "dark") root.dataset.theme = t;
    else delete root.dataset.theme;
  });
  parent.postMessage({hub: "ready"}, HUB);
})();
