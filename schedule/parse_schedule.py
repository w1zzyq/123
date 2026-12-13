"""Завантажує розклад занять з nvpet.novograd.info і зберігає його у schedule.json.

На сторінці розкладу (WordPress-запис ?p=2288) лежать PDF-файли з таблицею
для всіх груп. Скрипт знаходить усі PDF, розбирає таблиці (по лініях сітки та
шрифтах: предмет звичайним шрифтом, викладач/аудиторія курсивом) і складає
JSON виду:

{
  "updated": "2026-12-13T10:20:00+00:00",
  "source": "http://nvpet.novograd.info/?p=2288",
  "days": [
    {"date": "2026-12-14", "title": "...", "pdf": "...",
     "groups": {"К-146": [{"n": 1, "subject": "...", "details": "..."}]}}
  ]
}

Запуск:  python parse_schedule.py [вихідний_файл.json]
         python parse_schedule.py --pdf file.pdf   (розібрати локальний PDF)
"""

from __future__ import annotations

import collections
import datetime as dt
import html
import io
import json
import re
import sys
import urllib.parse
import urllib.request

import pdfplumber

PAGE_URL = "http://nvpet.novograd.info/?p=2288"
USER_AGENT = "Mozilla/5.0 (schedule-widget)"

GROUP_RE = re.compile(r"^[А-ЯІЇЄҐA-Z]{1,4}-\d{2,3}[а-яa-z]?$")
TEACHER_RE = re.compile(r"\s[А-ЯІЇЄҐ][а-яіїєґ'’]+\s[А-ЯІЇЄҐ]\.\s?[А-ЯІЇЄҐ]\..*$")
MONTHS = {
    "січня": 1, "лютого": 2, "березня": 3, "квітня": 4, "травня": 5,
    "червня": 6, "липня": 7, "серпня": 8, "вересня": 9, "жовтня": 10,
    "листопада": 11, "грудня": 12,
}


# ---------------------------------------------------------------- download

def fetch(url: str) -> bytes:
    # Кирилиця в шляху -> percent-encoding
    parts = urllib.parse.urlsplit(url)
    path = urllib.parse.quote(urllib.parse.unquote(parts.path))
    url = urllib.parse.urlunsplit(parts._replace(path=path))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def find_pdf_links(page_html: str) -> list[str]:
    content = page_html
    start = page_html.find('class="entry-content"')
    if start != -1:
        end = page_html.find("</article", start)
        content = page_html[start:end if end != -1 else None]
    links = []
    for href in re.findall(r'href="([^"]+?\.pdf)"', content, flags=re.I):
        href = html.unescape(href)
        if href not in links:
            links.append(href)
    return links


# ---------------------------------------------------------------- parsing

def _merge(values: list[float], tol: float) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


def _is_italic(w) -> bool:
    return "italic" in w.get("fontname", "").lower()


def _is_bold(w) -> bool:
    return "bold" in w.get("fontname", "").lower()


def _join_lines(lines: list[list[dict]]) -> list[dict]:
    """Склеює слова, розірвані переносом рядка в комірці (Громадянс|ька)."""
    words: list[dict] = []
    for line in lines:
        for i, w in enumerate(line):
            w = dict(w)
            if i == 0 and words:
                prev = words[-1]
                letters = re.sub(r"[^\w]", "", w["text"])
                if (
                    letters
                    and len(letters) <= 3
                    and letters[0].islower()
                    and re.search(r"[а-яіїєґ]$", prev["text"])
                    and len(prev["text"]) >= 4
                    and _is_italic(prev) == _is_italic(w)
                ):
                    prev["text"] += w["text"]
                    continue
            words.append(w)
    return words


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;:)])", r"\1", text)
    text = re.sub(r"([,.])(?=[^\s,.)/])", r"\1 ", text)   # "С.В.,103" -> "С.В., 103"
    text = re.sub(r"(\b[А-ЯІЇЄҐA-Z]\.) (?=[А-ЯІЇЄҐA-Z]\.)", r"\1", text)  # ініціали
    text = re.sub(r"([.,]\s*){2,}", lambda m: m.group(0).strip()[0] + " ", text)
    text = re.sub(r"^[\s.,:;]+|[\s,;:]+$", "", text)
    return text.strip()


def _parse_cell(words: list[dict], row_index: int) -> dict | None:
    if not words:
        return None
    # рядки комірки
    words = sorted(words, key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict]] = []
    for w in words:
        if lines and abs(lines[-1][0]["top"] - w["top"]) < 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    for line in lines:
        line.sort(key=lambda w: w["x0"])
    words = _join_lines(lines)

    # номер пари на початку ("1.", "2", "3 .", "2.Креслення")
    n = row_index
    first = words[0]
    m = re.match(r"^(\d)\s*\.?\s*(.*)$", first["text"])
    if m:
        n = int(m.group(1))
        rest = m.group(2)
        if rest:
            words[0] = dict(first, text=rest)
        else:
            words = words[1:]

    subject, details = [], []
    for w in words:
        if _is_italic(w) or (_is_bold(w) and re.fullmatch(r"[\d/,.\s]+", w["text"])):
            details.append(w["text"])
        elif details and not _is_bold(w):
            # звичайний шрифт після викладача - теж деталі (напр. "І пг.")
            details.append(w["text"])
        else:
            subject.append(w["text"])
    subject_s = _clean(" ".join(subject))
    details_s = _clean(" ".join(details))
    if not subject_s and not details_s:
        return None
    if not subject_s:
        subject_s, details_s = details_s, ""
    # викладач, набраний тим самим шрифтом, що й предмет: "Фіз. культура Онищук М.В."
    m = TEACHER_RE.search(subject_s)
    if m and m.start() > 0:
        details_s = _clean(subject_s[m.start():] + " " + details_s)
        subject_s = subject_s[:m.start()].strip()
    return {"n": n, "subject": subject_s, "details": details_s}


def parse_page(page) -> dict[str, list[dict]]:
    words = page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False)
    rects = list(page.rects) + [
        {"x0": l["x0"], "x1": l["x1"], "top": l["top"], "bottom": l["bottom"],
         "width": abs(l["x1"] - l["x0"]), "height": abs(l["bottom"] - l["top"])}
        for l in page.lines
    ]
    vert = [r for r in rects if r["width"] < 3 and r["height"] > 3]
    horiz = [r for r in rects if r["height"] < 3 and r["width"] > 3]

    headers = [w for w in words if GROUP_RE.match(w["text"])]
    if not headers:
        return {}

    # Рядки заголовків (кілька таблиць на сторінці)
    header_rows: list[list[dict]] = []
    for h in sorted(headers, key=lambda w: w["top"]):
        if header_rows and abs(header_rows[-1][0]["top"] - h["top"]) < 8:
            header_rows[-1].append(h)
        else:
            header_rows.append([h])

    result: dict[str, list[dict]] = {}
    for ti, hrow in enumerate(header_rows):
        top = min(h["top"] for h in hrow)
        limit = header_rows[ti + 1][0]["top"] - 25 if ti + 1 < len(header_rows) else page.height
        hrow.sort(key=lambda w: w["x0"])

        # горизонтальні лінії нижче заголовка; межа рядка - лише лінія,
        # що проходить майже через усю таблицю (короткі лінії ділять комірку на підгрупи)
        hsegs = [r for r in horiz if top - 2 < r["top"] < limit]
        if not hsegs:
            continue
        tx0 = min(r["x0"] for r in hsegs)
        tx1 = max(r["x1"] for r in hsegs)
        ys = []
        for y in _merge([r["top"] for r in hsegs], 4):
            if y <= top + 5:
                continue
            spans = sorted((r["x0"], r["x1"]) for r in hsegs if abs(r["top"] - y) <= 4)
            covered, cur_s, cur_e = 0.0, None, None
            for x0, x1 in spans:
                if cur_e is None or x0 > cur_e + 2:
                    if cur_e is not None:
                        covered += cur_e - cur_s
                    cur_s, cur_e = x0, x1
                else:
                    cur_e = max(cur_e, x1)
            if cur_e is not None:
                covered += cur_e - cur_s
            if covered >= 0.6 * (tx1 - tx0):
                ys.append(y)
        if len(ys) < 2:
            continue
        table_bottom = ys[-1]

        # вертикальні лінії, що перетинають тіло таблиці
        xs = _merge(
            [r["x0"] for r in vert if r["top"] < ys[0] + 10 and r["bottom"] > ys[0] + 10]
            + [r["x0"] for r in vert if r["top"] < ys[1] - 2 and r["bottom"] > ys[0] + 2],
            4,
        )

        def col_bounds(h, i):
            cx = (h["x0"] + h["x1"]) / 2
            lefts = [x for x in xs if x <= cx]
            rights = [x for x in xs if x >= cx]
            left = max(lefts) if lefts else None
            right = min(rights) if rights else None
            # запасний варіант: середина між сусідніми заголовками
            if left is None:
                left = (hrow[i - 1]["x1"] + h["x0"]) / 2 if i > 0 else h["x0"] - 30
            if right is None:
                right = (h["x1"] + hrow[i + 1]["x0"]) / 2 if i + 1 < len(hrow) else h["x1"] + 30
            return left, right

        bounds = [col_bounds(h, i) for i, h in enumerate(hrow)]
        body = [w for w in words if ys[0] - 1 < (w["top"] + w["bottom"]) / 2 < table_bottom + 1
                and not GROUP_RE.match(w["text"])]

        def split_cell(cell, left, right, y0, y1):
            """Ділить комірку короткими горизонтальними лініями (підгрупи)."""
            mid = (left + right) / 2
            cuts = _merge([r["top"] for r in hsegs
                           if r["x0"] - 2 <= mid <= r["x1"] + 2 and y0 + 4 < r["top"] < y1 - 4], 4)
            edges = [y0] + cuts + [y1]
            parts = []
            for a, b in zip(edges, edges[1:]):
                part = [w for w in cell if a <= (w["top"] + w["bottom"]) / 2 < b]
                if part:
                    parts.append(part)
            return parts

        def first_num(part):
            w = min(part, key=lambda w: (round(w["top"]), w["x0"]))
            m = re.match(r"^(\d)(?!\d)", w["text"])
            return int(m.group(1)) if m else None

        prev_n = 0
        for ri in range(len(ys) - 1):
            y0, y1 = ys[ri], ys[ri + 1]
            if y1 - y0 < 8:
                continue
            cells = [
                split_cell([w for w in body if left - 1 <= w["x0"] < right - 1
                            and y0 <= (w["top"] + w["bottom"]) / 2 < y1], left, right, y0, y1)
                for left, right in bounds
            ]
            # номер пари для рядка: найчастіший номер серед комірок цього рядка
            nums = collections.Counter(
                n for parts in cells for part in parts[:1] for n in [first_num(part)] if n
            )
            row_n = nums.most_common(1)[0][0] if nums else prev_n + 1
            prev_n = row_n
            for h, parts in zip(hrow, cells):
                for part in parts:
                    lesson = _parse_cell(part, row_n)
                    if lesson:
                        result.setdefault(h["text"], []).append(lesson)
            for h in hrow:
                result.setdefault(h["text"], [])
    return result


def parse_date(text: str, fallback_name: str) -> str | None:
    m = re.search(r"(\d{1,2})\s+([а-яіїєґ]+)\s+(\d{4})", text.lower())
    if m and m.group(2) in MONTHS:
        try:
            return dt.date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))).isoformat()
        except ValueError:
            pass
    m = re.search(r"(\d{1,2})[.\-_](\d{1,2})[.\-_](\d{2,4})", fallback_name)
    if m:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            return dt.date(y, int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    return None


def parse_pdf(data: bytes, name: str = "") -> dict:
    groups: dict[str, list[dict]] = {}
    title = ""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        first_text = (pdf.pages[0].extract_text() or "") if pdf.pages else ""
        for line in first_text.splitlines():
            if "РОЗКЛАД" in line.upper():
                title = re.sub(r"\s+", " ", line).strip()
                break
        for page in pdf.pages:
            for g, lessons in parse_page(page).items():
                groups.setdefault(g, []).extend(lessons)
    for lessons in groups.values():
        lessons.sort(key=lambda l: l["n"])
    return {
        "date": parse_date(title or first_text, urllib.parse.unquote(name)),
        "title": title,
        "groups": groups,
    }


def build(page_url: str = PAGE_URL) -> dict:
    page_html = fetch(page_url).decode("utf-8", errors="replace")
    days = []
    for link in find_pdf_links(page_html):
        try:
            day = parse_pdf(fetch(link), link.rsplit("/", 1)[-1])
        except Exception as exc:  # один битий PDF не має ламати решту
            print(f"!! {link}: {exc}", file=sys.stderr)
            day = {"date": parse_date("", urllib.parse.unquote(link)), "title": "", "groups": {}}
        day["pdf"] = link
        days.append(day)
        print(f"{day['date']}  {len(day['groups'])} груп  {link}", file=sys.stderr)
    days.sort(key=lambda d: d["date"] or "")
    return {
        "updated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source": page_url,
        "days": days,
    }


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "--pdf":
        with open(argv[1], "rb") as f:
            print(json.dumps(parse_pdf(f.read(), argv[1]), ensure_ascii=False, indent=1))
        return 0
    out = argv[0] if argv else "schedule.json"
    data = build()
    if not data["days"]:
        print("На сторінці не знайдено жодного PDF", file=sys.stderr)
        return 1
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
