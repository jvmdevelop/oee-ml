// Презентация для защиты: make slides  ->  presentation/OEE_защита.pptx + docs/OE2_презентация.pdf
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require("./scripts/apply_theme.js");

const OUT = path.join(__dirname, "OEE_защита.pptx");
const IMG = (f) => path.join(__dirname, "img", f);

// палитра интерфейса: чёрно-белая база, цвета причин как акценты
const THEME = {
  name: "OEE Master",
  headFontFace: "Arial",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "171717", lt1: "FFFFFF", dk2: "525252", lt2: "F5F5F5",
    accent1: "CF1322", // остановки / поломка
    accent2: "D48806", // ожидание сырья / медленные циклы
    accent3: "389E0D", // годные / работа
    accent4: "1677FF", // переналадка
    accent5: "722ED1", // брак
    accent6: "8C8C8C", // иное
    hlink: "1677FF", folHlink: "722ED1",
  },
};
const HEX = { red: "CF1322", amber: "D48806", green: "52C41A", greenDark: "389E0D", blue: "1677FF", purple: "722ED1",
  grey: "8C8C8C", line: "E5E5E5", soft: "F5F5F5", ink: "171717", muted: "737373" };

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 x 5.625
pres.title = "OE² — разбор смены ТПА";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

// ── layouts ──
pres.defineSlideMaster({
  title: "DARK",
  background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.05, w: 8.8, h: 1.65, fontSize: 38, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 2.9, w: 8.2, h: 0.9, fontSize: 18, color: "BFBFBF", valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.5, 0.5, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9, h: 0.65, fontSize: 28, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "OE² · Raduga KDR × Арида", options: { x: 0.5, y: 5.2, w: 5, h: 0.25, fontSize: 10, color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: 9.0, y: 5.2, w: 0.5, h: 0.25, fontSize: 10, color: C.accent6, align: "right" },
});

// ── helpers ──
function timeline(slide, x, y, w, h, stops, light = false) {
  // мотив: лента смены — работа, остановки, перерыв
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: HEX.green }, line: { color: HEX.green }, rectRadius: h / 2, objectName: "лента" });
  for (const s of stops) {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: x + s.from * w, y: y - h * 0.35, w: (s.to - s.from) * w, h: h * 1.7,
      fill: { color: s.color }, line: { color: light ? HEX.ink : "FFFFFF", width: 1.5 }, rectRadius: 0.06, objectName: "остановка",
    });
  }
}
// логотип OE²: кольцо OEE 76 % (нативная дуга) + «E» + «²»
function logo(slide, x, y, cap, dark = true) {
  const ink = dark ? "FFFFFF" : HEX.ink, track = dark ? "3A3A3A" : "EBEBEB";
  slide.addShape(pres.shapes.BLOCK_ARC, { x, y, w: cap, h: cap, fill: { color: track }, line: { color: track, width: 0 },
    angleRange: [0, 359.9], arcThicknessRatio: 0.4, objectName: "логотип трек" });
  slide.addShape(pres.shapes.BLOCK_ARC, { x, y, w: cap, h: cap, fill: { color: ink }, line: { color: ink, width: 0 },
    angleRange: [270, 183.6], arcThicknessRatio: 0.4, objectName: "логотип кольцо" });
  slide.addText("E", { x: x + cap * 1.04, y: y - cap * 0.22, w: cap * 0.95, h: cap * 1.4, fontSize: cap * 72 * 1.38, bold: true,
    color: ink, fontFace: "Arial", margin: 0, valign: "middle", isTextBox: true, objectName: "логотип E" });
  slide.addText("2", { x: x + cap * 1.78, y: y - cap * 0.32, w: cap * 0.5, h: cap * 0.6, fontSize: cap * 72 * 0.5, bold: true,
    color: HEX.amber, fontFace: "Arial", margin: 0, valign: "middle", isTextBox: true, objectName: "логотип ²" });
}
const SHIFT_STOPS = [
  { from: 0.208, to: 0.271, color: HEX.red },    // 09:40–10:10
  { from: 0.479, to: 0.542, color: "D4D4D4" },   // перерыв
  { from: 0.75, to: 0.792, color: HEX.amber },   // 14:00–14:20
];
function card(slide, x, y, w, h, name) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: "FFFFFF" }, line: { color: HEX.line, width: 1 }, rectRadius: 0.12, objectName: name });
}
function circleNum(slide, x, y, n, color = HEX.ink) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.42, h: 0.42, fill: { color }, line: { color }, objectName: `номер ${n}` });
  slide.addText(String(n), { x, y, w: 0.42, h: 0.42, fontSize: 15, bold: true, color: "FFFFFF", align: "center", valign: "middle", margin: 0, isTextBox: true });
}
const T = (text, o) => ({ text, options: o || {} });

// ── 1. титул ──
pres.addSection({ title: "Начало" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Начало" });
logo(s, 0.6, 0.55, 0.5);
s.addText("Кейс 2 · OEE термопластавтоматов", { x: 2.2, y: 0.62, w: 6, h: 0.35, fontSize: 14, color: "A3A3A3", margin: 0, isTextBox: true });
s.addText("Почему станок не выполнил план?", { placeholder: "title" });
s.addText("Разбор смены за 2 минуты: OEE, причина каждой остановки от ИИ, решение мастера", { placeholder: "body" });
timeline(s, 0.6, 4.35, 8.8, 0.16, SHIFT_STOPS);
s.addText("08:00", { x: 0.6, y: 4.62, w: 1, h: 0.25, fontSize: 11, color: "A3A3A3", margin: 0, isTextBox: true });
s.addText("16:00", { x: 8.4, y: 4.62, w: 1, h: 0.25, fontSize: 11, color: "A3A3A3", align: "right", margin: 0, isTextBox: true });
s.addText("Raduga KDR × Арида · Петропавловск", { x: 0.6, y: 5.0, w: 6, h: 0.3, fontSize: 12, color: "A3A3A3", margin: 0, isTextBox: true });
s.addNotes("Здравствуйте. Наш проект отвечает на один вопрос мастера в конце смены: почему станок не выполнил план. Покажу проблему, решение вживую и как запустить его в Радуге.");

// ── 2. боль ──
pres.addSection({ title: "Проблема и решение" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема и решение" });
s.addText("Смена закончилась, а плана нет", { placeholder: "title" });
const pains = [
  { big: "132", unit: "изделия", text: "не хватило до плана 1\u00A0500 в смене S01", color: HEX.red },
  { big: "50", unit: "минут", text: "простоя ≈ 200 несделанных изделий", color: HEX.amber },
  { big: "2", unit: "записи", text: "на одну остановку: станок и мастер — разными словами", color: HEX.ink },
];
pains.forEach((p, i) => {
  const x = 0.5 + i * 3.07;
  card(s, x, 1.25, 2.86, 2.3, `факт ${i + 1}`);
  s.addText([T(p.big, { fontSize: 54, bold: true, color: p.color, fontFace: "Arial" }), T(" " + p.unit, { fontSize: 18, color: HEX.muted })],
    { x: x + 0.25, y: 1.4, w: 2.5, h: 1.0, margin: 0, valign: "bottom", isTextBox: true });
  s.addText(p.text, { x: x + 0.25, y: 2.5, w: 2.4, h: 0.9, fontSize: 15, color: HEX.ink, margin: 0, valign: "top", isTextBox: true });
});
s.addText("Сегодня мастер вручную сводит журнал станка и свои заметки, чтобы понять, сколько стояли и почему. Долго — и причины в 1С попадают неточными.",
  { x: 0.5, y: 3.85, w: 9, h: 0.9, fontSize: 16, color: HEX.muted, margin: 0, isTextBox: true });
s.addNotes("Смена S01: план 1500, сделали 1368, не хватило 132. Станок стоял 50 минут — это около 200 изделий. Одну остановку описывают двое: станок пишет «падение давления», мастер — «устранили течь». Сводят вручную.");

// ── 3. решение ──
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема и решение" });
s.addText("Разбор смены на одном экране", { placeholder: "title" });
s.addImage({ path: IMG("main.jpg"), x: 0.5, y: 1.15, w: 5.6, h: 2.77, altText: "Экран разбора смены: итоги слева, лента и остановка справа", objectName: "скриншот" });
s.addShape(pres.shapes.RECTANGLE, { x: 0.5, y: 1.15, w: 5.6, h: 2.77, fill: { type: "none" }, line: { color: HEX.line, width: 1 }, objectName: "рамка" });
const sol = [
  ["Итоги и потери", "OEE, план и факт, куда делись 1\u00A0800 изделий"],
  ["ИИ называет причину", "по записям станка и мастера; ловит противоречия"],
  ["Решение в 1 нажатие", "Enter — подтвердить, 1–4 — исправить"],
];
sol.forEach(([h, d], i) => {
  const y = 1.15 + i * 1.02;
  circleNum(s, 6.35, y, i + 1);
  s.addText(h, { x: 6.9, y: y - 0.04, w: 2.6, h: 0.4, fontSize: 14, bold: true, color: HEX.ink, margin: 0, valign: "middle", isTextBox: true });
  s.addText(d, { x: 6.9, y: y + 0.36, w: 2.6, h: 0.6, fontSize: 12, color: HEX.muted, margin: 0, valign: "top", isTextBox: true });
});
s.addText("Сверху — вывод одной фразой: «Не хватило 132 изделий; главная потеря — поломка в 09:40, 30 мин ≈ 120 шт»",
  { x: 0.5, y: 4.2, w: 9, h: 0.6, fontSize: 15, italic: true, color: HEX.ink, margin: 0, isTextBox: true });
s.addNotes("Слева итоги смены — видны всегда. Справа рабочая зона мастера: лента смены, остановка, вывод ИИ и кнопки решения. Мастер открывает смену и разбирает её без прокрутки.");

// ── 4. OEE ──
pres.addSection({ title: "Как работает" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Как работает" });
s.addText("OEE считает код — точно как в контроле", { placeholder: "title" });
const parts = [
  ["Доступность", "88,89 %", "400 / 450 мин"],
  ["Скорость", "90 %", "21 600 / 24 000 с"],
  ["Качество", "95 %", "1 368 / 1 440 шт"],
];
parts.forEach(([n, v, d], i) => {
  const x = 0.5 + i * 2.25;
  card(s, x, 1.2, 1.95, 1.45, n);
  s.addText(n, { x: x + 0.2, y: 1.3, w: 1.6, h: 0.3, fontSize: 13, color: HEX.muted, margin: 0, isTextBox: true });
  s.addText(v, { x: x + 0.2, y: 1.6, w: 1.6, h: 0.55, fontSize: 28, bold: true, color: HEX.ink, fontFace: "Arial", margin: 0, isTextBox: true });
  s.addText(d, { x: x + 0.2, y: 2.18, w: 1.6, h: 0.3, fontSize: 12, color: HEX.muted, margin: 0, isTextBox: true });
  s.addText(i < 2 ? "×" : "=", { x: x + 1.95, y: 1.2, w: 0.3, h: 1.45, fontSize: 22, color: HEX.muted, align: "center", valign: "middle", margin: 0, isTextBox: true });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.25, y: 1.2, w: 2.25, h: 1.45, fill: { color: HEX.ink }, line: { color: HEX.ink }, rectRadius: 0.12, objectName: "OEE" });
s.addText([T("OEE\n", { fontSize: 13, color: "BFBFBF" }), T("76 %", { fontSize: 36, bold: true, color: "FFFFFF", fontFace: "Arial" })],
  { x: 7.45, y: 1.25, w: 1.9, h: 1.35, margin: 0, valign: "middle", isTextBox: true });
// потери: 1800 -> 1368
s.addText("Куда делись 1\u00A0800 возможных изделий", { x: 0.5, y: 3.0, w: 6, h: 0.35, fontSize: 15, bold: true, color: HEX.ink, margin: 0, isTextBox: true });
const losses = [["годные 1 368", 1368, HEX.greenDark], ["остановки −200", 200, HEX.red], ["медленные −160", 160, HEX.amber], ["брак −72", 72, HEX.purple]];
let lx = 0.5;
losses.forEach(([label, v, c]) => {
  const w = (v / 1800) * 9;
  s.addShape(pres.shapes.RECTANGLE, { x: lx, y: 3.45, w: w - 0.03, h: 0.5, fill: { color: c }, line: { color: c }, objectName: label });
  lx += w;
});
let gx = 0.5;
losses.forEach(([label, , c]) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: gx, y: 4.08, w: 0.16, h: 0.16, fill: { color: c }, line: { color: c }, rectRadius: 0.03, objectName: "легенда" });
  s.addText(label, { x: gx + 0.24, y: 4.02, w: 1.9, h: 0.28, fontSize: 12, color: HEX.muted, margin: 0, isTextBox: true });
  gx += 2.0;
});
s.addText("−160 «медленных» — это 4 серии циклов по 40 с вместо 30: система находит их сама и показывает на ленте. Контрольные цифры S01 — в автотестах CI.",
  { x: 0.5, y: 4.5, w: 9, h: 0.55, fontSize: 13, color: HEX.muted, margin: 0, isTextBox: true });
s.addNotes("Расчёт полностью детерминированный, ИИ в нём не участвует. Доступность 400 из 450 минут, скорость 90, качество 95 — OEE 76 процентов, ровно как в контрольном примере. Полоса показывает, куда ушли изделия: 200 на остановках, 160 на медленных циклах, 72 брак.");

// ── 5. ИИ ──
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Как работает" });
s.addText("ИИ: причина, противоречия, повторы", { placeholder: "title" });
const ai = [
  ["Классификатор", "TF-IDF + логистическая регрессия: офлайн, мгновенно, дообучается на каждом решении мастера"],
  ["Правила и доводы", "станок и мастер расходятся → код собирает доводы и даёт гипотезу; мастер подтверждает"],
  ["LLM NVIDIA", "nemotron-3.5: рекомендация с историей станка — «3-й раз за 5 смен → заявка механикам»"],
];
ai.forEach(([h, d], i) => {
  const y = 1.2 + i * 1.08;
  circleNum(s, 0.5, y, i + 1, [HEX.ink, HEX.amber, HEX.blue][i]);
  s.addText(h, { x: 1.05, y: y - 0.04, w: 3.3, h: 0.36, fontSize: 15, bold: true, color: HEX.ink, margin: 0, valign: "middle", isTextBox: true });
  s.addText(d, { x: 1.05, y: y + 0.32, w: 3.3, h: 0.66, fontSize: 12, color: HEX.muted, margin: 0, valign: "top", isTextBox: true });
});
s.addImage({ path: IMG("conflict.jpg"), x: 4.7, y: 1.2, w: 4.8, h: 2.13, altText: "Противоречие: станок — поломка, мастер — ожидание сырья; гипотеза с доводами", objectName: "скриншот противоречия" });
s.addShape(pres.shapes.RECTANGLE, { x: 4.7, y: 1.2, w: 4.8, h: 2.13, fill: { type: "none" }, line: { color: HEX.line, width: 1 }, objectName: "рамка" });
s.addText("«Защита гидронасоса» vs «ждали материал» → гипотеза с доводами, Enter — подтвердить",
  { x: 4.7, y: 3.38, w: 4.8, h: 0.3, fontSize: 12, italic: true, color: HEX.muted, margin: 0, isTextBox: true });
card(s, 4.7, 3.78, 2.3, 1.1, "метрика 1");
s.addText([T("97 %\n", { fontSize: 26, bold: true, color: HEX.ink, fontFace: "Arial" }), T("точность на\u00A030 новых остановках (LLM\u00A0—\u00A083\u00A0%)", { fontSize: 11, color: HEX.muted })],
  { x: 4.85, y: 3.83, w: 2.0, h: 1.0, margin: 0, valign: "middle", isTextBox: true });
card(s, 7.2, 3.78, 2.3, 1.1, "метрика 2");
s.addText([T("~1 с\n", { fontSize: 26, bold: true, color: HEX.ink, fontFace: "Arial" }), T("ответ LLM, в фоне — экран не ждёт", { fontSize: 11, color: HEX.muted })],
  { x: 7.35, y: 3.83, w: 2.0, h: 1.0, margin: 0, valign: "middle", isTextBox: true });
s.addNotes("ИИ в три слоя. Классификатор работает без интернета и учится на решениях мастера. Правила ловят противоречия: если станок пишет одно, а мастер другое — код собирает доводы и предлагает гипотезу, мастер подтверждает одним нажатием. Точность честно проверена на 30 новых остановках: 97 %. LLM от NVIDIA видит историю станка и даёт рекомендацию: например, поломка гидравлики третий раз за пять смен. Цифры итога считает код — LLM их не придумывает.");

// ── 6. демо ──
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Как работает" });
s.addText("Демо: смена S01 вживую", { placeholder: "title" });
const demo = [
  ["Открыть S01", "итоги, OEE 76 %, вывод «почему»"],
  ["Остановка 09:40", "обе записи, ИИ «поломка», повтор 3 из 5"],
  ["Исправить на «иное»", "30 мин переходят, простой 50, OEE 76 %"],
  ["Enter на второй", "карточка «Смена разобрана» → дальше"],
  ["S04: противоречие", "гипотеза с доводами; «Станки» — Парето"],
  ["Эмулятор ТПА", "смена ×300, события вживую"],
];
demo.forEach(([h, d], i) => {
  const col = i % 3, row = Math.floor(i / 3);
  const x = 0.5 + col * 3.07, y = 1.2 + row * 1.75;
  card(s, x, y, 2.86, 1.5, `шаг ${i + 1}`);
  circleNum(s, x + 0.2, y + 0.2, i + 1, i === 5 ? HEX.greenDark : HEX.ink);
  s.addText(h, { x: x + 0.75, y: y + 0.17, w: 1.95, h: 0.5, fontSize: 15, bold: true, color: HEX.ink, margin: 0, valign: "middle", isTextBox: true });
  s.addText(d, { x: x + 0.2, y: y + 0.8, w: 2.5, h: 0.6, fontSize: 13, color: HEX.muted, margin: 0, valign: "top", isTextBox: true });
});
s.addNotes("Перед показом: make reset. 1) Открываю S01 — слева итоги, сверху вывод. 2) Остановка 09:40: станок «падение давления», мастер «устранили течь», ИИ — поломка, и это уже третий раз за пять смен. 3) Нажимаю «иное» — 30 минут переходят, простой 50, OEE 76. 4) Enter на второй — смена разобрана, кнопка к следующей. 5) S04 — противоречие: гипотеза «ожидание сырья» с доводами, Enter. Экран «Станки»: потери по всем сменам, главная — медленные циклы. 6) Эмулятор — смена идёт вживую.");

// ── 7. архитектура ──
pres.addSection({ title: "Пилот" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Пилот" });
s.addText("Архитектура: всё — события одного журнала", { placeholder: "title" });
const srcs = ["CSV / Excel", "1С:ERP", "Эмулятор ТПА", "Шлюз станков"];
srcs.forEach((t, i) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.5, y: 1.2 + i * 0.62, w: 1.8, h: 0.48, fill: { color: HEX.soft }, line: { color: HEX.line }, rectRadius: 0.1, objectName: t });
  s.addText(t, { x: 0.5, y: 1.2 + i * 0.62, w: 1.8, h: 0.48, fontSize: 13, color: HEX.ink, align: "center", valign: "middle", margin: 0, isTextBox: true });
});
const boxes = [
  ["Журнал\nсобытий", "append-only; без дублей; решения мастера с историей", 2.75],
  ["Домен\nрасчётов", "OEE · сопоставление остановок · ИИ-причина · повторы", 5.0],
  ["Экран\nмастера", "REST + SSE: данные со станка вживую", 7.25],
];
boxes.forEach(([h, d, x], i) => {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.55, w: 2.0, h: 1.75, fill: { color: i === 0 ? HEX.ink : "FFFFFF" }, line: { color: i === 0 ? HEX.ink : HEX.line }, rectRadius: 0.12, objectName: h });
  s.addText(h, { x: x + 0.15, y: 1.65, w: 1.7, h: 0.6, fontSize: 15, bold: true, color: i === 0 ? "FFFFFF" : HEX.ink, margin: 0, valign: "top", isTextBox: true });
  s.addText(d, { x: x + 0.15, y: 2.3, w: 1.7, h: 0.95, fontSize: 12, color: i === 0 ? "D4D4D4" : HEX.muted, margin: 0, valign: "top", isTextBox: true });
  s.addShape(pres.shapes.LINE, { x: x - 0.22, y: 2.42, w: 0.18, h: 0, line: { color: HEX.muted, width: 1.5, endArrowType: "triangle" }, objectName: "стрелка" });
});
const stack = ["FastAPI", "SQLite → Postgres", "React + Ant Design", "scikit-learn", "NVIDIA NIM", "Docker", "56 тестов · CI"];
let sx = 0.5;
stack.forEach((t) => {
  const w = 0.22 + t.length * 0.085;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: sx, y: 4.0, w, h: 0.4, fill: { color: "FFFFFF" }, line: { color: HEX.line }, rectRadius: 0.2, objectName: t });
  s.addText(t, { x: sx, y: 4.0, w, h: 0.4, fontSize: 12, color: HEX.ink, align: "center", valign: "middle", margin: 0, isTextBox: true });
  sx += w + 0.12;
});
s.addText("Один и тот же вход для CSV, эмулятора и реальных станков — замена источника без переделки системы",
  { x: 0.5, y: 4.55, w: 9, h: 0.4, fontSize: 13, color: HEX.muted, margin: 0, isTextBox: true });
s.addNotes("Всё, что происходит на станке и делает мастер, — события одного журнала. Повторный импорт не создаёт дублей, решения мастера не перезаписываются — видна история. Эмулятор шлёт события в тот же вход, куда на заводе подключится сбор сигналов. Индекс по станку и смене — выдержит рост данных, база меняется на Postgres одной переменной.");

// ── 8. пилот ──
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Пилот" });
s.addText("Пилот в Радуге: запуск за день", { placeholder: "title" });
const pilot = [
  ["Развёртывание", "docker compose up на сервере цеха; мастер открывает браузер на планшете или ПК", HEX.ink],
  ["Перенос данных", "кнопка «Загрузить CSV»: выгрузка из SCADA / Excel в формате кейса", HEX.blue],
  ["Кто вносит", "сигналы — шлюз станков; план — плановик в 1С; брак — ОТК; причины — мастер", HEX.amber],
  ["1С:ERP и офлайн", "план — из 1С по OData; простои — в регистр расширения 1С (код готов); без интернета — классификатор", HEX.greenDark],
];
pilot.forEach(([h, d, c], i) => {
  const col = i % 2, row = Math.floor(i / 2);
  const x = 0.5 + col * 4.6, y = 1.2 + row * 1.55;
  card(s, x, y, 4.4, 1.35, h);
  s.addShape(pres.shapes.OVAL, { x: x + 0.22, y: y + 0.25, w: 0.26, h: 0.26, fill: { color: c }, line: { color: c }, objectName: "метка" });
  s.addText(h, { x: x + 0.62, y: y + 0.18, w: 3.6, h: 0.4, fontSize: 15, bold: true, color: HEX.ink, margin: 0, valign: "middle", isTextBox: true });
  s.addText(d, { x: x + 0.62, y: y + 0.6, w: 3.6, h: 0.65, fontSize: 13, color: HEX.muted, margin: 0, valign: "top", isTextBox: true });
});
s.addText([T("Дальше: ", { bold: true, color: HEX.ink }), T("1 линия ТПА на 2 недели → шлюз OPC UA / MQTT вместо эмулятора → дообучение ИИ на реальных решениях мастеров", { color: HEX.muted })],
  { x: 0.5, y: 4.4, w: 9, h: 0.55, fontSize: 14, margin: 0, isTextBox: true });
s.addNotes("Запуск — одна команда Docker. Старые данные переносятся загрузкой CSV. Новые: сигналы со станков через шлюз, план — от плановика из 1С, брак — от ОТК, причины — мастер в интерфейсе. Простои по причинам выгружаются в 1С, которую Арида уже внедрила в Радуге. Без интернета всё работает. Предлагаем пилот на одной линии на две недели.");

// ── 9. финал ──
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Пилот" });
logo(s, 0.6, 0.55, 0.5);
s.addText("Мастер понимает, почему не выполнен план — за 2 минуты", { placeholder: "title" });
const crit = [
  ["Боль", "вывод «почему» + причины остановок"],
  ["Работает вживую", "онлайн-демо, эмулятор, медленные циклы"],
  ["Тех. качество", "журнал событий, 56 тестов в CI, Postgres-ready"],
  ["Пилот", "Docker, импорт CSV, обмен с 1С: OData + расширение"],
  ["Удобство", "1 экран, Enter / 1–4, без обучения"],
];
crit.forEach(([h, d], i) => {
  const y = 3.0 + i * 0.36;
  s.addText([T(h + "  ", { bold: true, color: "FFFFFF" }), T(d, { color: "BFBFBF" })], { x: 0.6, y, w: 8.8, h: 0.34, fontSize: 14, margin: 0, isTextBox: true });
});
timeline(s, 0.6, 4.95, 8.8, 0.12, SHIFT_STOPS);
s.addNotes("Итог: мастер за пару минут понимает, почему не выполнен план, и фиксирует причины. Спасибо, готовы ответить на вопросы.");

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("OK", OUT);
})();
