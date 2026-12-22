"""Archive of yaristayiz.com race-day pages (independent third-party site, NOT official TJK).

The site shows the full program without a login: race header, draw (kulvar) in
parentheses after the horse number, name, age/sex/colour, sire/dam, jockey, weight,
owner, trainer, handicap rating, KGS, and later the results. The exact page layout
was only seen through a text summary, so this module is deliberately generic:
every fetched page is stored with its full visible text, all tables (header-keyed rows)
and the internal links found, and the crawler discovers race-day pages from the front
page and the results index by following links. Nothing is guessed or normalised.
Past pages are archived once; today's and future pages are refreshed on every run.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

BASE = "https://yaristayiz.com"
USER_AGENT = "TJKHistoricalResearch/0.8 (+https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"
SEEDS = ["/", "/at-yarisi-sonuclari"]
SKIP_PATHS = ("/hakkimizda", "/kunye", "/aydinlatma-metni", "/cerez-aydinlatma-metni",
              "/ilgili-kisi-basvuru-formu", "/arama")
_ISO = re.compile(r"(20\d\d)-(\d\d)-(\d\d)")
_TR = re.compile(r"(\d{1,2})[-./](\d{1,2})[-./](20\d\d)")
_PAGINATION = re.compile(r"(?:[?&](?:page|sayfa|p)=\d+|/(?:page|sayfa)/\d+)", re.IGNORECASE)


def istanbul_today() -> str:
    return datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%Y-%m-%d")


def url_date(url: str) -> str | None:
    path = urlsplit(url).path + "?" + urlsplit(url).query
    m = re.search(r"[?&]tarih=(20\d\d)-(\d\d)-(\d\d)", path)
    if m:
        return "-".join(m.groups())
    m = _ISO.search(path)
    if m:
        return "-".join(m.groups())
    m = _TR.search(path)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


def is_candidate_url(url: str) -> bool:
    parts = urlsplit(url)
    if parts.netloc not in {"yaristayiz.com", "www.yaristayiz.com"}:
        return False
    path = parts.path.rstrip("/") or "/"
    if "kosu=" in parts.query:           # the day page already contains every race table
        return False
    if path in SKIP_PATHS or path.startswith(("/cerez", "/aydinlatma")):
        return False
    if path in {"/", "/at-yarisi-sonuclari"}:
        return True
    return bool(url_date(url) or "sonuc" in path or "yer=" in parts.query or _PAGINATION.search(url))


_AGE = re.compile(r"\s(\d{1,2}y\s[a-zA-Z]\s[a-zA-Z])\b")
_JOCKEY = re.compile(r"([A-ZÇĞİÖŞÜ][A-ZÇĞİÖŞÜ]*\.(?:[A-ZÇĞİÖŞÜ]+\.)?[A-ZÇĞİÖŞÜ]+)\s+([\d.,]+)\s*Kg")
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def _num(text, label=None):
    if text is None:
        return None
    m = _NUM.search(text.split(label, 1)[1] if label and label in text else text)
    return float(m.group(0).replace(",", ".")) if m else None


def parse_runner_row(row: dict) -> dict:
    """Split one program or result row into fields. The original strings stay in `raw`."""
    out = {"raw": row}
    first = row.get("No ST") or row.get("No & At İsmi") or ""
    m = re.match(r"^\s*(\d+)\s*\(\s*(\d+)\s*\)", first)           # program: "1 ( 2 )" = no, kulvar
    if m:
        out["no"], out["kulvar"] = int(m.group(1)), int(m.group(2))
    m = re.match(r"^\s*\(\s*(\d+)\s*\)", first)                      # result: "( 2 ) NAME ..."
    if m:
        out["no"] = int(m.group(1))
    name_text = row.get("At İsmi") or re.sub(r"^\s*\(\s*\d+\s*\)\s*", "", row.get("No & At İsmi") or "")
    am = _AGE.search(" " + name_text)
    if am:
        out["name"] = name_text[:am.start() - 1 if am.start() else 0].strip()
        out["age_sex_color"] = am.group(1)
        out["after_age_text"] = name_text[am.end() - 1:].strip()   # equipment, sire / dam, jockey: left unsplit
    else:
        out["name"] = name_text.strip()
    if "ST" in row and "kulvar" not in out:
        out["kulvar"] = int(_num(row["ST"])) if _num(row["ST"]) is not None else None
    jm = _JOCKEY.search(row.get("Jokey") or "")
    if jm:
        out["jockey"], out["weight_kg"] = jm.group(1), float(jm.group(2).replace(",", "."))
        out["apprentice"] = "(AP)" in (row.get("Jokey") or "")
    if row.get("Sahip / Antrenör"):
        parts = [p.strip() for p in row["Sahip / Antrenör"].split(" / ")]
        out["owner"], out["trainer"] = parts[0], (parts[1] if len(parts) > 1 else None)
    hnd = row.get("Hnd") or row.get("Hnd.")
    if hnd:
        out["handicap"] = _num(hnd)
    for key, col, label in [("kgs", "KGS", "KGS"), ("ganyan", "Ganyan", "Ganyan")]:
        if row.get(col):
            out[key] = _num(row[col], label)
    if row.get("AGF"):
        am2 = re.search(r"%\s*([\d.,]+)\s*\(\s*(\d+)\s*\)", row["AGF"])
        if am2:
            out["agf_pct"], out["agf_rank"] = float(am2.group(1).replace(",", ".")), int(am2.group(2))
    if row.get("Sıra"):
        out["finish"] = int(_num(row["Sıra"])) if _num(row["Sıra"]) is not None else None
    if row.get("Derece"):
        out["finish_time"] = row["Derece"].replace("Derece", "").strip()
    if row.get("Fark"):
        out["margin"] = row["Fark"].replace("Fark", "").strip()
    return out


def runner_rows(tables: list[dict]) -> list[dict]:
    rows = []
    for idx, table in enumerate(tables, start=1):
        heads = " ".join(table["headers"])
        if "At İsmi" not in heads:
            continue
        for row in table["rows"]:
            parsed = parse_runner_row(row)
            parsed["race_index"] = idx          # position of the race table on the page, not a verified race number
            rows.append(parsed)
    return rows


def extract_page(html: str, source_url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    tables = []
    for table in soup.find_all("table"):
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in table.find_all("tr")]
        rows = [r for r in rows if r]
        if len(rows) < 2:
            continue
        heads = rows[0]
        tables.append({"headers": heads, "rows": [
            {heads[i] if i < len(heads) else f"column_{i + 1}": v for i, v in enumerate(r)} for r in rows[1:]]})
    links = sorted({urljoin(BASE, a["href"]).split("#")[0] for a in soup.find_all("a", href=True)
                    if is_candidate_url(urljoin(BASE, a["href"]).split("#")[0])})
    return {"source": "yaristayiz_page", "source_url": source_url, "page_date": url_date(source_url),
            "title": soup.title.get_text(" ", strip=True) if soup.title else None,
            "tables": tables, "links": links, "runner_rows": runner_rows(tables),
            "visible_text": soup.get_text("\n", strip=True)}


def content_hash(rec: dict) -> str:
    payload = json.dumps([rec["visible_text"], rec["tables"]], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_archive_state(export_path: str) -> dict:
    """url -> (set of content hashes, latest capture date)."""
    state = {}
    path = Path(export_path)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            hashes, last = state.get(item.get("source_url"), (set(), ""))
            hashes.add(item.get("content_hash"))
            state[item.get("source_url")] = (hashes, max(last, (item.get("captured_at") or "")[:10]))
    return state


def should_fetch(url: str, state: dict, today: str) -> bool:
    day = url_date(url)
    if url not in state:
        return True
    if day is None:
        return True                      # front page / index pages are refreshed every run
    return day >= today or state[url][1] <= day   # not yet archived after its race day


VENUE_SLUGS = ["istanbul", "ankara", "izmir", "bursa", "adana", "antalya", "kocaeli",
               "sanliurfa", "diyarbakir", "elazig"]


def backfill_urls(today: str, days: int) -> list[str]:
    """Result day pages for the last `days` days (venues without racing return no race tables)."""
    from datetime import date, timedelta
    end = date.fromisoformat(today)
    return [f"{BASE}/at-yarisi-sonuclari?tarih={(end - timedelta(days=n)).isoformat()}&yer={slug}"
            for n in range(1, days + 1) for slug in VENUE_SLUGS]


def crawl(export_path: str, max_pages: int = 40, delay: float = 3.0, timeout: int = 20,
          backfill_days: int = 0) -> dict:
    session = requests.Session()
    today = istanbul_today()
    state = load_archive_state(export_path)
    empty_path = Path(export_path).with_name("yaristayiz-bos.json")   # past days without racing at that venue
    empty = set(json.loads(empty_path.read_text(encoding="utf-8"))) if empty_path.exists() else set()
    for url in empty:
        state.setdefault(url, ({"empty"}, today))
    # The evening run also stores today's results; the same pages are read once more tomorrow, when they are complete.
    tonight = [f"{BASE}/at-yarisi-sonuclari?tarih={today}&yer={slug}" for slug in VENUE_SLUGS] if backfill_days else []
    queue = [BASE + s for s in SEEDS] + tonight + backfill_urls(today, backfill_days)
    queued = set(queue)
    report = {"today": today, "fetched": 0, "records_added": 0, "pages_with_tables": 0,
              "links_discovered": 0, "backlog_left": 0, "errors": [], "sample_links": []}
    new_records = []
    while queue and report["fetched"] < max_pages:
        url = queue.pop(0)
        if not should_fetch(url, state, today):
            continue
        try:
            response = session.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            rec = extract_page(response.text, url)
        except requests.RequestException as exc:
            report["errors"].append({"url": url, "error": str(exc)})
            time.sleep(delay)
            continue
        time.sleep(delay)
        report["fetched"] += 1
        report["pages_with_tables"] += bool(rec["tables"])
        if not rec["tables"] and url_date(url):     # venue had no racing that day: remember, do not refetch
            state[url] = ({"empty"}, today)
            if url_date(url) < today:
                empty.add(url)
            continue
        rec["captured_at"] = datetime.now(ZoneInfo("Europe/Istanbul")).isoformat(timespec="seconds")
        rec["content_hash"] = content_hash(rec)
        known = state.get(url, (set(), ""))[0]
        if rec["content_hash"] not in known:
            new_records.append(rec)
            state[url] = (known | {rec["content_hash"]}, today)
        for link in rec["links"]:
            if link not in queued:
                queued.add(link)
                queue.append(link)
                report["links_discovered"] += 1
    report["backlog_left"] = sum(1 for u in queue if should_fetch(u, state, today))
    report["sample_links"] = [u for u in list(queued)[:25]]
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        for rec in new_records:
            stream.write(json.dumps(rec, ensure_ascii=False) + "\n")
    report["records_added"] = len(new_records)
    empty_path.write_text(json.dumps(sorted(empty), indent=0), encoding="utf-8")
    return report
