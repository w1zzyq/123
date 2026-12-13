// Віджет «Розклад занять» для iPhone (додаток Scriptable).
// Дані: http://nvpet.novograd.info/?p=2288 → GitHub Actions → schedule.json
//
// Налаштування: довге натискання на віджет → «Редагувати віджет» →
//   Script: цей скрипт, Parameter: ваша група (наприклад  К-146).
// Або впишіть групу нижче у GROUP.

const GROUP = ""; // напр. "К-146"; якщо порожньо — береться з Parameter віджета
const DATA_URL = "https://raw.githubusercontent.com/w1zzyq/123/schedule-data/schedule.json";
const SWITCH_HOUR = 15; // після цієї години показувати розклад на наступний день

const WEEKDAYS = ["Неділя", "Понеділок", "Вівторок", "Середа", "Четвер", "П'ятниця", "Субота"];
const WEEKDAYS_SHORT = ["Нд", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];

const C = {
  bg: Color.dynamic(new Color("#ffffff"), new Color("#1c1c1e")),
  text: Color.dynamic(new Color("#111111"), new Color("#f2f2f7")),
  dim: Color.dynamic(new Color("#6e6e73"), new Color("#98989f")),
  accent: Color.dynamic(new Color("#0a66c2"), new Color("#4da3ff")),
  badge: Color.dynamic(new Color("#e8f1fb"), new Color("#1f3550")),
};

// ---------------------------------------------------------------- дані

function normGroup(s) {
  // латиниця, схожа на кирилицю → кирилиця; різні тире → "-"
  const map = { A: "А", B: "В", C: "С", E: "Е", H: "Н", I: "І", K: "К", M: "М", O: "О", P: "Р", T: "Т", X: "Х" };
  return (s || "")
    .toUpperCase()
    .replace(/[ABCEHIKMOPTX]/g, (ch) => map[ch])
    .replace(/[‐-―− ]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .replace(/(\D)(\d)/, (m, a, b) => (a === "-" ? m : a + "-" + b));
}

async function loadData() {
  const fm = FileManager.local();
  const cache = fm.joinPath(fm.documentsDirectory(), "rozklad-cache.json");
  try {
    const req = new Request(DATA_URL + "?t=" + Date.now());
    req.timeoutInterval = 15;
    const data = await req.loadJSON();
    if (!data || !data.days) throw new Error("bad data");
    fm.writeString(cache, JSON.stringify(data));
    return { data, offline: false };
  } catch (e) {
    if (fm.fileExists(cache)) {
      return { data: JSON.parse(fm.readString(cache)), offline: true };
    }
    throw e;
  }
}

function isoDate(d) {
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function pickDay(days) {
  const dated = days.filter((d) => d.date).sort((a, b) => (a.date < b.date ? -1 : 1));
  if (!dated.length) return days[days.length - 1];
  const now = new Date();
  const today = isoDate(now);
  const after = now.getHours() >= SWITCH_HOUR;
  return (
    dated.find((d) => (after ? d.date > today : d.date >= today)) ||
    dated.find((d) => d.date >= today) ||
    dated[dated.length - 1]
  );
}

function dayLabel(dateStr, short) {
  if (!dateStr) return "";
  const [y, m, d] = dateStr.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const diff = Math.round((date - today) / 86400000);
  const dm = `${String(d).padStart(2, "0")}.${String(m).padStart(2, "0")}`;
  const wd = (short ? WEEKDAYS_SHORT : WEEKDAYS)[date.getDay()];
  if (diff === 0) return `Сьогодні, ${dm}`;
  if (diff === 1) return `Завтра, ${short ? wd + " " : ""}${dm}`;
  return `${wd}, ${dm}`;
}

// ---------------------------------------------------------------- віджет

function addText(stack, text, size, color, opts = {}) {
  const t = stack.addText(text);
  t.font = opts.bold ? Font.boldSystemFont(size) : Font.systemFont(size);
  t.textColor = color;
  t.lineLimit = opts.lines || 1;
  if (opts.min) t.minimumScaleFactor = opts.min;
  return t;
}

function buildWidget(group, data, offline, family) {
  const w = new ListWidget();
  w.backgroundColor = C.bg;
  w.setPadding(12, 14, 12, 14);
  w.refreshAfterDate = new Date(Date.now() + 30 * 60 * 1000);
  w.url = data.source;

  const small = family === "small";
  const large = family === "large" || family === "extraLarge";
  const day = pickDay(data.days || []);

  // заголовок
  const head = w.addStack();
  head.centerAlignContent();
  addText(head, group, small ? 13 : 15, C.accent, { bold: true });
  head.addSpacer(6);
  addText(head, day ? dayLabel(day.date, small) : "", small ? 11 : 13, C.dim, { min: 0.7 });
  head.addSpacer();
  w.addSpacer(small ? 4 : 6);

  if (!day) {
    addText(w, "Розкладу поки немає", 13, C.dim, { lines: 2 });
    w.addSpacer();
    return w;
  }
  if (day.pdf) w.url = day.pdf; // натискання відкриває PDF розкладу

  const groups = day.groups || {};
  let lessons = groups[group];
  if (!lessons) {
    // запасний варіант: шукаємо за номером групи (напр. "142")
    const num = (group.match(/\d+$/) || [""])[0];
    const same = Object.keys(groups).filter((g) => num && g.endsWith("-" + num));
    if (same.length === 1) lessons = groups[same[0]];
  }
  if (!lessons || !lessons.length) {
    const noGroups = !day.groups || !Object.keys(day.groups).length;
    const msg = noGroups
      ? "Не вдалося прочитати PDF — натисніть, щоб відкрити"
      : lessons
      ? "Пар немає 🎉"
      : `Групу ${group} не знайдено в розкладі`;
    addText(w, msg, 13, C.dim, { lines: 3 });
    w.addSpacer();
  } else {
    const maxRows = small ? 4 : large ? 9 : 4;
    const showDetails = !small;
    lessons.slice(0, maxRows).forEach((l, i) => {
      if (i) w.addSpacer(small ? 3 : large ? 6 : 4);
      const row = w.addStack();
      row.topAlignContent();
      const badge = row.addStack();
      badge.size = new Size(small ? 16 : 20, small ? 16 : 20);
      badge.cornerRadius = small ? 8 : 10;
      badge.backgroundColor = C.badge;
      badge.centerAlignContent();
      addText(badge, String(l.n), small ? 10 : 12, C.accent, { bold: true });
      row.addSpacer(6);
      const col = row.addStack();
      col.layoutVertically();
      addText(col, l.subject, small ? 12 : 14, C.text, { bold: true, min: 0.75 });
      if (showDetails && l.details) addText(col, l.details, 11, C.dim, { min: 0.8 });
    });
    if (lessons.length > maxRows) {
      w.addSpacer(3);
      addText(w, `ще ${lessons.length - maxRows}…`, 10, C.dim);
    }
    w.addSpacer();
  }

  if (!small) {
    const upd = new Date(data.updated);
    const foot = w.addStack();
    foot.addSpacer();
    const f = addText(
      foot,
      (offline ? "офлайн · " : "") + "оновлено " + upd.toLocaleString("uk-UA", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }),
      9,
      C.dim
    );
    f.rightAlignText();
  }
  return w;
}

function errorWidget(text) {
  const w = new ListWidget();
  w.backgroundColor = C.bg;
  addText(w, "Розклад", 15, C.accent, { bold: true });
  w.addSpacer(6);
  addText(w, text, 12, C.dim, { lines: 4 });
  w.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);
  return w;
}

// ---------------------------------------------------------------- запуск

async function askGroup(data) {
  const all = new Set();
  (data.days || []).forEach((d) => Object.keys(d.groups || {}).forEach((g) => all.add(g)));
  const groups = [...all].sort((a, b) => a.localeCompare(b, "uk"));
  const a = new Alert();
  a.title = "Оберіть групу";
  a.message = "Щоб віджет завжди показував цю групу, вкажіть її у полі Parameter віджета.";
  groups.forEach((g) => a.addAction(g));
  a.addCancelAction("Скасувати");
  const i = await a.presentSheet();
  return i < 0 ? null : groups[i];
}

let widget;
try {
  const { data, offline } = await loadData();
  let group = normGroup(args.widgetParameter || GROUP);
  if (!group && !config.runsInWidget) group = await askGroup(data);
  if (!group) {
    widget = errorWidget("Вкажіть групу: довге натискання → «Редагувати віджет» → Parameter, напр. К-146");
  } else {
    widget = buildWidget(group, data, offline, config.widgetFamily || "medium");
  }
} catch (e) {
  widget = errorWidget("Не вдалося завантажити розклад. Перевірте інтернет.\n" + e);
}

if (config.runsInWidget) {
  Script.setWidget(widget);
} else {
  await widget.presentLarge();
}
Script.complete();
