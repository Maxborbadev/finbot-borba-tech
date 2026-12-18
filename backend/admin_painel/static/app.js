(() => {
  "use strict";
  const body = document.body;
  const token = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const toggle = document.querySelector(".nav-toggle");
  const backdrop = document.querySelector(".nav-backdrop");
  function setNav(open) {
    body.classList.toggle("nav-open", open);
    toggle?.setAttribute("aria-expanded", String(open));
    if (backdrop) backdrop.hidden = !open;
    if (open) document.querySelector(".side-nav a")?.focus();
    else if (document.activeElement?.closest(".sidebar")) toggle?.focus();
  }
  toggle?.addEventListener("click", () => setNav(!body.classList.contains("nav-open")));
  backdrop?.addEventListener("click", () => setNav(false));
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") {
      setNav(false);
      document.querySelectorAll(".action-menu[open]").forEach(m => m.open = false);
    }
  });
  matchMedia("(min-width: 901px)").addEventListener("change", e => { if (e.matches) setNav(false); });
  document.querySelectorAll("[data-today] span").forEach(el => {
    el.textContent = new Intl.DateTimeFormat("pt-BR", { day: "numeric", month: "long", year: "numeric" }).format(new Date());
  });
  document.querySelectorAll("[data-toggle-password]").forEach(btn => {
    btn.addEventListener("click", () => {
      const field = document.getElementById(btn.dataset.togglePassword);
      if (!field) return;
      const show = field.type === "password";
      field.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", String(show));
      btn.setAttribute("aria-label", show ? "Ocultar senha" : "Mostrar senha");
    });
  });

  const search = document.querySelector("[data-user-search]");
  let filter = "all";
  function filterUsers() {
    const term = (search?.value || "").trim().toLocaleLowerCase("pt-BR");
    let visible = 0;
    document.querySelectorAll(".user-record").forEach(row => {
      const match = (row.dataset.name || "").includes(term) || (row.dataset.phone || "").includes(term);
      const selected = filter === "all" || (filter === "blocked" ? row.dataset.status === "bloqueado" : row.dataset.plan === filter);
      row.hidden = !(match && selected);
      if (!row.hidden) visible++;
    });
    const empty = document.querySelector("[data-no-results]");
    if (empty) empty.hidden = visible > 0 || !document.querySelector(".user-record");
  }
  search?.addEventListener("input", filterUsers);
  document.querySelectorAll("[data-filter]").forEach(btn => btn.addEventListener("click", () => {
    filter = btn.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach(b => {
      b.classList.toggle("selected", b === btn);
      b.setAttribute("aria-pressed", String(b === btn));
    });
    filterUsers();
  }));
  function selectTab(name) {
    const tabs = [...document.querySelectorAll("[data-tab]")];
    if (!tabs.some(t => t.dataset.tab === name)) name = tabs[0]?.dataset.tab;
    tabs.forEach(t => {
      t.classList.toggle("selected", t.dataset.tab === name);
      t.setAttribute("aria-selected", String(t.dataset.tab === name));
    });
    document.querySelectorAll("[data-tab-panel]").forEach(p => p.hidden = p.dataset.tabPanel !== name);
  }
  if (document.querySelector("[data-tab]")) {
    selectTab(new URLSearchParams(location.search).get("tab"));
    document.querySelectorAll("[data-tab]").forEach(t => t.addEventListener("click", () => selectTab(t.dataset.tab)));
  }
  document.addEventListener("click", e => {
    document.querySelectorAll(".action-menu[open]").forEach(m => { if (!m.contains(e.target)) m.open = false; });
  });

  function toast(message) {
    const region = document.querySelector(".toast-region");
    if (!region) return;
    const item = document.createElement("div");
    item.className = "toast";
    item.textContent = message;
    region.replaceChildren(item);
    setTimeout(() => item.remove(), 4500);
  }
  const saved = sessionStorage.getItem("finbot-message");
  if (saved) { sessionStorage.removeItem("finbot-message"); toast(saved); }
  function confirmAction(message) {
    return new Promise(resolve => {
      if (!window.HTMLDialogElement) { resolve(window.confirm(message)); return; }
      const dialog = document.createElement("dialog");
      dialog.className = "confirm-dialog";
      const title = document.createElement("h2"); title.textContent = "Confirmar ação";
      const text = document.createElement("p"); text.textContent = message;
      const actions = document.createElement("div"); actions.className = "form-actions";
      const cancel = document.createElement("button"); cancel.className = "button secondary"; cancel.textContent = "Cancelar";
      const accept = document.createElement("button"); accept.className = "button primary"; accept.textContent = "Confirmar";
      actions.append(cancel, accept); dialog.append(title, text, actions); document.body.append(dialog);
      let result = false;
      cancel.onclick = () => dialog.close();
      accept.onclick = () => { result = true; dialog.close(); };
      dialog.addEventListener("close", () => { dialog.remove(); resolve(result); }, { once: true });
      dialog.showModal(); cancel.focus();
    });
  }
  async function post(url, options = {}) {
    const response = await fetch(url, { method: "POST", headers: { "X-CSRFToken": token }, ...options });
    if (!response.ok) throw new Error("Não foi possível concluir a ação.");
    return response;
  }
  document.addEventListener("submit", async e => {
    const form = e.target;
    const submitter = e.submitter;
    const message = submitter?.dataset.confirm || form.dataset.confirm;
    if (message && !form.dataset.confirmed) {
      e.preventDefault();
      if (await confirmAction(message)) {
        form.dataset.confirmed = "1";
        form.requestSubmit(submitter || undefined);
      }
      return;
    }
    delete form.dataset.confirmed;
    if (!form.hasAttribute("data-ajax") || submitter?.hasAttribute("formaction")) return;
    e.preventDefault();
    const button = submitter;
    if (button) button.disabled = true;
    try {
      await post(form.action, { body: new FormData(form) });
      sessionStorage.setItem("finbot-message", "Alterações salvas.");
      location.reload();
    } catch (err) { toast(err.message); if (button) button.disabled = false; }
  });
  document.querySelectorAll("[data-delete]").forEach(btn => btn.addEventListener("click", async () => {
    if (!(await confirmAction(btn.dataset.confirm || "Excluir este registro?"))) return;
    btn.disabled = true;
    try {
      const response = await post(btn.dataset.delete);
      const data = await response.json();
      if (!data.sucesso) throw new Error("Não foi possível excluir.");
      sessionStorage.setItem("finbot-message", "Compra excluída."); location.reload();
    } catch (err) { toast(err.message); btn.disabled = false; }
  }));
  document.getElementById("btnPremiumHoje")?.addEventListener("click", async e => {
    if (!(await confirmAction("Conceder 7 dias Premium aos usuários elegíveis de hoje?"))) return;
    e.currentTarget.disabled = true;
    try {
      const response = await post("/admin/premium-hoje");
      const data = await response.json();
      sessionStorage.setItem("finbot-message", data.msg || "Ação concluída."); location.reload();
    } catch (err) { toast(err.message); }
    finally { const btn = document.getElementById("btnPremiumHoje"); if (btn) btn.disabled = false; }
  });

  const ns = "http://www.w3.org/2000/svg";
  const money = n => new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(n);
  function svgEl(tag, attrs = {}, text = "") {
    const el = document.createElementNS(ns, tag);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
    if (text) el.textContent = text;
    return el;
  }
  function empty(el, text) {
    const p = document.createElement("p"); p.className = "empty"; p.textContent = text; el.replaceChildren(p);
  }
  function lineChart(el, data) {
    const income = (data.rendas || []).map(Number), expense = (data.gastos || []).map(Number);
    const max = Math.max(0, ...income, ...expense);
    if (!max) { empty(el, "Nenhum lançamento neste mês."); return; }
    const compact = matchMedia("(max-width: 640px)").matches;
    const chartWidth = compact ? 360 : 500;
    const svg = svgEl("svg", { viewBox: `0 0 ${chartWidth} 190`, role: "img", "aria-label": "Gráfico diário de rendas e gastos" });
    const left = 54, top = 12, width = chartWidth - left - 13, height = 145;
    const ceiling = Math.max(max * 1.1, 1);
    for (let i = 0; i <= 4; i++) {
      const y = top + height * i / 4;
      svg.append(svgEl("line", { x1: left, x2: left + width, y1: y, y2: y, stroke: "#dce5eb", "stroke-dasharray": "3 4" }));
      svg.append(svgEl("text", { x: left - 7, y: y + 4, "text-anchor": "end", fill: "#5d6d7f", "font-size": 10 }, money(ceiling * (1 - i / 4))));
    }
    const x = i => left + width * i / Math.max(income.length - 1, 1);
    const y = v => top + height - height * v / ceiling;
    [income, expense].forEach((values, j) => {
      const color = j ? "#cc6179" : "#087e75";
      svg.append(svgEl("polyline", { points: values.map((v, i) => x(i) + "," + y(v)).join(" "), fill: "none", stroke: color, "stroke-width": 2.7, "stroke-linejoin": "round" }));
      values.forEach((v, i) => {
        const dot = svgEl("circle", { cx: x(i), cy: y(v), r: v ? 3.5 : 1.5, fill: color });
        dot.append(svgEl("title", {}, "Dia " + (i + 1) + " · " + money(v))); svg.append(dot);
      });
    });
    (compact ? [0, 9, 19, 30] : [0, 6, 13, 20, 27, 30]).forEach(i => svg.append(svgEl("text", { x: x(i), y: 179, "text-anchor": "middle", fill: "#5d6d7f", "font-size": compact ? 11 : 10 }, String(i + 1))));
    el.replaceChildren(svg);
  }
  function donutChart(el, data) {
    const values = (data.valores || []).map(Number), labels = data.categorias || [];
    const total = values.reduce((a, b) => a + b, 0);
    if (!total) { empty(el, "Nenhum gasto categorizado neste mês."); return; }
    const colors = ["#087e75","#487cb9","#8669bf","#d08a38","#cc6179","#5f9a9c","#8c9cae"];
    const wrap = document.createElement("div"); wrap.className = "donut-wrap";
    const ring = document.createElement("div"); ring.className = "donut"; ring.setAttribute("role", "img"); ring.setAttribute("aria-label", "Distribuição de gastos por categoria");
    let position = 0;
    const slices = values.map((v, i) => { const start = position; position += 100 * v / total; return colors[i % colors.length] + " " + start + "% " + position + "%"; });
    ring.style.background = "conic-gradient(" + slices.join(",") + ")";
    const legend = document.createElement("div"); legend.className = "donut-legend";
    labels.forEach((label, i) => {
      const row = document.createElement("span"), dot = document.createElement("i");
      dot.className = "legend-dot"; dot.style.background = colors[i % colors.length];
      row.append(dot, document.createTextNode(label + " · " + Math.round(values[i] / total * 100) + "%")); legend.append(row);
    });
    wrap.append(ring, legend); el.replaceChildren(wrap);
  }
  document.querySelectorAll("[data-chart]").forEach(async el => {
    try {
      const response = await fetch(el.dataset.url);
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (el.dataset.chart === "line") lineChart(el, data); else donutChart(el, data);
    } catch { empty(el, "Não foi possível carregar o gráfico."); }
  });
})();
