(function () {
  const input = document.getElementById("search-input");
  const results = document.getElementById("search-results");
  const status = document.getElementById("search-status");
  if (!input || !results) return;
  let data = [];
  let loaded = false;
  async function load() {
    const res = await fetch("/search/index.json");
    data = await res.json();
    loaded = true;
  }
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function run() {
    const q = input.value.trim().toLowerCase();
    const tokens = q.split(/\s+/).filter(Boolean);
    let rows;
    if (!tokens.length) {
      rows = data.slice(0, 40);
      if (status) status.textContent = `Indexed ${data.length} entries. Type to search drivers, teams, circuits, races, seasons and engines.`;
    } else {
      rows = data.filter((e) => {
        const hay = `${e.title} ${e.subtitle || ""} ${e.keywords || ""} ${e.kind}`.toLowerCase();
        return tokens.every((t) => hay.includes(t));
      });
      if (status) status.textContent = `${rows.length} result${rows.length === 1 ? "" : "s"} for “${input.value.trim()}”`;
    }
    results.innerHTML = rows.length
      ? rows.slice(0, 120).map((e) => `<a href="${esc(e.url)}"><span class="kind">${esc(e.kind)}</span>${esc(e.title)}<span class="sub">${esc(e.subtitle || "")}</span></a>`).join("")
      : `<div class="empty">No matching entries. Try a driver surname, circuit, season year or Grand Prix.</div>`;
  }
  const params = new URLSearchParams(location.search);
  input.value = params.get("q") || "";
  load().then(run).catch(() => {
    if (status) status.textContent = "Search index not generated. Run scripts/build_search.py.";
  });
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { if (loaded) run(); }, 80);
  });
})();
