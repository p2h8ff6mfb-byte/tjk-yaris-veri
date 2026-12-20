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
    if path in SKIP_PATHS or path.startswith(("/cerez", "/aydinlatma")):
        return False
    if path in {"/", "/at-yarisi-sonuclari"}:
        return True
    return bool(url_date(url) or "sonuc" in path or _PAGINATION.search(url))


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
            "tables": tables, "links": links,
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


def crawl(export_path: str, max_pages: int = 40, delay: float = 3.0, timeout: int = 20) -> dict:
    session = requests.Session()
    today = istanbul_today()
    state = load_archive_state(export_path)
    queue = [BASE + s for s in SEEDS]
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
    return report
