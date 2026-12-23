// STRATIVA — үндсэн хуудасны логик (энгийн JS, framework-гүй)
"use strict";

const $ = (id) => document.getElementById(id);

// Ангиллын өнгө: хадгаламж хөх, бонд ногоон, хувьцаа улбар, алт шар. Нэр, хувь үргэлж хажууд нь бичигдэнэ
const ASSET_COLORS = {
  "Төгрөгийн хадгаламж": "#1F4E79",
  "Долларын хадгаламж": "#6FA3C8",
  "Засгийн газрын бонд": "#0F766E",
  "Компанийн бонд": "#6BB5A6",
  "МХБ ТОП-20": "#C65D3B",
  "Гадаад индексийн ETF": "#E59A6F",
  "Алт": "#D9A441",
  "Нөөц": "#64748B",
};
const PROFILE_TEXT = {
  "Хамгаалалттай": "Мөнгөө алдахгүй байх нь өсөлтөөс чухал. Хадгаламж, Засгийн газрын бонд голлоно.",
  "Тэнцвэртэй": "Хагасыг нь тогтвортой хэрэгсэлд, үлдсэнийг өсөлтөд. Дунд зэргийн хэлбэлзлийг тэвчинэ.",
  "Өсөлтийн": "Урт хугацаанд өсөлт зорино. Багц зарим жилд мэдэгдэхүйц унаж болно.",
};

// Backend хамгийн ихдээ ~65 секундэд хариулна (config.py). Үүнээс удвал холболт тасарсан гэж үзнэ.
const CLIENT_TIMEOUT_MS = 75_000;

let examples = [];
let exampleIdx = 0;
let pending = null;  // хугацаа асуух үед хадгалсан /analyze-ийн хариу: {text, an}

// ---------- Туслах ----------
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "style") node.setAttribute("style", v);
    else node.setAttribute(k, v);
  }
  for (const c of children) if (c != null) node.append(c); // текстийг textContent-оор — XSS-ээс хамгаална
  return node;
}

async function postJSON(url, body, retry = true) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), CLIENT_TIMEOUT_MS);
  let res, data;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctl.signal,
    });
    data = await res.json().catch(() => ({}));
  } catch {
    throw new Error(ctl.signal.aborted
      ? "Сервер хугацаандаа хариу өгсөнгүй. Дахин оролдоно уу."
      : "Сервертэй холбогдож чадсангүй. Интернэтээ шалгаад дахин оролдоно уу.");
  } finally {
    clearTimeout(timer);
  }
  // Апп биш, Render-ийн гарц өөрөө 502 өгвөл (detail байхгүй) нэг удаа дахин оролдоно
  if (res.status === 502 && !data.detail && retry) {
    await new Promise((r) => setTimeout(r, 1500));
    return postJSON(url, body, false);
  }
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? "Оруулсан утгаа шалгана уу." : `Алдаа (${res.status})`);
  }
  return data;
}

const bare = (s) => s.replace(/[\s,]/g, "");                        // «4,000,000» → «4000000»
const comma = (s) => s.replace(/\B(?=(\d{3})+$)/g, ",");          // «4000000» → «4,000,000»
const setMoney = (id, v) => { $(id).value = v == null ? "" : comma(String(v)); };
const num = (id) => {
  const v = bare($(id).value);
  return v === "" ? null : Number(v);
};
const picked = (name) => [...document.querySelectorAll(`input[name="${name}"]:checked`)].map((x) => x.value);
const fmtMoney = (v) => `${Math.round(v).toLocaleString("en-US")} ₮`;
// 4000000 → «4 сая ₮»: олон тэгтэй тоог буруу бичихээс сэргийлнэ
function sayMoney(v) {
  if (!v) return "";
  const [d, w] = v >= 1e9 ? [1e9, "тэрбум"] : v >= 1e6 ? [1e6, "сая"] : v >= 1e3 ? [1e3, "мянга"] : [1, ""];
  return `${+(v / d).toFixed(2)} ${w} ₮`.replace("  ", " ");
}
const fmtPct = (p) => `${Math.round(p * 100)}%`;

function setBusy(btn, busy, label) {
  btn.disabled = busy;
  if (busy) { btn.dataset.label = btn.textContent; btn.textContent = label; }
  else if (btn.dataset.label) btn.textContent = btn.dataset.label;
}

// ---------- Мөнгөн талбар: бичих зуур таслал тавина, серверт цэвэр тоо явна ----------
let before = "";  // өөрчлөгдөхөөс өмнөх утга

function onMoney(e) {
  const i = e.target, at = i.selectionStart;
  let left = bare(i.value.slice(0, at)), right = bare(i.value.slice(at));
  if (/\D/.test(left + right)) return;  // үсэг, цэгийг чимээгүй хаявал өөр тоо болно. Хэвээр үлдээж, алдааг хэлнэ
  // Зөвхөн таслал арилсан бол хажуугийнх нь цифрийг устгана, эс бөгөөс Backspace таслал дээр гацна
  if (left + right === bare(before) && i.value.length < before.length) {
    if (e.inputType === "deleteContentBackward") left = left.slice(0, -1);
    if (e.inputType === "deleteContentForward") right = right.slice(1);
  }
  i.value = comma(left + right);
  let caret = i.value.length;
  for (let n = right.length; n > 0; ) if (i.value[--caret] !== ",") n -= 1;  // баруун талын цифрийн тоо хэвээр
  i.setSelectionRange(caret, caret);
}

// «4,000,000.00 ₮» → 4000000. «1 234,56» шиг бутархайг бүхэл болгож томруулахгүй, алдаа гэж үлдээнэ
function onMoneyPaste(e) {
  const text = e.clipboardData?.getData("text");
  if (!text) return;
  e.preventDefault();
  const clean = text.trim().replace(/\s*(₮|төг(рөг)?\.?|MNT)$/i, "").replace(/[.,]0{1,2}$/, "").replace(/,(?=\d{1,2}$)/, ".");
  const i = e.target;
  i.setRangeText(clean, i.selectionStart, i.selectionEnd, "end");
  i.dispatchEvent(new Event("input", { bubbles: true }));
}

// ---------- Хөдөлгөөн: үр дүн дэлгэцэнд орж ирэхэд donut, замыг нэг удаа зурна ----------
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const scrollHow = () => (calm.matches ? "instant" : "smooth");
const drawer = "IntersectionObserver" in window ? new IntersectionObserver((seen) => {
  for (const { isIntersecting, target } of seen) {
    if (!isIntersecting) continue;
    drawer.unobserve(target);
    target.classList.replace("undrawn", "draw");
  }
}, { threshold: 0.4 }) : null;

function drawOnce(node) {
  node.classList.remove("draw", "undrawn");
  if (!drawer || calm.matches) return;
  node.classList.add("undrawn");
  drawer.observe(node);
}

// ---------- Эхлэх ----------
async function init() {
  $("start-btn").addEventListener("click", () => {
    showStep(1);
    $("input-section").scrollIntoView({ behavior: scrollHow() });
    setTimeout(() => $("step-1").focus({ preventScroll: true }), 400);
  });
  $("example-btn").addEventListener("click", fillExample);
  $("reset-btn").addEventListener("click", resetForm);
  $("ips-form").addEventListener("submit", (e) => e.preventDefault());
  $("ips-form").addEventListener("keydown", onEnter);
  $("submit-btn").addEventListener("click", () => { if (!settling()) submitPlan(); });
  $("next-btn").addEventListener("click", nextStep);
  $("stepper").addEventListener("click", onStepper);
  $("back-btn").addEventListener("click", () => goStep(step - 1));
  $("edit-btn").addEventListener("click", () => goStep(1));
  for (const i of document.querySelectorAll("input.money")) {
    i.addEventListener("beforeinput", () => { before = i.value; });
    i.addEventListener("input", onMoney);
    i.addEventListener("paste", onMoneyPaste);
  }
  for (const x of document.querySelectorAll('input[name="kind"]')) x.addEventListener("change", updateSentence);
  $("f-goal").addEventListener("input", updateSentence);
  $("f-years").addEventListener("input", updateSentence);
  $("kind-clear").addEventListener("click", () => {
    setChoice("kind", null);
    updateSentence();
    document.querySelector('input[name="kind"]').focus();
  });
  $("ask-go").addEventListener("click", () => {
    if ($("ask-years").value) submitPlan();
    else $("ask-years").focus();
  });
  $("ask-skip").addEventListener("click", () => { $("ask-years").value = ""; submitPlan(true); });
  $("chat-form").addEventListener("submit", onAsk);
  $("goal-text").addEventListener("input", () => { textIsUsers = true; $("text-note").hidden = true; updateCount(); clearPending(); });
  $("doc-toggle").addEventListener("click", toggleDoc);
  $("if-years").addEventListener("input", () => changeWhatIf("хугацаа_жил", Number($("if-years").value)));
  $("if-monthly").addEventListener("input", () => changeWhatIf("сарын_нэмэлт", Number($("if-monthly").value)));
  $("if-reset").addEventListener("click", resetWhatIf);
  $("print-btn").addEventListener("click", () => window.print());
  $("ips-form").addEventListener("input", () => { $("form-error").hidden = true; updateForm(); });
  updateForm();
  showStep(1);

  try {
    const [health, ex] = await Promise.all([
      fetch("/api/health").then((r) => r.json()),
      fetch("/api/examples").then((r) => r.json()),
    ]);
    examples = Array.isArray(ex) ? ex : [];
    $("demo-pill").hidden = !health.demo_mode;
  } catch { /* сервергүй үед ч хуудас харагдана */ }
  if (!examples.length) $("example-btn").hidden = true;
}

const MAX_CHARS = 2000;
function updateCount() {
  const n = $("goal-text").value.length;
  const c = $("goal-count");
  c.textContent = `${n}/${MAX_CHARS}`;
  c.classList.toggle("near", n > MAX_CHARS * 0.9);
}

// ---------- 3 алхам ----------
const LAST_STEP = 3;
const NEXT_LABEL = { 1: "Үргэлжлүүлэх: Санхүү →", 2: "Үргэлжлүүлэх: Эрсдэл →" };
let step = 1;
let seen = 1;       // хамгийн хол хүрсэн алхам: түүн хүртэл stepper дээр дарж болно
let readyAt = 0;    // шилжилтийн дараах богино хугацаанд дахин дарсныг үл тооно
const section = (n) => document.querySelector(`.step[data-step="${n}"]`);
const settling = () => performance.now() < readyAt;

// Алхмыг шууд (хөдөлгөөнгүй) харуулна
function showStep(n) {
  step = n;
  seen = Math.max(seen, n);
  for (const s of document.querySelectorAll(".step")) {
    s.getAnimations?.().forEach((a) => a.cancel());
    s.hidden = Number(s.dataset.step) !== n;
  }
  $("step-label").textContent = `Алхам ${n}/${LAST_STEP}`;
  for (const b of $("stepper").querySelectorAll("button")) {
    const k = Number(b.dataset.go), done = k < n;
    b.classList.toggle("done", done);
    b.disabled = k > seen;
    b.firstElementChild.textContent = done ? "✓" : k;
    if (k === n) b.setAttribute("aria-current", "step");
    else b.removeAttribute("aria-current");
    b.setAttribute("aria-label", `${k} ${b.lastElementChild.textContent}${done ? ", дууссан" : ""}`);
  }
  $("back-btn").hidden = n === 1;
  $("next-btn").hidden = n === LAST_STEP;
  if (n < LAST_STEP) $("next-btn").textContent = NEXT_LABEL[n];
  labelSubmit();
  $("form-error").hidden = true;
}

function labelSubmit() {
  const last = step === LAST_STEP, btn = $("submit-btn");
  btn.classList.toggle("btn-primary", last);
  btn.classList.toggle("btn-link", !last);
  if (!btn.disabled) btn.textContent = last ? "IPS гаргах" : "Шууд IPS гаргах";
}

// Хуучин агуулга бүдгэрч, шинэ нь явж буй талаасаа орж ирнэ. Focus гарчиг руу шилжинэ
function goStep(n) {
  if (settling()) return;
  readyAt = performance.now() + 500;
  const from = section(step), side = n > step ? 1 : -1;
  const swap = () => {
    showStep(n);
    $(`step-${n}`).focus({ preventScroll: true });
    document.querySelector(".steps").scrollIntoView({ block: "start", behavior: scrollHow() });
  };
  if (n === step || calm.matches || !from.animate) return swap();
  from.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 120, fill: "forwards" }).onfinish = () => {
    swap();
    section(n).animate([{ opacity: 0, transform: `translateX(${24 * side}px)` }, { opacity: 1, transform: "none" }], { duration: 260, easing: "ease-out" });
  };
}

function nextStep() {
  if (settling()) return;
  const bad = findProblem(step);
  if (bad) showProblem(bad);
  else goStep(step + 1);
}

// Үзсэн алхам руу шууд очно. Урагшлахад энэ алхмын алдааг эхэлж хэлнэ
function onStepper(e) {
  const n = Number(e.target.closest("button")?.dataset.go);
  if (!n || n === step || settling()) return;
  const bad = n > step ? findProblem(step) : null;
  if (bad) showProblem(bad);
  else goStep(n);
}

// Enter маягтыг илгээхгүй: зөвхөн дараагийн алхам руу, эсвэл хугацааны асуултад хариулна
function onEnter(e) {
  if (e.key !== "Enter" || e.isComposing || e.target.tagName !== "INPUT") return;
  e.preventDefault();
  if (e.target.id === "ask-years") $("ask-go").click();
  else if (e.target.matches("input[type=number], input.money") && step < LAST_STEP) nextStep();
}

// ---------- Карт, дүн, хугацаанаас өгүүлбэр үүсгэх ----------
let autoText = "";        // бидний сүүлд оруулсан өгүүлбэр
let textIsUsers = false;  // хэрэглэгч засмагц, эсвэл жишээ орсны дараа текстийг автоматаар өөрчлөхгүй
const PURPOSE = { "Байр авах": "байр авахаар", "Сургалтын төлбөр": "сургалтын төлбөр төлөхөөр", "Тэтгэвэр": "тэтгэвэрт гарахаар" };

function buildSentence() {
  const value = (id) => { const v = num(id); return v > 0 && $(id).checkValidity() ? v : null; };
  const kind = picked("kind")[0], goal = value("f-goal"), y = value("f-years");
  if (!kind && !goal && !y) return "";
  // «123.46 сая» гэж дугуйлбал өөр тоо болох үед бүтнээр нь бичнэ
  const short = goal && sayMoney(goal), exact = goal && Math.abs(goal / (goal >= 1e9 ? 1e9 : goal >= 1e6 ? 1e6 : 1e3) * 100 % 1) < 1e-9;
  const sum = goal ? (goal >= 1e3 && exact ? short : fmtMoney(goal)) : null;
  const time = y ? (y < 1 ? `${y * 12} сарын` : `${y} жилийн`) : null;
  const text = kind === "Хөрөнгө өсгөх"
    ? [time && `${time} хугацаанд`, sum ? `хөрөнгөө ${sum} болгож өсгөмөөр байна.` : "хөрөнгөө өсгөмөөр байна."]
    : [time && `${time} ${kind ? "дараа" : "хугацаанд"}`, PURPOSE[kind], `${sum ?? "мөнгө"} хуримтлуулмаар байна.`];
  const line = text.filter(Boolean).join(" ");
  return line[0].toUpperCase() + line.slice(1);
}

function updateSentence() {
  $("kind-clear").hidden = !picked("kind").length;
  const t = $("goal-text"), note = $("text-note");
  // Хөтөч сэргээсэн текст ч хэрэглэгчийнх: зөвхөн өөрсдийн оруулсан өгүүлбэрийг солино
  if (textIsUsers || t.value !== autoText) {
    note.textContent = "Таны текстийг өөрчлөөгүй. Дээрх сонголттой таарч байгаа эсэхийг шалгаарай.";
    note.hidden = false;
    return;
  }
  autoText = buildSentence();
  if (t.value === autoText) return;
  t.value = autoText;
  updateCount();
  clearPending();
}

// Хөтчийн өөрийн мессеж англиар гардаг тул өөрсдөө бичнэ
function why(i) {
  if (i.matches(".money")) return i.value.trim().startsWith("-") ? "0-аас багагүй байна." : "Зөвхөн бүхэл тоо бичнэ. Жишээ: 4,000,000";
  const v = i.validity, f = (x) => Number(x).toLocaleString("en-US");
  if (v.rangeUnderflow || v.rangeOverflow) return i.max ? `${f(i.min)}–${f(i.max)} хооронд байна.` : `${f(i.min)}-аас багагүй байна.`;
  if (v.stepMismatch) return i.step ? `${i.step}-ийн алхамтай тоо бичнэ.` : "Бүхэл тоо бичнэ.";
  return "Зөвхөн тоо бичнэ.";
}

// Эхний алдааг олно. only: зөвхөн энэ алхмыг шалгах
function findProblem(only = null) {
  if (only == null || only === 1) {
    const text = $("goal-text").value.trim();
    const message = !text ? "Дээрх картаас сонгох, эсвэл зорилгоо өөрийн үгээр бичнэ үү."
      : text.length > MAX_CHARS ? `Текст хэт урт байна. ${MAX_CHARS} тэмдэгтээс хэтрэхгүй бичнэ үү.` : null;
    if (message) return { step: 1, message, focus: () => $("goal-text").focus() };
  }
  for (const i of $("ips-form").querySelectorAll("input[type=number], input.money")) {
    const box = i.closest(".step"), at = box ? Number(box.dataset.step) : null;
    if ((only != null && at !== only) || i.checkValidity()) continue;
    return { step: at, message: `«${i.labels[0].textContent}» талбарын утгыг шалгана уу. ${why(i)}`, focus: () => i.focus() };
  }
  return null;
}

// Алдааг талбарынх нь доор харуулна. Талбаргүй (серверийн) алдаа маягтын төгсгөлд гарна.
function placeError(after) {
  if (after) after.after($("form-error"));
  else $("ips-form").append($("form-error"));
}

function showProblem(p) {
  if (p.step && p.step !== step) showStep(p.step);
  const err = $("form-error");
  p.focus();
  placeError(document.activeElement.closest(".field") ?? (p.step === 1 ? $("goal-text") : null));
  err.textContent = p.message;
  err.hidden = false;
}

// Дүнг үгээр харуулна
function updateForm() {
  for (const i of document.querySelectorAll("input.money")) i.parentElement.querySelector(".say").textContent = sayMoney(Number(bare(i.value)));
}

function setChoice(name, value) {
  for (const x of document.querySelectorAll(`input[name="${name}"]`)) x.checked = x.value === value;
}

const EXAMPLE_KIND = { tentsvertei: "Сургалтын төлбөр", osoltiin: "Тэтгэвэр", zorchiltei: "Сургалтын төлбөр" };

function fillExample() {
  const typed = $("goal-text").value.trim();
  const ours = !typed || typed === autoText || examples.some((x) => x.текст.trim() === typed);
  if (!ours && !confirm("Таны бичсэн текст, тоог жишээгээр солих уу?")) return;
  const ex = examples[exampleIdx % examples.length];
  clearPending();
  exampleIdx += 1;
  $("goal-text").value = ex.текст;
  textIsUsers = true;  // жишээний текстийг ч автоматаар өөрчлөхгүй
  setChoice("kind", EXAMPLE_KIND[ex.id] ?? null);
  $("kind-clear").hidden = !picked("kind").length;
  const t = ex.тоо || {};
  $("f-age").value = t.нас ?? "";
  setMoney("f-income", t.сарын_орлого);
  setMoney("f-debt", t.нийт_өр);
  setMoney("f-savings", t.хадгаламж);
  setMoney("f-assets", t.бусад_хөрөнгө);
  $("f-kids").value = t.хүүхдийн_тоо ?? "";
  $("f-home").checked = !!t.байртай;
  $("f-married").checked = !!t.гэрлэсэн;
  if (t.боловсрол) $("f-edu").value = t.боловсрол;
  setMoney("f-goal", t.зорилтот_дүн);
  $("f-years").value = t.хугацаа_жил ?? "";
  setMoney("f-initial", t.эхний_дүн);
  setMoney("f-monthly", t.сарын_нэмэлт);
  setMoney("f-expense", t.сарын_зарлага);
  $("f-job").value = t.ажлын_тогтвортой ?? "";
  $("f-currency").value = "Төгрөг";
  $("f-today").value = "Тийм";
  $("f-baddebt").checked = false;
  setChoice("drop", t.уналтад);
  setChoice("exp", t.туршлага);
  setChoice("ban", null);
  $("text-note").hidden = true;
  showStep(1);
  updateCount();
  updateForm();
  $("example-btn").textContent = `Жишээгээр бөглөх (${(exampleIdx - 1) % examples.length + 1}/${examples.length})`;
}

function resetForm() {
  $("ips-form").reset();
  autoText = "";
  textIsUsers = false;
  $("kind-clear").hidden = true;
  $("text-note").hidden = true;
  seen = 1;
  showStep(1);
  clearPending();
  updateCount();
  updateForm();
  stopWhatIf();
  $("result-section").hidden = true;
  $("form-error").hidden = true;
  exampleIdx = 0;
  $("example-btn").textContent = "Жишээгээр бөглөх";
  $("step-1").focus({ preventScroll: true });
}

// ---------- IPS гаргах ----------
function clearPending() {
  pending = null;
  $("ask-box").hidden = true;
  $("ask-years").value = "";
}

async function submitPlan(skipYears = false) {
  const text = $("goal-text").value.trim();
  const err = $("form-error");
  err.hidden = true;
  placeError(null);
  const problem = findProblem();
  if (problem) {
    showProblem(problem);
    return;
  }

  // Хугацаагаа нэмж хариулсан бол өмнөх хариуг ашиглана, /analyze-ийг дахин дуудахгүй
  const known = pending?.text === text ? pending.an : null;
  if (known && $("ask-years").value) {
    $("f-years").value = $("ask-years").value;
    updateForm();
  }

  const btn = $("submit-btn");
  $("ask-box").hidden = true;
  stopWhatIf();
  $("result-section").hidden = true;  // хуучин үр дүн шинэ мэдээллийнх мэт харагдахаас сэргийлнэ
  setBusy(btn, true, "Боловсруулж байна…");
  const stop = showProgress();
  const riskBody = buildRiskBody();
  try {
    const [an, risk] = await Promise.all([
      known ?? postJSON("/analyze", { text }),
      riskBody ? postJSON("/risk-score", riskBody).catch((x) => ({ _error: x.message })) : Promise.resolve(null),
    ]);
    pending = { text, an };
    if (an.үр_дүн.хугацаа_жил == null && num("f-years") == null && !skipYears) {
      $("ask-box").hidden = false;
      $("ask-years").focus();
      return;
    }
    const details = buildDetails();
    const plan = await postJSON("/ips-plan", { үр_дүн: an.үр_дүн, нэмэлт: details });
    renderResult(an, risk, plan, details);
    clearPending();
    if (!textIsUsers) updateSentence();  // хугацааг тусад нь асууж авсан бол өгүүлбэрт нэмнэ
    // Явцын мөр, урт товчны бичиг алга болсны дараа гүйлгэнэ, эс бөгөөс хуудас үсэрч товч цэсний доор орно
    stop();
    setBusy(btn, false);
    labelSubmit();
    $("result-section").hidden = false;
    $("profile-title").focus({ preventScroll: true });
    $("result-section").scrollIntoView({ behavior: scrollHow() });
  } catch (x) {
    err.textContent = x.message || "Алдаа гарлаа. Дахин оролдоно уу.";
    err.hidden = false;
  } finally {
    stop();
    setBusy(btn, false);
    labelSubmit();  // хүлээх зуур алхам солигдсон байж болно
  }
}

function showProgress() {
  const p = $("progress");
  const steps = [[0, "Зорилгыг тань уншиж байна…"], [6, "Эрсдэл даах чадвар, хүслийг харьцуулж байна…"],
    [14, "Удаж байна. Сервер сэрж байж магадгүй, хуудсаа бүү хаагаарай."], [30, "Хариу ирэхгүй бол нөөц хариу руу автоматаар шилжинэ."]];
  p.hidden = false;
  const timers = steps.map(([s, t]) => setTimeout(() => { p.textContent = t; }, s * 1000));
  return () => { timers.forEach(clearTimeout); p.hidden = true; p.textContent = ""; };
}

function buildDetails() {
  return {
    нас: num("f-age"), сарын_орлого: num("f-income"), сарын_зарлага: num("f-expense"),
    нийт_өр: num("f-debt"), хадгаламж: num("f-savings"), зорилтот_дүн: num("f-goal"),
    эхний_дүн: num("f-initial"), сарын_нэмэлт: num("f-monthly"), хугацаа_жил: num("f-years"),
    ажлын_тогтвортой: $("f-job").value || null, уналтад: picked("drop")[0] ?? null, туршлага: picked("exp")[0] ?? null,
    зорилгын_валют: $("f-currency").value, өнөөдрийн_үнээр: $("f-today").value === "Тийм", өндөр_хүүтэй_өр: $("f-baddebt").checked, хориг: picked("ban"),
  };
}

function buildRiskBody() {
  const age = num("f-age"), income = num("f-income");
  if (age == null || income == null) return null;  // нас, орлогогүй бол ML оноо гаргахгүй
  const debt = num("f-debt") ?? 0, savings = num("f-savings") ?? 0, assets = num("f-assets");
  return {
    нас: age, сарын_орлого: income, нийт_өр: debt, нөөц_мөнгө: savings,
    цэвэр_хөрөнгө: savings + (assets ?? 0) - debt, бусад_хөрөнгө: assets,
    байртай: $("f-home").checked, хүүхдийн_тоо: num("f-kids") ?? 0,
    гэрлэсэн: $("f-married").checked, боловсрол: $("f-edu").value,
  };
}

function renderResult(an, risk, plan, details) {
  const r = { ...an.үр_дүн, хугацаа_жил: plan.хугацаа_жил, чадвар: plan.профайл.чадвар, хүсэл: plan.профайл.хүсэл };
  const profile = plan.профайл.профайл;

  // Demo тэмдэглэгээ
  const note = $("analyze-demo");
  note.hidden = !an.demo;
  if (an.demo) note.textContent = `${an.demo_тэмдэглэл} · ${an.demo_эх}${an.demo_шалтгаан.includes("timeout") ? " · Gemini хугацаандаа хариу өгсөнгүй" : ""}`;

  // Профайл
  $("profile-card").className = `verdict p-${profile}`;
  $("profile-badge").textContent = profile;
  $("profile-desc").textContent = PROFILE_TEXT[profile];
  $("lvl-ability").textContent = r.чадвар;
  $("lvl-willing").textContent = r.хүсэл;
  $("why-ability").textContent = plan.профайл.чадварын_тайлбар;
  $("why-willing").textContent = plan.профайл.хүслийн_тайлбар;

  // Анхааруулгууд
  const list = [];
  if (r.зөрчил) list.push(r.зөрчлийн_тайлбар || "Эрсдэл даах чадвар, хүсэл хоёр зөрж байна.");
  if (plan.профайл.өөрчлөгдсөн) list.push(`Текстээс «${plan.профайл.анхны_профайл}» гарсан ч таны тоогоор «${profile}» болгож бууруулав.`);
  else if (r.чадвар !== r.хүсэл && !r.зөрчил) list.push(`Чадвар (${r.чадвар}) ба хүсэл (${r.хүсэл}) ялгаатай тул профайлыг бага талаар нь сонгосон.`);
  list.push(...plan.профайл.шалтгаан, ...plan.анхааруулга);
  $("warnings").replaceChildren(...list.map((w) => el("div", { class: "warning" }, el("strong", {}, "Анхаар: "), w)));

  // Хураангуй: зорилго, эхний алхам
  const g = plan.зорилгын_шалгалт;
  $("sum-goal").textContent = goalWord(g);
  $("sum-goal-why").textContent = g ? g.дүгнэлт : "Зорилтот дүн, хугацаагаа бөглөвөл гарна.";
  $("sum-step").textContent = plan.алхам[0];

  renderGoal(g, plan, details);
  renderWhatIf(an, details, plan);
  renderAlloc(plan);
  renderStress(plan);
  renderSecurities(plan);
  renderDoc(plan, list);
  renderML(risk);
}

// ---------- Зорилгын шалгалт ----------
function renderGoal(g, plan, details) {
  $("goal-card").hidden = !g;
  if (!g) return;
  const pct = (v) => (v == null ? "1000%+" : `${v}%`);
  const today = g.өнөөдрийн_үнээр;
  const cell = (label, value, cls = "", small = null) =>
    el("div", { class: `goal-cell ${cls}` }, el("span", {}, label), el("strong", {}, value), small ? el("small", {}, small) : null);
  $("goal-line").replaceChildren(
    cell("Өөрийн хуримтлал", sayMoney(g.өөрийн_хуримтлал) || "0 ₮"),
    cell("Хэрэгтэй өгөөж, жилд", pct(g.хэрэгтэй_өгөөж), `is-${g.код}`, today ? `үнийн өсөлтгүйгээр ${pct(g.инфляцгүй_өгөөж)}` : null));
  renderGoalPath(g, plan, details);
  drawOnce(document.querySelector(".path"));
  $("goal-verdict").textContent = g.дүгнэлт;
  $("goal-hint").textContent = (today ? `Үнэ жилд ${g.инфляцын_таамаг}% өснө гэж таамаглав. Сарын хуримтлалаа нэмэхгүй гэж тооцов. ` : "") + `Харьцуулсан лавлах: 12 сарын төгрөгийн хадгаламж, татварын дараа ойролцоогоор ${g.лавлах_хүү_татварын_дараа}%. `
    + (["эрсдэлтэй", "бодит_бус"].includes(g.код) ? `Энэ хүүгээр хүрэхэд сард ${fmtMoney(g.хэрэгтэй_сарын_хуримтлал)} хуримтлуулна. ` : "")
    + "Хэрэгтэй өгөөж нь амлалт биш, тооцоо.";
}

// Зорилгын зам: дүгнэлт гаргасан яг тэр зорилтот дүнг (g.тооцсон_дүн) харуулна. Замын хэлбэр нь зөвхөн дүрслэл.
function renderGoalPath(g, plan, details) {
  const say = (v) => (sayMoney(v) || "0 ₮").replaceAll(" ", "\u00a0");  // дүн, ₮ хоёр мөрөнд салахгүй
  const now = say(plan.хөрөнгө_оруулах_дүн), goal = say(g.тооцсон_дүн), time = `${plan.хугацаа_жил} жил`;
  const stop = (label, value, small) => el("div", {}, el("span", {}, label), el("strong", {}, value), small ? el("small", {}, small) : null);
  $("goal-path-svg").setAttribute("aria-label", `Одоо ${now}, ${time}ийн дараа зорилго ${goal}`);
  $("goal-path").replaceChildren(
    stop("Одоо", now, "хөрөнгө оруулах дүн"),
    stop("Хугацаа", time, details.сарын_нэмэлт ? `сард ${say(details.сарын_нэмэлт)} нэмнэ` : null),
    stop("Зорилго", goal, g.өнөөдрийн_үнээр ? `үнийн өсөлттэй. Өнөөдрийн үнээр ${say(g.зорилтот_дүн)}` : null));
}

const GOAL_WORD = { "хүрнэ": "Хуримтлалаараа хүрнэ", "боломжтой": "Боломжтой", "эрсдэлтэй": "Эрсдэлтэй", "бодит_бус": "Бодит бус" };
const goalWord = (g) => (g ? GOAL_WORD[g.код] : "Тооцоогүй");

// ---------- «Хэрэв … бол»: хадгалсан /analyze хариугаар зөвхөн /ips-plan дуудна ----------
const IF_DELAY_MS = 300;
let whatIf = null;  // {an, details, plan, change}: сүүлийн үр дүн ба гулсуураар өөрчилсөн утга
let ifTimer = null;
let ifSeq = 0;      // хоцорч ирсэн хариуг үл тооно

function stopWhatIf() {
  clearTimeout(ifTimer);
  ifSeq += 1;
}

function renderWhatIf(an, details, plan) {
  whatIf = { an, details, plan, change: {} };
  resetWhatIf();
}

function resetWhatIf() {
  stopWhatIf();
  whatIf.change = {};
  const y = whatIf.plan.хугацаа_жил, m = whatIf.details.сарын_нэмэлт ?? 0;
  $("if-years").max = Math.max(30, Math.ceil(y ?? 0));
  $("if-years").value = y ?? 5;
  const top = Math.max(1e6, Math.ceil((m * 3) / 1e6) * 1e6);
  $("if-monthly").max = top;
  $("if-monthly").step = top / 100;
  $("if-monthly").value = m;
  showWhatIf(whatIf.plan);
}

function changeWhatIf(key, value) {
  whatIf.change[key] = value;
  labelWhatIf();
  stopWhatIf();
  const seq = ifSeq;
  $("if-card").classList.add("wait");
  ifTimer = setTimeout(async () => {
    const { an, details, change } = whatIf;
    // Хугацааг хоёуланд нь солино: «текст, маягт зөрж байна» гэсэн илүү анхааруулга гарахгүй
    const r = "хугацаа_жил" in change ? { ...an.үр_дүн, хугацаа_жил: change.хугацаа_жил } : an.үр_дүн;
    try {
      const plan = await postJSON("/ips-plan", { үр_дүн: r, нэмэлт: { ...details, ...change } });
      if (seq === ifSeq) showWhatIf(plan);
    } catch (x) {
      if (seq !== ifSeq) return;
      $("if-card").classList.remove("wait");
      $("if-rows").replaceChildren();
      $("if-verdict").textContent = "";
      $("if-warnings").replaceChildren();
      $("if-error").textContent = x.message;
      $("if-error").hidden = false;
    }
  }, IF_DELAY_MS);
}

function labelWhatIf() {
  const y = whatIf.change.хугацаа_жил ?? whatIf.plan.хугацаа_жил, m = whatIf.change.сарын_нэмэлт ?? whatIf.details.сарын_нэмэлт ?? 0;
  $("if-years-out").textContent = y == null ? "тодорхойгүй" : `${y} жил`;
  $("if-monthly-out").textContent = fmtMoney(m);
}

function showWhatIf(plan) {
  labelWhatIf();
  $("if-card").classList.remove("wait");
  $("if-error").hidden = true;
  const now = whatIf.plan;
  const need = (p) => { const g = p.зорилгын_шалгалт; return !g ? "—" : g.хэрэгтэй_өгөөж == null ? "1000%+" : `${g.хэрэгтэй_өгөөж}%`; };
  const stocks = (p) => `${p.хуваарилалт.filter((a) => ["МХБ ТОП-20", "Гадаад индексийн ETF"].includes(a.ангилал)).reduce((s, a) => s + a.хувь, 0)}%`;
  const rows = [["Зорилго", (p) => goalWord(p.зорилгын_шалгалт)], ["Хэрэгтэй өгөөж, жилд", need], ["Профайл", (p) => p.профайл.профайл], ["Хувьцаа, ETF", stocks]];
  $("if-rows").replaceChildren(...rows.map(([label, f]) => el("tr", {}, el("th", { scope: "row" }, label), el("td", {}, f(now)),
    el("td", { class: f(now) === f(plan) ? "" : "changed" }, f(plan)))));
  const g = plan.зорилгын_шалгалт;
  $("if-verdict").textContent = g ? g.дүгнэлт : "Зорилтот дүнгээ маягтад бичвэл хэрэгтэй өгөөж гарна.";
  const known = [...now.профайл.шалтгаан, ...now.анхааруулга];
  const fresh = [...plan.профайл.шалтгаан, ...plan.анхааруулга].filter((w) => !known.includes(w));
  $("if-warnings").replaceChildren(...fresh.map((w) => el("div", { class: "warning" }, el("strong", {}, "Анхаар: "), w)));
}

// ---------- Хуваарилалт: SVG donut + зөвшөөрөгдөх хүрээ ----------
function svg(tag, attrs, ...children) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.append(...children);
  return n;
}

function renderAlloc(plan) {
  const rows = plan.хуваарилалт;
  const R = 84, C = 2 * Math.PI * R;
  const top = svg("text", { x: 110, y: 106, class: "donut-num" }), sub = svg("text", { x: 110, y: 130, class: "donut-sub" });
  const root = svg("svg", { viewBox: "0 0 220 220", role: "img", "aria-label": "Загвар багц: " + rows.map((a) => `${a.ангилал} ${a.хувь}%`).join(", ") });
  // Маск нь зөвхөн анх нэг удаа тойрч нээгдэхэд хэрэгтэй (style.css: donut-draw)
  const ring = svg("g", { mask: "url(#donut-mask)" });
  root.append(svg("mask", { id: "donut-mask", maskUnits: "userSpaceOnUse", x: 0, y: 0, width: 220, height: 220 },
    svg("circle", { cx: 110, cy: 110, r: R, class: "donut-reveal", transform: "rotate(-90 110 110)" })), ring);
  const rest = () => { top.textContent = plan.хөрөнгө_оруулах_дүн ? sayMoney(plan.хөрөнгө_оруулах_дүн) : "100%"; sub.textContent = plan.хөрөнгө_оруулах_дүн ? "хөрөнгө оруулах" : "багц"; };
  let at = 0;
  const hover = (i) => {
    root.classList.toggle("has-hot", i != null);
    [...ring.children].forEach((c, k) => c.classList.toggle("hot", k === i));
    [...$("alloc-legend").children].forEach((l, k) => l.classList.toggle("hot", k === i));
    if (i == null) return rest();
    top.textContent = `${rows[i].хувь}%`;
    sub.textContent = rows[i].ангилал;
  };
  rows.forEach((a, i) => {
    const len = (a.хувь / 100) * C, gap = rows.length > 1 ? 3 : 0;
    const c = svg("circle", { cx: 110, cy: 110, r: R, fill: "none", stroke: ASSET_COLORS[a.ангилал], "stroke-width": 30,
      "stroke-dasharray": `${len - gap} ${C - len + gap}`, "stroke-dashoffset": -at, transform: "rotate(-90 110 110)" });
    c.addEventListener("pointerenter", () => hover(i));
    c.addEventListener("pointerleave", () => hover(null));
    ring.append(c);
    at += len;
  });
  root.append(top, sub);
  rest();
  $("alloc-chart").replaceChildren(root);
  drawOnce($("alloc-chart"));

  const max = Math.max(...rows.map((a) => a.хүрээ[1]));
  $("alloc-legend").replaceChildren(...rows.map((a, i) => {
    const [lo, hi] = a.хүрээ, color = ASSET_COLORS[a.ангилал];
    const li = el("li", {},
      el("span", { class: "sw", style: `background:${color}` }), el("span", { class: "name" }, a.ангилал),
      el("span", { class: "amt" }, a.дүн ? fmtMoney(a.дүн) : ""), el("span", { class: "pct" }, `${a.хувь}%`),
      el("span", { class: "range", title: `Хүрээ ${lo}–${hi}%` },
        el("i", { class: "band", style: `left:${(lo / max) * 100}%;width:${((hi - lo) / max) * 100}%` }),
        el("i", { class: "fill", style: `width:${(a.хувь / max) * 100}%;background:${color}` })),
      el("span", { class: "lim" }, `${lo}–${hi}%`));
    li.addEventListener("pointerenter", () => hover(i));
    li.addEventListener("pointerleave", () => hover(null));
    return li;
  }));
  $("alloc-why").replaceChildren(...plan.хуваарилалтын_шалтгаан.map((t) => el("li", {}, t)));

  // Хувь бүрийн шалтгаан
  $("basis-note").textContent = plan.үндэслэлийн_тэмдэглэл;
  $("basis-list").replaceChildren(...plan.хувийн_үндэслэл.map((b) => el("div", {},
    el("dt", {}, b.ангилал, el("strong", {}, b.суурь === b.хувь ? `${b.хувь}%` : `Суурь ${b.суурь}% → танд ${b.хувь}%`)),
    el("dd", {}, b.шалтгаан))));
}

// ---------- Стресс хувилбар ----------
function renderStress(plan) {
  const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "");
  const pct = (v) => `${sign(v)}${Math.abs(v)}%`;
  $("stress-note").textContent = plan.стресс_тэмдэглэл;
  $("stress-list").replaceChildren(...plan.стресс.map((s) => el("details", { class: "stress" },
    el("summary", {}, el("span", {}, s.нэр),
      el("span", { class: "stress-num" }, el("strong", {}, pct(s.хувь)), s.дүн == null ? null : el("small", {}, sign(s.дүн) + fmtMoney(Math.abs(s.дүн))))),
    el("p", { class: "hint" }, s.тайлбар),
    el("dl", {}, ...s.ангилал.map((a) => el("div", {}, el("dt", {}, a.ангилал, el("strong", {}, pct(a.өөрчлөлт))), el("dd", {}, a.тайлбар)))))));
  $("stress-amount").textContent = plan.хөрөнгө_оруулах_дүн ? `₮ дүнг ${fmtMoney(plan.хөрөнгө_оруулах_дүн)}-өөс тооцов. Мөр дээр дарвал ангилал бүрийн таамаг гарна.`
    : "Хөрөнгө оруулах эхний дүнгээ бичвэл ₮-өөр мөн гарна. Мөр дээр дарвал ангилал бүрийн таамаг гарна.";
}

// ---------- Үнэт цаасны төрөл ----------
const STATUS = { "Тохиромжтой": ["ok", "✓"], "Нөхцөлтэй": ["mid", "!"], "Тохиромжгүй": ["no", "✕"] };
const RISK = ["", "Маш бага", "Бага", "Дунд", "Өндөр", "Маш өндөр"];

function renderSecurities(plan) {
  const groups = Object.keys(STATUS).map((st) => {
    const items = plan.үнэт_цаас.filter((i) => i.төлөв === st);
    if (!items.length) return null;
    const [cls, icon] = STATUS[st];
    return el("section", { class: `sec-group g-${cls}` },
      el("h3", {}, el("span", { class: "st", "aria-hidden": "true" }, icon), st),
      ...items.map((i) => securityRow(i, cls)));
  });
  $("sec-count").textContent = Object.keys(STATUS).map((st) => `${st} ${plan.үнэт_цаас.filter((i) => i.төлөв === st).length}`).join(" · ");
  $("sec-list").replaceChildren(...groups.filter(Boolean));
  const m = plan.лавлах;
  $("sec-src").textContent = `Лавлах тоог ${m.шинэчилсэн}-нд шалгасан: бодлогын хүү ${m.бодлогын_хүү.утга}% (${m.бодлогын_хүү.огноо}), инфляц ${m.инфляц.утга}% (${m.инфляц.огноо}). Өнгөрсөн хүү ирээдүйн өгөөжийг амлахгүй.`;
}

function securityRow(i, cls) {
  const kv = (k, v) => (v ? el("div", {}, el("dt", {}, k), el("dd", {}, v)) : null);
  const ref = i.лавлах && i.холбоос ? el("a", { href: i.холбоос, target: "_blank", rel: "noopener" }, i.лавлах) : i.лавлах;
  const share = i.хувь ? `${i.хувь}%` : i.id === "demand" ? "Нөөц" : "";
  return el("details", { class: "sec" },
    el("summary", {},
      el("span", { class: "sw", style: `background:${cls === "no" ? "#CBD5E1" : ASSET_COLORS[i.ангилал] || "#CBD5E1"}` }),
      el("span", { class: "sec-name" }, i.нэр, el("small", {}, cls === "ok" ? i.юу : i.шалтгаан[0])),
      el("span", { class: "sec-pct" }, share, i.дүн ? el("small", {}, fmtMoney(i.дүн)) : null)),
    el("dl", { class: "sec-more" }, kv("Юу вэ", i.юу), kv("Яагаад", i.шалтгаан.join(" ")), kv("Гол эрсдэл", i.эрсдэлүүд),
      kv("Эрсдэлийн түвшин", `${RISK[i.эрсдэл]} (${i.эрсдэл}/5)`), kv("Хөрвөх чадвар", i.хөрвөх), kv("Хаанаас", i.хаанаас), kv("Лавлах хүү, үзүүлэлт", ref)));
}

// ---------- Баримт бичиг ----------
function renderDoc(plan, warnings) {
  $("doc-date").textContent = `Боловсруулсан огноо: ${plan.огноо}`;
  const row = ([k, v]) => el("div", {}, el("dt", {}, k), el("dd", {}, v));
  // Дэлгэц дээр анхааруулга дээр нь ил байгаа тул эндэхийг зөвхөн PDF-д гаргана
  $("doc-warnings").replaceChildren(...(warnings.length ? [el("h3", {}, "Анхааруулга"), el("ul", {}, ...warnings.map((w) => el("li", {}, w)))] : []));
  $("ips-full").replaceChildren(...plan.баримт.map((s, i) =>
    el("section", {}, el("h3", {}, `${i + 1}. ${s.гарчиг}`), el("dl", { class: "ips" }, ...s.мөр.map(row)))));
  $("ips-steps").replaceChildren(el("h3", {}, "Дараагийн алхмууд"), el("ol", {}, ...plan.алхам.map((t) => el("li", {}, t))));
}

function toggleDoc() {
  const closed = $("doc-body").classList.toggle("collapsed");
  $("doc-toggle").setAttribute("aria-expanded", String(!closed));
  $("doc-toggle").textContent = closed ? "Баримтыг бүрэн харах" : "Баримтыг хураах";
}

function renderML(risk) {
  const body = $("ml-body");
  body.replaceChildren();
  body.classList.remove("ml-gray");
  if (!risk) {
    body.append(el("p", { class: "muted" }, "Нас, сарын орлогоо «Санхүүгийн байдал» хэсэгт бөглөвөл ML загварын оноо гарна."));
    return;
  }
  if (risk._error) {
    body.append(el("p", { class: "muted" }, `ML оноо гаргаж чадсангүй: ${risk._error}`));
    return;
  }
  const gray = !!risk.out_of_range;
  body.classList.toggle("ml-gray", gray);
  if (gray) {
    // Найдваргүй үед оноог саарал харуулж, текстэн дэх (LLM) профайлыг гол болгоно
    body.append(el("div", { class: "warning" }, el("strong", {}, "Анхаар: "),
      `${risk.тайлбар}. Дээрх «Таны профайл»-ыг гол болгоно уу.`));
  }
  body.append(el("div", { class: "ml-row" },
    el("span", { class: "ml-class" }, risk.ангилал),
    el("span", { class: "muted" }, `магадлал ${fmtPct(risk.магадлал)}${gray ? " · найдваргүй" : ""}`)));
  for (const [k, p] of Object.entries(risk.бүх_магадлал)) {
    body.append(el("div", { class: "prob" }, el("span", {}, k),
      el("div", { class: "bar" }, el("span", { style: `width:${(p * 100).toFixed(1)}%` })),
      el("span", { class: "num" }, fmtPct(p))));
  }
  body.append(el("p", { class: "hint" },
    "Америкийн өрхийн судалгаагаар сургасан загвар. Текстэн дэх IPS-ийг гол болгоно уу."));
}

// ---------- Чат ----------
// «файл.pdf, х. 7–9 — Гарчиг» → «Гарчиг, 7–9-р хуудас». Лавлах тоонд «Эх, огноо — холбоос» ирнэ.
function sourceItem(s) {
  const at = s.indexOf(" — ");
  const where = at < 0 ? s : s.slice(0, at), rest = at < 0 ? "" : s.slice(at + 3);
  if (rest.startsWith("https://")) return el("li", {}, `${where}, `, el("a", { href: rest, target: "_blank", rel: "noopener" }, "эх мэдээ"));
  const page = where.match(/, х\. (.+)$/);
  const name = rest || (page ? where.slice(0, page.index) : where);
  return el("li", {}, el("span", { class: "file" }, name), page ? `, ${page[1]}-р хуудас` : "");
}

async function onAsk(e) {
  e.preventDefault();
  const input = $("chat-input");
  const q = input.value.trim();
  if (!q) return;
  const log = $("chat-log");
  log.append(el("div", { class: "msg msg-user" }, q));
  const pending = el("div", { class: "msg msg-bot loading" }, "Эх сурвалжаас хайж байна…");
  log.append(pending);
  log.scrollTop = log.scrollHeight;
  input.value = "";
  const btn = $("chat-btn");
  setBusy(btn, true, "…");

  try {
    const res = await postJSON("/ask", { question: q });
    // Эх сурвалжийн мөрийг текстээс салгаж, доор нь тусад нь харуулна
    const answer = res.хариулт.split("\n\nЭх сурвалж:")[0];
    const msg = el("div", { class: "msg msg-bot" }, answer);
    if (res.эх_сурвалж && res.эх_сурвалж.length) {
      const ul = el("ul");
      for (const s of res.эх_сурвалж) {
        ul.append(sourceItem(s));
      }
      msg.append(el("div", { class: "sources" }, el("b", {}, "Эх сурвалж:"), ul));
    }
    if (res.demo) msg.append(el("div", { class: "hint" }, res.demo_тэмдэглэл));
    pending.replaceWith(msg);
  } catch (x) {
    pending.classList.remove("loading");
    pending.textContent = x.message || "Алдаа гарлаа.";
  } finally {
    setBusy(btn, false);
    log.scrollTop = log.scrollHeight;
    input.focus();
  }
}

document.addEventListener("DOMContentLoaded", init);
