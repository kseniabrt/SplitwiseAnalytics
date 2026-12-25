/* SplitwiseAnalytics front-end: dashboard (Plotly), editable tables (Tabulator). */
"use strict";

// Brand chart palette: ColorBrewer PuOr (8, colorblind safe), in a slot ORDER chosen so
// neighbouring slots stay distinct on the dark surface (worst neighbours: dE 19.7 normal vision,
// 18.5 protan/deutan; validated with the dataviz palette checker). Change colors here only.
const SERIES = ["#e08214", "#fee0b6", "#b2abd2", "#b35806", "#fdb863", "#8073ac", "#d8daeb", "#542788"];
// More categories than colors: reuse the colors with a hatch pattern (slot 9 = color 1 + "/", ...),
// so every category stays distinguishable without inventing new, less colorblind-safe hues.
const PATTERNS = ["/", "x", ".", "\\", "+", "-", "|"];
const OTHER_COLOR = "#5c6075";                      // recessive gray for "Other"
const PARTICIPANT_COLORS = ["#e08214", "#b2abd2", "#fee0b6", "#8073ac"];  // opposite poles first
const SURFACE = "#0a0d26", TEXT = "#f2dedc", TEXT2 = "#a99ea6", GRID = "#1c2142";

const state = { rows: [], participants: [], taxonomy: {}, currency: "ILS", catSlot: {}, tables: {} };

// ------------------------------------------------------------------ helpers
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, text) => {
  const e = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  if (text !== undefined) e.textContent = text;
  return e;
};
const fmt = (v) => {
  const n = Number(v || 0).toLocaleString(undefined, { maximumFractionDigits: 0 });
  return state.currency === "ILS" ? `₪${n}` : `${n} ${state.currency}`;
};
async function api(url, opts = {}) {
  const r = await fetch(url, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || `Request failed (${r.status})`);
  return body;
}
const postJson = (url, data) =>
  api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

const MESSAGE_SECONDS = 15;  // how long top-of-page messages stay (paused while hovered)
function notify(msg, kind = "danger") {
  const a = el("div", { class: `alert alert-${kind} alert-dismissible py-2 small mb-2`, role: "alert" }, msg);
  const b = el("button", { type: "button", class: "btn-close", "data-bs-dismiss": "alert", "aria-label": "Close" });
  a.appendChild(b);
  $("#alerts").appendChild(a);
  let timer;
  const start = () => { timer = setTimeout(() => a.remove(), MESSAGE_SECONDS * 1000); };
  a.addEventListener("mouseenter", () => clearTimeout(timer));  // reading it: don't hide
  a.addEventListener("mouseleave", start);                      // full time again after leaving
  start();
}

// Colour follows the entity: each category keeps a fixed slot from its position in the
// category list (built-in categories first, then ones you add), so data, filters and new
// categories never repaint existing ones.
function assignCategoryColors() {
  const listed = Object.keys(state.taxonomy).filter((c) => c !== "Other");
  const extra = [...new Set(state.rows.map((r) => r.MainCategory))]
    .filter((c) => c && c !== "Other" && !listed.includes(c)).sort();
  state.catSlot = {};
  [...listed, ...extra].forEach((c, i) => { state.catSlot[c] = i; });
}
const catStyle = (c) => {
  const i = state.catSlot[c];
  if (i === undefined) return { color: OTHER_COLOR, pattern: "" };
  return { color: SERIES[i % SERIES.length],
           pattern: i < SERIES.length ? "" : PATTERNS[(Math.floor(i / SERIES.length) - 1) % PATTERNS.length] };
};
const catColor = (c) => catStyle(c).color;
const catOrder = (a, b) => (state.catSlot[a] ?? 1e9) - (state.catSlot[b] ?? 1e9);
const participantColor = (p) => {
  const i = state.participants.indexOf(p);
  return i >= 0 && i < PARTICIPANT_COLORS.length ? PARTICIPANT_COLORS[i] : OTHER_COLOR;
};

// ------------------------------------------------------------------ data loading
async function loadData() {
  const d = await api("/api/data");
  Object.assign(state, { rows: d.rows, participants: d.participants, taxonomy: d.taxonomy, mismatchNotified: false });
  state.currency = d.rows[0]?.Currency || "ILS";
  $("#sourceName").textContent = `${d.source} · ${d.rows.length} rows`;
  assignCategoryColors();
  buildFilters();
  buildTables();
  updateLowBadge();
  await refreshDashboard();
}

function updateLowBadge() {
  const low = new Set(state.rows.filter((r) => r.Confidence === "low").map((r) => r.Description.trim().toLowerCase()));
  $("#lowBadge").textContent = low.size || "";
}

// ------------------------------------------------------------------ filters
function buildFilters() {
  const months = state.rows.map((r) => r.AffiliatedMonth).sort();
  const [min, max] = [months[0], months[months.length - 1]];
  for (const id of ["#fStart", "#fEnd"]) { $(id).min = min; $(id).max = max; }
  if (!$("#fStart").value || $("#fStart").value < min || $("#fStart").value > max) $("#fStart").value = min;
  if (!$("#fEnd").value || $("#fEnd").value > max || $("#fEnd").value < min) $("#fEnd").value = max;

  const sel = $("#fPerspective"), prev = sel.value;
  sel.replaceChildren(el("option", { value: "total" }, "Total shared cost"),
    ...state.participants.map((p) => el("option", { value: p }, `${p}'s share`)));
  if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;

  const dd = $("#catDropdown"), checked = new Set(selectedCategories());
  dd.replaceChildren();
  Object.keys(state.taxonomy).concat(
    [...new Set(state.rows.map((r) => r.MainCategory))].filter((c) => !(c in state.taxonomy))
  ).forEach((c, i) => {
    const wrap = el("div", { class: "form-check" });
    const cb = el("input", { class: "form-check-input", type: "checkbox", id: `cat${i}`, value: c });
    cb.checked = checked.size === 0 || checked.has(c);
    wrap.append(cb, el("label", { class: "form-check-label", for: `cat${i}` }, c));
    dd.appendChild(wrap);
  });
  updateCatButton();
}
function selectedCategories() {
  const boxes = [...document.querySelectorAll("#catDropdown input")];
  const on = boxes.filter((b) => b.checked).map((b) => b.value);
  return on.length === boxes.length ? [] : on;
}
function updateCatButton() {
  const sel = selectedCategories();
  $("#catDropdownBtn").textContent = sel.length ? `${sel.length} categories` : "All categories";
}

// ------------------------------------------------------------------ dashboard
async function refreshDashboard() {
  const params = new URLSearchParams({
    start: $("#fStart").value, end: $("#fEnd").value,
    perspective: $("#fPerspective").value || "total", categories: selectedCategories().join(","),
  });
  const d = await api(`/api/dashboard?${params}`);
  renderKpis(d);
  renderChart("monthly", monthlyChart(d.monthly));
  renderChart("categories", categoriesChart(d.categories));
  renderChart("sunburst", sunburstChart(d.hierarchy));
  renderChart("items", itemsChart(d.top_items));
  renderChart("payers", payersChart(d.payers));
  renderChart("balances", balancesChart(d.balances));
}

function renderKpis(d) {
  const s = d.summary, bal = d.balances.final;
  const tiles = [
    ["Total spending", fmt(s.total), `${s.months} months`],
    ["Monthly average", fmt(s.monthly_avg), "over the selected range"],
    ["Expenses", s.count.toLocaleString(), `${s.low_confidence} low-confidence`],
  ];
  const owed = Object.entries(bal).sort((a, b) => b[1] - a[1]);
  const check = d.totals_check;
  const checkNote = { match: "✓ matches the file's total row", no_file_total: "computed from the rows",
    mismatch: "⚠ differs from the file's total row (computed value used)" }[check.status];
  if (owed.length === 2 && Math.abs(owed[0][1]) > 0.005) {
    tiles.push(["Current balance", fmt(owed[0][1]), `${owed[1][0]} owes ${owed[0][0]} · ${checkNote}`]);
  } else {
    tiles.push(["Current balance", owed.map(([p, v]) => `${p}: ${fmt(v)}`).join(" · ") || "—", `settled up · ${checkNote}`]);
  }
  if (check.status === "mismatch" && !state.mismatchNotified) {
    state.mismatchNotified = true;
    const fileVals = Object.entries(check.file).map(([p, v]) => `${p} ${fmt(v)}`).join(", ");
    notify(`The file's "Total balance" row (${fileVals}) doesn't match the expense rows. ` +
      "The app uses the balances it computes from the rows; some rows may be missing or edited.", "warning");
  }
  $("#kpis").replaceChildren(...tiles.map(([label, value, sub]) => {
    const col = el("div", { class: "col-6 col-lg-3" }), k = el("div", { class: "kpi" });
    k.append(el("div", { class: "label" }, label), el("div", { class: "value" }, value), el("div", { class: "sub" }, sub));
    col.appendChild(k);
    return col;
  }));
}

const baseLayout = (extra = {}) => ({
  paper_bgcolor: SURFACE, plot_bgcolor: SURFACE, font: { color: TEXT, size: 12 },
  margin: { l: 60, r: 16, t: 10, b: 40 }, bargap: 0.25,
  xaxis: { gridcolor: GRID, linecolor: GRID, tickfont: { color: TEXT2 }, ...(extra.xaxis || {}) },
  yaxis: { gridcolor: GRID, linecolor: GRID, tickfont: { color: TEXT2 }, zerolinecolor: "#2a3060", ...(extra.yaxis || {}) },
  legend: { orientation: "h", y: 1.12, font: { color: TEXT2 }, traceorder: "normal" },
  hoverlabel: { bgcolor: "#0f1335", bordercolor: "#2a3060", font: { color: TEXT } },
  ...Object.fromEntries(Object.entries(extra).filter(([k]) => !["xaxis", "yaxis"].includes(k))),
});
// 2px surface gap between fills; optional hatch pattern(s) for categories beyond the 8 colors.
const barMarker = (color, pattern = "") => ({
  color, line: { color: SURFACE, width: 2 },
  pattern: { shape: pattern, fillmode: "overlay", fgcolor: SURFACE, size: 7, solidity: 0.35 },
});
const catMarker = (cats) => barMarker(cats.map(catColor), cats.map((c) => catStyle(c).pattern));

function monthlyChart(m) {
  // every category is its own series (color, or color + pattern); stacked in slot order so
  // neighbouring segments are the validated neighbouring colors; "Other" on top
  const folded = Object.fromEntries(m.series.map((s) => [s.name, s.values]));
  const names = Object.keys(folded).sort(catOrder);
  return {
    data: names.map((n) => ({
      type: "bar", name: n, x: m.months, y: folded[n], marker: barMarker(catColor(n), catStyle(n).pattern),
      hovertemplate: `<b>%{y:,.0f}</b> ${n}<br>%{x}<extra></extra>`,
    })),
    layout: baseLayout({ barmode: "stack", yaxis: { title: { text: state.currency, font: { color: TEXT2 } } } }),
    table: { cols: ["Month", ...names, "Total"], rows: m.months.map((mo, i) => {
      const vals = names.map((n) => folded[n][i]);
      return [mo, ...vals.map(fmt), fmt(vals.reduce((a, b) => a + b, 0))];
    }) },
  };
}

function categoriesChart(cats) {
  const c = [...cats].reverse();
  return {
    data: [{ type: "bar", orientation: "h", y: c.map((x) => x.category), x: c.map((x) => x.amount),
      marker: catMarker(c.map((x) => x.category)),
      text: c.map((x) => `${fmt(x.amount)} · ${(x.share * 100).toFixed(0)}%`), textposition: "outside",
      textfont: { color: TEXT2 }, cliponaxis: false,
      hovertemplate: "<b>%{x:,.0f}</b><br>%{y}<extra></extra>" }],
    layout: baseLayout({ margin: { l: 110, r: 90, t: 10, b: 30 }, showlegend: false }),
    table: { cols: ["Category", "Amount", "Share", "Count"],
      rows: cats.map((x) => [x.category, fmt(x.amount), `${(x.share * 100).toFixed(1)}%`, x.count]) },
  };
}

function sunburstChart(h) {
  const ids = [], labels = [], parents = [], values = [], colors = [];
  const add = (id, label, parent, value, color) => { ids.push(id); labels.push(label); parents.push(parent); values.push(value); colors.push(color); };
  const mains = {}, subs = {};
  h.forEach((r) => {
    mains[r.main] = (mains[r.main] || 0) + r.amount;
    const sk = `${r.main}/${r.sub}`;
    subs[sk] = (subs[sk] || 0) + r.amount;
  });
  Object.entries(mains).forEach(([m, v]) => add(m, m, "", v, catColor(m)));
  Object.entries(subs).forEach(([k, v]) => {
    const [m, s] = [k.split("/")[0], k.slice(k.indexOf("/") + 1)];
    if (s) add(k, s, m, v, catColor(m));
  });
  h.forEach((r) => add(`${r.main}/${r.sub}/${r.item}`, r.item, r.sub ? `${r.main}/${r.sub}` : r.main, r.amount, catColor(r.main)));
  return {
    data: [{ type: "sunburst", ids, labels, parents, values, branchvalues: "total", maxdepth: 2,
      marker: { colors, line: { color: SURFACE, width: 2 } }, insidetextorientation: "radial",
      hovertemplate: "<b>%{value:,.0f}</b><br>%{label}<br>%{percentRoot:.1%} of total<extra></extra>" }],
    layout: baseLayout({ margin: { l: 0, r: 0, t: 0, b: 0 } }),
    note: "Click a slice to drill down.",
    table: { cols: ["Category", "Sub-category", "Item", "Amount"],
      rows: [...h].sort((a, b) => b.amount - a.amount).map((r) => [r.main, r.sub || "—", r.item, fmt(r.amount)]) },
  };
}

function itemsChart(items) {
  const it = [...items].reverse();
  return {
    data: [{ type: "bar", orientation: "h", y: it.map((x) => x.item), x: it.map((x) => x.amount),
      marker: catMarker(it.map((x) => x.category)), customdata: it.map((x) => [x.category, x.count]),
      hovertemplate: "<b>%{x:,.0f}</b><br>%{y} · %{customdata[0]}<br>%{customdata[1]} purchases<extra></extra>" }],
    layout: baseLayout({ margin: { l: 130, r: 16, t: 10, b: 30 }, showlegend: false }),
    table: { cols: ["Item", "Category", "Amount", "Count"], rows: items.map((x) => [x.item, x.category, fmt(x.amount), x.count]) },
  };
}

function payersChart(p) {
  return {
    data: p.series.map((s) => ({ type: "bar", name: s.name, x: p.months, y: s.values, marker: barMarker(participantColor(s.name)),
      hovertemplate: `<b>%{y:,.0f}</b> paid by ${s.name}<br>%{x}<extra></extra>` })),
    layout: baseLayout({ barmode: "group" }),
    table: { cols: ["Month", ...p.series.map((s) => s.name)], rows: p.months.map((m, i) => [m, ...p.series.map((s) => fmt(s.values[i]))]) },
  };
}

function balancesChart(b) {
  return {
    data: b.series.map((s) => ({ type: "scatter", mode: "lines", name: s.name, x: b.dates, y: s.values,
      line: { color: participantColor(s.name), width: 2, shape: "hv" },
      hovertemplate: `<b>%{y:,.0f}</b> ${s.name}<extra></extra>` })),
    layout: baseLayout({ hovermode: "x unified", yaxis: { title: { text: "net balance (+ is owed)", font: { color: TEXT2 } } } }),
    table: { cols: ["Participant", "Final balance"], rows: Object.entries(b.final).map(([p, v]) => [p, fmt(v)]) },
  };
}

function renderChart(key, spec) {
  const card = document.querySelector(`.chart-card[data-chart="${key}"]`);
  const body = card.querySelector(".card-body"), header = card.querySelector(".card-header");
  let toggle = header.querySelector(".table-toggle");
  if (!toggle) {
    toggle = el("button", { class: "btn btn-sm btn-link table-toggle text-secondary p-0" }, "Table");
    toggle.addEventListener("click", () => { card.dataset.table = card.dataset.table === "1" ? "0" : "1"; refreshDashboard(); });
    header.appendChild(toggle);
  }
  const asTable = card.dataset.table === "1";
  toggle.textContent = asTable ? "Chart" : "Table";
  body.replaceChildren();
  const empty = !spec.table.rows.length;
  if (empty) { body.appendChild(el("p", { class: "text-secondary p-3" }, "No data for the selected filters.")); return; }
  if (asTable) {
    const wrap = el("div", { class: "table-responsive", style: "max-height:340px" });
    const t = el("table", { class: "table table-sm table-striped mb-0" });
    const thead = el("thead"), tr = el("tr");
    spec.table.cols.forEach((c) => tr.appendChild(el("th", {}, c)));
    thead.appendChild(tr);
    const tbody = el("tbody");
    spec.table.rows.forEach((r) => { const row = el("tr"); r.forEach((v) => row.appendChild(el("td", { dir: "auto" }, String(v)))); tbody.appendChild(row); });
    t.append(thead, tbody); wrap.appendChild(t); body.appendChild(wrap);
    return;
  }
  const div = el("div", { class: "plot" });
  body.appendChild(div);
  if (spec.note) body.appendChild(el("div", { class: "small text-secondary px-2" }, spec.note));
  Plotly.newPlot(div, spec.data, spec.layout, { displaylogo: false, responsive: true });
}

// ------------------------------------------------------------------ tables
const subOptions = (main) => (state.taxonomy[main] || [""]).filter((s) => s !== "");
// header filter: a dropdown with "All" plus one entry per label (exact match on the stored value)
const choiceFilter = (pairs) => ({
  headerFilter: "list", headerFilterFunc: "=", headerFilterPlaceholder: "All",
  headerFilterParams: { values: [{ label: "All", value: "" }, ...pairs.map(([value, label]) => ({ label, value }))] },
});
const confFormatter = (cell) => {
  const v = cell.getValue();
  return v === "low" ? '<span class="badge text-bg-danger">low</span>' : '<span class="badge text-bg-success">high</span>';
};
const srcFormatter = (cell) => {
  const v = cell.getValue();
  const cls = { user: "text-bg-success", ai: "badge-ai", rules: "text-bg-dark border", none: "text-bg-danger" }[v] || "text-bg-dark";
  const label = { user: "you", ai: '<i class="bi bi-stars"></i> AI', rules: "rules", none: "none" }[v] || v;
  return `<span class="badge badge-src ${cls}">${label}</span>`;
};
const moneyFormatter = (cell) => Number(cell.getValue()).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function categoryColumns() {
  return [
    { title: "Category", field: "MainCategory", editor: "list", headerFilter: "input", width: 140,
      editorParams: () => ({ values: Object.keys(state.taxonomy), autocomplete: true, freetext: true, listOnEmpty: true }) },
    { title: "Sub-category", field: "SubCategory", editor: "list", headerFilter: "input", width: 130,
      editorParams: (cell) => ({ values: subOptions(cell.getRow().getData().MainCategory), autocomplete: true,
        freetext: true, allowEmpty: true, listOnEmpty: true }) },
    { title: "Item", field: "Item", editor: "input", headerFilter: "input", width: 150 },
    { title: "Conf.", field: "Confidence", formatter: confFormatter, width: 84, hozAlign: "center",
      ...choiceFilter([["high", "high"], ["low", "low"]]) },
    { title: "Source", field: "CategorySource", formatter: srcFormatter, width: 90, hozAlign: "center",
      ...choiceFilter([["user", "you"], ["ai", "AI"], ["rules", "rules"], ["none", "none"]]) },
  ];
}

async function saveEdit(rowId, field, value, applySame) {
  try {
    const r = await postJson("/api/update", { row_id: rowId, field, value, apply_to_same: applySame });
    applyServerRows(r.rows, r.taxonomy);
  } catch (e) {
    notify(e.message);
    await loadData();
  }
}

function applyServerRows(rows, taxonomy) {
  const byId = Object.fromEntries(rows.map((r) => [r.RowId, r]));
  state.rows = state.rows.map((r) => byId[r.RowId] || r);
  if (taxonomy) state.taxonomy = taxonomy;
  state.tables.rows.updateData(rows);
  state.tables.review.replaceData(reviewData());
  state.tables.cats.replaceData(categoryData());
  assignCategoryColors();
  updateLowBadge();
  dashboardStale = true;
}

function reviewData() {
  const groups = {};
  state.rows.forEach((r) => {
    const k = r.Description.trim().toLowerCase();
    if (!groups[k]) groups[k] = { ...r, Count: 0, Total: 0 };
    groups[k].Count += 1;
    groups[k].Total += r.Cost;
  });
  return Object.values(groups);
}

function categoryData() {
  const counts = {};
  state.rows.forEach((r) => {
    const k = `${r.MainCategory}\u0000${r.SubCategory}`;
    counts[k] = counts[k] || { n: 0, amount: 0 };
    counts[k].n += 1; counts[k].amount += r.IsPayment ? 0 : r.Cost;
  });
  const out = [];
  Object.entries(state.taxonomy).forEach(([m, subs]) => (subs.length ? subs : [""]).forEach((s) => {
    const c = counts[`${m}\u0000${s}`] || { n: 0, amount: 0 };
    out.push({ main: m, sub: s, n: c.n, amount: c.amount });
  }));
  return out;
}

function buildTables() {
  const lowRow = (row) => row.getElement().classList.toggle("low-conf", row.getData().Confidence === "low");
  const pay = state.participants.map((p) => ({ title: p, field: p, hozAlign: "right", formatter: moneyFormatter, width: 85 }));
  const rowsCols = [
    { title: "Date", field: "Date", width: 100, headerFilter: "input", sorter: "string" },
    { title: "Description", field: "Description", headerFilter: "input", minWidth: 160 },
    { title: "Cost", field: "Cost", hozAlign: "right", formatter: moneyFormatter, width: 90 },
    ...pay,
    { title: "Paid by", field: "PaidBy", editor: "list", width: 90,
      editorParams: () => ({ values: [...state.participants, "Unknown"] }), headerFilter: "input" },
    { title: "Affiliated month", field: "AffiliatedMonth", editor: "input", width: 120, headerFilter: "input",
      validator: ["required", "regex:^\\d{4}-(0[1-9]|1[0-2])$"] },
    ...categoryColumns(),
  ];
  if (state.tables.rows) state.tables.rows.destroy();
  state.tables.rows = new Tabulator("#rowsTable", {
    data: state.rows, index: "RowId", columns: rowsCols, layout: "fitColumns", height: "70vh",
    initialSort: [{ column: "Date", dir: "desc" }], rowFormatter: lowRow, pagination: false,
  });
  state.tables.rows.on("cellEdited", (cell) => {
    if (cell.getValue() === cell.getOldValue()) return;
    saveEdit(cell.getRow().getData().RowId, cell.getField(), cell.getValue(), $("#applySame").checked);
  });
  state.tables.rows.on("validationFailed", () => notify("Affiliated month must look like YYYY-MM", "warning"));

  const confirmCol = { title: "", width: 46, hozAlign: "center", headerSort: false,
    formatter: (cell) => (cell.getRow().getData().Confidence === "low"
      ? '<button class="btn btn-sm btn-outline-success py-0 px-1" title="Category is correct"><i class="bi bi-check-lg"></i></button>' : ""),
    cellClick: async (e, cell) => {
      if (cell.getRow().getData().Confidence !== "low") return;
      try {
        const r = await postJson("/api/confirm", { row_id: cell.getRow().getData().RowId, apply_to_same: true });
        applyServerRows(r.rows, r.taxonomy);
      } catch (err) { notify(err.message); }
    } };
  if (state.tables.review) state.tables.review.destroy();
  state.tables.review = new Tabulator("#reviewTable", {
    data: reviewData(), index: "RowId", layout: "fitColumns", height: "70vh", rowFormatter: lowRow,
    initialSort: [{ column: "Total", dir: "desc" }, { column: "Confidence", dir: "desc" }],
    columns: [
      { title: "Description", field: "Description", minWidth: 180 },
      { title: "#", field: "Count", width: 60, hozAlign: "right" },
      { title: "Total", field: "Total", width: 100, hozAlign: "right", formatter: moneyFormatter },
      ...categoryColumns(), confirmCol,
    ],
  });
  state.tables.review.on("cellEdited", (cell) => {
    if (cell.getValue() === cell.getOldValue()) return;
    saveEdit(cell.getRow().getData().RowId, cell.getField(), cell.getValue(), true);
  });
  state.tables.review.on("tableBuilt", applyReviewFilters);

  if (state.tables.cats) state.tables.cats.destroy();
  state.tables.cats = new Tabulator("#catTable", {
    data: categoryData(), layout: "fitColumns", height: "60vh", groupBy: "main",
    columns: [
      { title: "Category", field: "main" }, { title: "Sub-category", field: "sub", formatter: (c) => c.getValue() || "—" },
      { title: "Transactions", field: "n", hozAlign: "right" },
      { title: "Amount", field: "amount", hozAlign: "right", formatter: moneyFormatter },
    ],
  });
}

function applyReviewFilters() {
  const t = state.tables.review, q = $("#reviewSearch").value.trim().toLowerCase();
  t.clearFilter();
  t.setFilter((d) => (!$("#lowOnly").checked || d.Confidence === "low") &&
    (!q || [d.Description, d.MainCategory, d.SubCategory, d.Item].some((v) => String(v).toLowerCase().includes(q))));
}

// ------------------------------------------------------------------ AI flow
let aiModal, aiPreview = null;
const currentProvider = () => aiPreview.providers.find((x) => x.id === $("#aiProvider").value);
function showProvider() {
  const p = currentProvider();
  localStorage.setItem("aiProvider", p.id);  // only the provider name is remembered, never the key
  $("#aiModel").textContent = `model: ${p.model}`;
  $("#aiPrivacy").textContent = p.privacy_note;
  $("#aiKeyUrl").href = p.key_url;
  $("#aiKeyActive").classList.toggle("d-none", !p.session_key);
  $("#aiKeyInput").classList.toggle("d-none", p.session_key);
  $("#aiKeyActiveText").textContent =
    `Key entered for this session (forgotten after ${p.session_minutes_left} min without use).`;
  $("#aiKey").placeholder = p.env_credentials ? "Optional: a key from your environment is set" : "Paste your API key";
  updateSendButton();
}
function updateSendButton() {
  const p = currentProvider();
  $("#aiConfirm").disabled = !aiPreview.descriptions.length ||
    !(p.session_key || p.env_credentials || $("#aiKey").value.trim());
}
async function forgetKey() {
  await postJson("/api/ai/forget", { provider: $("#aiProvider").value });
  await loadAiPreview();
  showProvider();
  notify("Key forgotten.", "success");
}
async function loadAiPreview() {
  const include = $("#aiIncludeConfident").checked ? "1" : "0";
  aiPreview = await api(`/api/ai/preview?include_confident=${include}`);
  const n = aiPreview.descriptions.length;
  $("#aiModalText").textContent = n
    ? `${n} unique item names will be categorized. Items you categorized yourself, or that an AI answered before, are never sent.`
    : "Nothing to send with the current selection.";
  $("#aiIncludeLabel").textContent =
    `Also send the ${aiPreview.confident_count} items the keyword rules already matched confidently (usually not needed)`;
  $("#aiIncludeConfident").closest(".form-check").classList.toggle("d-none", aiPreview.confident_count === 0);
  $("#aiList").replaceChildren(...aiPreview.descriptions.map((d) => el("li", { dir: "auto" }, d)));
}
async function openAi() {
  try {
    $("#aiIncludeConfident").checked = false;  // default: low-confidence items only
    await loadAiPreview();
    if (!aiPreview.descriptions.length && !aiPreview.confident_count) {
      notify("Everything is already categorized by you or an AI.", "info"); return;
    }
    const saved = localStorage.getItem("aiProvider");
    $("#aiProvider").replaceChildren(...aiPreview.providers.map((p) => el("option", { value: p.id }, p.label)));
    $("#aiProvider").value = aiPreview.providers.some((p) => p.id === saved) ? saved : aiPreview.default_provider;
    showProvider();
    aiModal.show();
  } catch (e) { notify(e.message); }
}
async function startAi() {
  const provider = $("#aiProvider").value, key = $("#aiKey").value.trim();
  $("#aiKey").value = "";  // don't keep the key in the page
  try {
    if (key) await postJson("/api/ai/key", { provider, key });
    await postJson("/api/ai/start", { provider, forget_key_after: $("#aiForgetAfter").checked,
      include_confident: $("#aiIncludeConfident").checked });
  } catch (e) { notify(e.message); return; }
  aiModal.hide();
  $("#aiProgress").classList.remove("d-none");
  $("#btnAi").disabled = true;
  const poll = async () => {
    const s = await api("/api/ai/status");
    $("#aiProgressText").textContent = `${s.provider || "AI"} categorizing… ${s.done}/${s.total}`;
    $("#aiProgressBar").style.width = `${s.total ? (100 * s.done) / s.total : 0}%`;
    if (s.running) { setTimeout(poll, 1500); return; }
    $("#aiProgress").classList.add("d-none");
    $("#btnAi").disabled = false;
    if (s.error) notify(`AI categorization stopped after ${s.done}/${s.total} items: ${s.error}`);
    else notify(`AI categorization finished (${s.total} items). Review the highlighted ones.`, "success");
    await loadData();
  };
  poll();
}

// ------------------------------------------------------------------ wiring
let dashboardStale = false;
document.addEventListener("DOMContentLoaded", () => {
  aiModal = new bootstrap.Modal($("#aiModal"));
  $("#btnAi").addEventListener("click", openAi);
  $("#aiConfirm").addEventListener("click", startAi);
  $("#aiProvider").addEventListener("change", showProvider);
  $("#aiKey").addEventListener("input", updateSendButton);
  $("#aiIncludeConfident").addEventListener("change", () =>
    loadAiPreview().then(updateSendButton).catch((e) => notify(e.message)));
  $("#aiForget").addEventListener("click", () => forgetKey().catch((e) => notify(e.message)));
  $("#aiModal").addEventListener("hidden.bs.modal", () => { $("#aiKey").value = ""; });
  $("#btnSample").addEventListener("click", async () => { await postJson("/api/load-sample", {}); await loadData(); });
  $("#fileInput").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    try {
      await api("/api/upload", { method: "POST", body: fd });
      $("#fStart").value = ""; $("#fEnd").value = "";
      await loadData();
      notify(`Loaded ${f.name}`, "success");
    } catch (err) { notify(err.message); }
    e.target.value = "";
  });
  ["#fStart", "#fEnd", "#fPerspective"].forEach((id) => $(id).addEventListener("change", refreshDashboard));
  $("#catDropdown").addEventListener("change", () => { updateCatButton(); refreshDashboard(); });
  $("#rangePresets").addEventListener("click", (e) => {
    const n = Number(e.target.dataset.months);
    if (Number.isNaN(n)) return;
    const max = $("#fEnd").max, min = $("#fStart").min;
    $("#fEnd").value = max;
    if (n === 0) $("#fStart").value = min;
    else {
      const [y, m] = max.split("-").map(Number), d = new Date(y, m - n, 1);
      const v = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
      $("#fStart").value = v < min ? min : v;
    }
    refreshDashboard();
  });
  $("#lowOnly").addEventListener("change", applyReviewFilters);
  $("#reviewSearch").addEventListener("input", applyReviewFilters);
  $("#addCatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await postJson("/api/categories", { main: $("#newMain").value, sub: $("#newSub").value });
      state.taxonomy = r.taxonomy;
      state.tables.cats.replaceData(categoryData());
      buildFilters();
      $("#newMain").value = ""; $("#newSub").value = "";
      notify("Category added", "success");
    } catch (err) { notify(err.message); }
  });
  // Tables are created hidden; redraw when their tab is shown. Refresh charts after edits.
  document.querySelectorAll('button[data-bs-toggle="tab"]').forEach((b) => b.addEventListener("shown.bs.tab", () => {
    Object.values(state.tables).forEach((t) => t && t.redraw(true));
    if (b.dataset.bsTarget === "#tabDash" && dashboardStale) { dashboardStale = false; buildFilters(); refreshDashboard(); }
    if (b.dataset.bsTarget === "#tabDash") window.dispatchEvent(new Event("resize"));
  }));
  // Deep links: /#review, /#rows, /#cats open that tab.
  const tabs = { "#review": "#tabReview", "#rows": "#tabRows", "#cats": "#tabCats" };
  loadData().then(() => {
    const target = tabs[location.hash];
    if (target) bootstrap.Tab.getOrCreateInstance(document.querySelector(`[data-bs-target="${target}"]`)).show();
  }).catch((e) => notify(e.message));
  document.querySelectorAll('button[data-bs-toggle="tab"]').forEach((b) => b.addEventListener("shown.bs.tab", () => {
    const hash = Object.keys(tabs).find((h) => tabs[h] === b.dataset.bsTarget) || "#";
    history.replaceState(null, "", hash === "#" ? location.pathname : hash);
  }));
});
