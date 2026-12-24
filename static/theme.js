// Apply the saved theme before the first paint (no flash).
try { const t = JSON.parse(localStorage.getItem("inv-theme")); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
