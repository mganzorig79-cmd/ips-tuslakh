// «Загварын үр дүн» хуудас: /results-оос тоо уншиж харуулна. Файлгүй хэсэгт тоо зохиохгүй.
"use strict";

const $ = (id) => document.getElementById(id);
const NAVY = "#1B2A4A", MUTED = "#94A3B8", TEXT = "#0F172A", GRID = "#E2E8F0";

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c != null) node.append(c);
  return node;
}
const f2 = (v) => (v == null ? "—" : v.toFixed(2));
const pct = (v) => (v == null ? "—" : `${Math.round(v * 100)}%`);
const notDone = (msg = "Үнэлгээ хийгдээгүй") =>
  el("div", { class: "empty" }, el("strong", {}, msg), el("span", { class: "muted" }, " — үр дүнгийн файл алга. Тоо харуулахгүй."));

// Баганын дээр утгыг бичнэ (өнгө биш текстээр уншигдана)
const valueLabels = {
  id: "valueLabels",
  afterDatasetsDraw(chart) {
    const { ctx } = chart;
    ctx.save();
    ctx.font = "600 14px Inter, 'Noto Sans', sans-serif";
    ctx.fillStyle = TEXT;
    ctx.textAlign = "center";
    chart.getDatasetMeta(0).data.forEach((bar, i) => {
      ctx.fillText(chart.data.datasets[0].data[i].toFixed(3), bar.x, bar.y - 6);
    });
    ctx.restore();
  },
};

function barChart(canvas, title, labels, values) {
  if (typeof Chart === "undefined") return;
  new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [{
        label: title, data: values,
        backgroundColor: labels.map((l) => ([].concat(l).join(" ") === "Baseline" ? MUTED : NAVY)),
        borderRadius: { topLeft: 4, topRight: 4 }, borderSkipped: "bottom",
        maxBarThickness: 56,
      }],
    },
    options: {
      maintainAspectRatio: false,
      layout: { padding: { top: 22 } },
      scales: {
        y: { min: 0, max: 1, ticks: { stepSize: 0.2, color: "#56657A", font: { size: 14 }, callback: (v) => v.toFixed(1) },
             grid: { color: GRID }, border: { display: false } },
        x: { ticks: { color: TEXT, font: { size: 14 }, maxRotation: 0, autoSkip: false }, grid: { display: false } },
      },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => ` ${title}: ${c.parsed.y.toFixed(3)}` } },
      },
    },
    plugins: [valueLabels],
  });
}

// ---------- 1. ML ----------
function renderML(ml) {
  const body = $("ml-body");
  body.replaceChildren();
  if (!ml) { body.append(notDone()); return; }
  $("ml-meta").textContent = `${ml.өгөгдөл} өгөгдөл · ${ml.өрх.toLocaleString("en-US")} өрх · ${ml.шинж} шинж`;

  const names = ml.загварууд.map((m) => m.нэр.split(" "));  // «Logistic / Regression» — 2 мөрөнд, ташуу биш
  const grid = el("div", { class: "chart-pair" });
  const mk = (title, sub) => {
    const c = el("canvas", { role: "img", "aria-label": `${title}: загвар тус бүрээр` });
    grid.append(el("figure", { class: "mini" }, el("figcaption", {}, el("strong", {}, title), el("span", { class: "muted" }, sub)),
      el("div", { class: "mini-box" }, c)));
    return c;
  };
  const cAcc = mk("Accuracy", " — нийт зөв хувь");
  const cF1 = mk("Macro F1", " — ангилал бүрийг тэнцүү тооцсон");
  body.append(grid);
  body.append(el("p", { class: "hint" }, "Саарал = baseline (үргэлж хамгийн олон ангиллыг таах). Baseline-ийн accuracy өндөр боловч macro F1 маш бага."));

  const base = ml.загварууд.find((m) => m.нэр === "Baseline"), rf = ml.загварууд.find((m) => m.нэр === "Random Forest");
  if (base && rf) body.append(el("div", { class: "callout" },
    `Апп-д ашигласан Random Forest-ийн accuracy ${rf.accuracy.toFixed(3)} нь baseline ${base.accuracy.toFixed(3)}-той бараг ижил. Тиймээс ML оноог зөвхөн туршилтын үзүүлэлт гэж харуулна.`));

  // Хүснэгтээр харах
  const tbl = el("table", { class: "tbl" },
    el("thead", {}, el("tr", {}, el("th", {}, "Загвар"), el("th", {}, "Accuracy"), el("th", {}, "Macro F1"))),
    el("tbody", {}, ...ml.загварууд.map((m) => el("tr", {}, el("td", {}, m.нэр), el("td", {}, m.accuracy.toFixed(3)), el("td", {}, m.macro_f1.toFixed(3))))));
  body.append(el("details", { class: "table-view" }, el("summary", {}, "Хүснэгтээр харах"), tbl));

  body.append(el("div", { class: "callout" }, ml.тайлбар));

  // Насны бүлгээр F1
  body.append(el("h3", { class: "sub" }, "Насны бүлгээр F1"));
  const ages = el("div", { class: "hbars", role: "list" });
  for (const a of ml.насны_бүлэг_f1) {
    ages.append(el("div", { class: "hbar", role: "listitem" },
      el("span", { class: "hbar-label" }, a.бүлэг),
      el("div", { class: "bar" }, el("span", { style: `width:${a.f1 * 100}%` })),
      el("span", { class: "num" }, a.f1.toFixed(2))));
  }
  body.append(ages, el("p", { class: "hint" }, "Насны бүлгүүдийн хооронд том зөрүү алга — загвар аль нэг насныханд илт муу ажиллахгүй байна."));

  barChart(cAcc, "Accuracy", names, ml.загварууд.map((m) => m.accuracy));
  barChart(cF1, "Macro F1", names, ml.загварууд.map((m) => m.macro_f1));
}

// ---------- 2. LLM vs keyword ----------
function renderLLM(d) {
  const body = $("llm-body");
  body.replaceChildren();
  if (!d) { body.append(notDone()); return; }

  body.append(el("p", { class: "meta" }, `Эх файл: ${d.файл} · ${d.огноо ?? "огноо тодорхойгүй"} · ${d.нийт} профайл`));
  if (!d.llm_ажилласан) {
    body.append(el("div", { class: "empty" }, el("strong", {}, "LLM-ийн үнэлгээ хийгдээгүй"),
      el("span", { class: "muted" }, " — сүүлийн ажиллуулалт зөвхөн baseline байсан. Доор зөвхөн baseline-ийн тоо.")));
  } else {
    const tiles = el("div", { class: "tiles" },
      tile(`${d.llm_үнэлэгдсэн}/${d.нийт}`, "LLM үнэлэгдсэн профайл"),
      tile(String(d.llm_үнэлэгдээгүй), "Үнэлэгдээгүй (алдаа/хязгаар) — оноонд тооцоогүй", d.llm_үнэлэгдээгүй > 0));
    body.append(tiles);
  }

  const withLLM = d.llm_ажилласан;
  const cols = withLLM ? 3 : 2;
  const head = el("tr", {}, el("th", {}, "Үзүүлэлт"), el("th", {}, "Түлхүүр үг"), withLLM ? el("th", {}, "LLM") : null);
  const rows = [];
  for (const s of d.хэсгүүд) {
    const hl = s.нэр.includes("эцсийн") ? " hl" : "";
    rows.push(el("tr", { class: "sec-row" + hl }, el("th", { colspan: String(cols), scope: "colgroup" }, s.нэр)));
    for (const [label, key] of [["Accuracy", "accuracy"], ["Macro F1", "macro_f1"], ["Зөрчлийн recall", "recall"]]) {
      rows.push(el("tr", { class: hl.trim() }, el("td", {}, label),
        el("td", {}, s.baseline ? f2(s.baseline[key]) : "—"),
        withLLM ? el("td", {}, s.llm ? f2(s.llm[key]) : "—") : null));
    }
    const prec = (m) => (m ? f2(m.precision) + (m.таасан_зөрчил ? ` (${m.зөв_зөрчил}/${m.таасан_зөрчил})` : "") : "—");
    rows.push(el("tr", { class: hl.trim() }, el("td", {}, "Зөрчлийн precision"), el("td", {}, prec(s.baseline)), withLLM ? el("td", {}, prec(s.llm)) : null));
    rows.push(el("tr", { class: "n-row" + hl }, el("td", {}, "Тоо (N / зөрчил)"),
      el("td", {}, s.baseline ? `${s.baseline.n} / ${s.baseline.n_conf}` : "—"),
      withLLM ? el("td", {}, s.llm ? `${s.llm.n} / ${s.llm.n_conf}` : "—") : null));
  }
  body.append(el("div", { class: "tbl-wrap" }, el("table", { class: "tbl" }, el("thead", {}, head), el("tbody", {}, ...rows))));
  const matrix = renderMatrix(d.матриц);
  if (matrix) body.append(matrix);
  body.append(el("p", { class: "hint" }, "Эцсийн шалгалтын олонлог (P21–P30)-ыг тааруулахад ашиглаагүй — бодит чадварыг хамгийн шударга харуулна. 10 профайл тул нэг профайл = 0.10."));
}

function matrixTable(title, names, m) {
  return el("figure", { class: "matrix" },
    el("figcaption", {}, el("strong", {}, title), el("span", { class: "muted" }, ` — эрсдэлтэй тал руу буруу: ${m.эрсдэлтэй_тал}/${m.n} (${m.эрсдэлтэй_хувь}%), болгоомжтой тал руу буруу: ${m.болгоомжтой_тал}/${m.n}`)),
    el("div", { class: "tbl-wrap" }, el("table", { class: "tbl" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Зөв ↓ / Таасан →"), ...names.map((n) => el("th", { scope: "col" }, n)))),
      el("tbody", {}, ...m.тоо.map((row, i) => el("tr", {}, el("th", { scope: "row" }, names[i]),
        ...row.map((v, j) => el("td", { class: !v ? "zero" : i === j ? "hit" : j > i ? "risky" : "safe" }, String(v)))))))));
}

function renderMatrix(m) {
  if (!m || !m.baseline) return null;
  const box = el("div", {}, el("h3", { class: "sub" }, "Аль тал руугаа андуурсан бэ?"),
    el("p", { class: "muted" }, "Хүнийг жинхэнээс нь эрсдэлтэй профайлд оруулах нь хамгийн аюултай алдаа. Ногоон нь зөв, улаан нь эрсдэлтэй тал руу, шар нь болгоомжтой тал руу андуурсан тоо."));
  if (m.llm) box.append(matrixTable("LLM", m.ангилал, m.llm));
  box.append(matrixTable("Түлхүүр үг", m.ангилал, m.baseline));
  const n = (m.llm || m.baseline).n;
  box.append(el("div", { class: "callout" }, `Түүвэр бага: ердөө ${n} профайл.`
    + (m.llm && m.llm.эрсдэлтэй_тал === 0 ? ` 0/${n} гэдэг нь ийм алдаа хэзээ ч гарахгүй гэсэн үг биш.` : "")));
  return box;
}

function tile(value, label, warn = false) {
  return el("div", { class: "tile" + (warn ? " tile-warn" : "") }, el("div", { class: "tile-num" }, value), el("div", { class: "tile-label" }, label));
}

// ---------- 3. RAG ----------
function renderRAG(d) {
  const body = $("rag-body");
  body.replaceChildren();
  if (!d) { body.append(notDone()); return; }
  body.append(el("p", { class: "meta" }, `Эх файл: ${d.файл} · ${d.огноо ?? "огноо тодорхойгүй"} · хариулсан ${d.хариулсан}/${d.нийт}`
    + (d.хариулаагүй ? ` · хариулаагүй ${d.хариулаагүй} (оноонд тооцоогүй)` : "")));
  const t = (m, label) => tile(m ? pct(m.хувь) : "—", m ? `${label} (${m.зөв}/${m.нийт})` : `${label} — хэмжээгүй`);
  body.append(el("div", { class: "tiles" },
    t(d.хайлт_зөв, "Хайлт хүлээсэн файлыг олсон"),
    t(d.иш_зөв, "Хариулт хүлээсэн файлаас иш татсан"),
    t(d.сөрөг_зөв, "Сөрөг тест: «Мэдээлэл олдсонгүй» гэсэн")));
  body.append(el("div", { class: "callout" }, "Эдгээр нь зөв файл ашигласан эсэхийг хэмжинэ, хариултын зөв байдал биш. Хариултын агуулгыг хүнээр шалгаагүй байна."));
}

// ---------- Эхлэх ----------
async function init() {
  try {
    const res = await fetch("/results");
    if (!res.ok) throw new Error(res.status);
    const d = await res.json();
    renderML(d.ml);
    renderLLM(d.llm);
    renderRAG(d.rag);
  } catch {
    for (const id of ["ml-body", "llm-body", "rag-body"])
      $(id).replaceChildren(el("p", { class: "error" }, "Үр дүнг ачаалж чадсангүй. Сервер ажиллаж байгаа эсэхийг шалгана уу."));
  }
}
document.addEventListener("DOMContentLoaded", init);
