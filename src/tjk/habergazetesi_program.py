"""Daily race-program articles from habergazetesi.com.tr (independent news site, NOT official TJK).

The site publishes next-day programs (for example the 18 December Antalya program
appeared on 17 December 10:40) with a table per race: No, At, Jokey, Kilo, Kulvar.
Kulvar (start gate) is the field our models need most and the TJK feeds publish late.
Columns are kept under the header names found in the table; nothing is guessed.
The full visible article text is stored with every record.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

BASE = "https://www.habergazetesi.com.tr"
USER_AGENT = "TJKHistoricalResearch/0.7 (+https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"
MONTHS = {"ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "mayis": 5,
          "haziran": 6, "temmuz": 7, "ağustos": 8, "agustos": 8, "eylül": 9, "eylul": 9,
          "ekim": 10, "kasım": 11, "kasim": 11, "aralık": 12, "aralik": 12}
VENUES = ["istanbul", "ankara", "izmir", "bursa", "adana", "antalya", "kocaeli",
          "sanliurfa", "diyarbakir", "elazig"]
_RACE_HEAD = re.compile(r"^\s*(\d{1,2})\.\s*Koşu\b(.*)$", re.IGNORECASE)
_META = re.compile(r"(\d{1,2})[.:](\d{2})")
_EKURI = re.compile(r"(\d+)\s+numaral[ıi]\s+([^,.]+?)\s+ile\s+(\d+)\s+numaral[ıi]\s+([^,.]+?)\s+ek[uü]ri", re.IGNORECASE)
_DIST = re.compile(r"(\d{3,4})\s*m\b", re.IGNORECASE)


def parse_program_article(html: str, source_url: str) -> dict:
    if not source_url.startswith(BASE + "/"):
        raise ValueError("Only habergazetesi.com.tr article URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else None)
    published = None
    meta = soup.find("meta", attrs={"property": "article:published_time"}) or \
        soup.find("meta", attrs={"itemprop": "datePublished"})
    if meta and meta.get("content"):
        published = meta["content"]
    slug = source_url.rstrip("/").rsplit("/", 1)[-1].casefold()
    venue = next((v for v in VENUES if v in slug.replace("ı", "i").replace("ş", "s")), None)
    race_date = None
    m = re.search(r"(\d{1,2})[- ]([a-zçğıöşü]+)", (title or "").casefold() + " " + slug)
    year = (published or datetime.now(ZoneInfo("Europe/Istanbul")).isoformat())[:4]
    for day, mon in re.findall(r"(\d{1,2})[- ]([a-zçğıöşü]+)", (title or "").casefold() + " " + slug):
        if mon in MONTHS:
            race_date = f"{year}-{MONTHS[mon]:02d}-{int(day):02d}"
            break
    races, current = [], None
    body = soup.find("article") or soup
    for el in body.descendants:
        if not getattr(el, "name", None):
            continue
        if el.name in {"h2", "h3", "h4", "p", "strong", "b", "div"} and el.find(["table", "h2", "h3", "h4"]) is None:
            text = el.get_text(" ", strip=True)
            head = _RACE_HEAD.match(text)
            if head and len(text) < 240:
                number = int(head.group(1))
                rest = text[head.end(1):]
                dist = _DIST.search(rest)
                tm = _META.search(rest)
                existing = next((r for r in races if r["race_number"] == number), None)
                if existing is not None:      # the same race is often headed twice (summary + section)
                    current = existing
                    current["time"] = current["time"] or (f"{int(tm.group(1)):02d}:{tm.group(2)}" if tm else None)
                    current["distance_m"] = current["distance_m"] or (int(dist.group(1)) if dist else None)
                else:
                    current = {"race_number": number, "header_text": text,
                               "time": f"{int(tm.group(1)):02d}:{tm.group(2)}" if tm else None,
                               "distance_m": int(dist.group(1)) if dist else None, "entries": [], "ekuri": []}
                    races.append(current)
            elif current is not None and el.name == "p":
                for a_no, a_name, b_no, b_name in _EKURI.findall(text):
                    pair = [{"no": int(a_no), "name": a_name.strip()}, {"no": int(b_no), "name": b_name.strip()}]
                    if pair not in current["ekuri"]:
                        current["ekuri"].append(pair)
        elif el.name == "table" and current is not None and not current["entries"]:
            rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in el.find_all("tr")]
            rows = [r for r in rows if r]
            if len(rows) >= 2 and rows[0][0].casefold() == "no" and any(h.casefold().startswith("at") for h in rows[0]):
                heads = rows[0]
                for r in rows[1:]:
                    if len(r) < 2 or not r[0].strip().isdigit():
                        continue
                    current["entries"].append({heads[i] if i < len(heads) else f"column_{i + 1}": v
                                               for i, v in enumerate(r)})
    return {"source": "habergazetesi_program_article", "source_url": source_url, "title": title,
            "published": published, "venue_slug": venue, "race_date": race_date, "races": races,
            "visible_text": soup.get_text("\n", strip=True),
            "parse_status": "tables_parsed" if any(r["entries"] for r in races) else "text_only"}


def content_hash(rec: dict) -> str:
    return hashlib.sha256(json.dumps(rec.get("races", []), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def append_programs(records: list[dict], export_path: str) -> int:
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
                seen.add((item.get("source_url"), item.get("content_hash")))
            except json.JSONDecodeError:
                continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for rec in records:
            rec["content_hash"] = content_hash(rec)
            rec["captured_at"] = datetime.now(ZoneInfo("Europe/Istanbul")).isoformat(timespec="seconds")
            key = (rec["source_url"], rec["content_hash"])
            if key in seen:
                continue
            stream.write(json.dumps(rec, ensure_ascii=False) + "\n")
            seen.add(key)
            added += 1
    return added


def discover_program_urls(session=None, pages: int = 2, timeout: int = 20) -> list[str]:
    """Program articles linked from the /at-yarisi category (results articles are skipped)."""
    client = session or requests.Session()
    found = []
    for page in range(1, pages + 1):
        url = BASE + "/at-yarisi" + (f"?page={page}" if page > 1 else "")
        response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
        if response.status_code == 404:
            break
        response.raise_for_status()
        for a in BeautifulSoup(response.text, "html.parser").find_all("a", href=True):
            link = urljoin(BASE, a["href"]).split("#")[0].rstrip("/")
            slug = link.rsplit("/", 1)[-1]
            if link.startswith(BASE + "/") and "at-yarisi-programi" in slug and "sonuc" not in slug and link not in found:
                found.append(link)
    return found


def capture_programs(export_path: str, max_articles: int = 12, delay: float = 3.0, timeout: int = 20) -> dict:
    session = requests.Session()
    report = {"urls_found": 0, "articles_parsed": 0, "records_added": 0, "text_only": 0, "errors": []}
    records = []
    try:
        urls = discover_program_urls(session, timeout=timeout)
    except requests.RequestException as exc:
        report["errors"].append({"step": "discover", "error": str(exc)})
        urls = []
    report["urls_found"] = len(urls)
    for url in urls[:max_articles]:
        try:
            response = session.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            rec = parse_program_article(response.text, url)
        except (requests.RequestException, ValueError) as exc:
            report["errors"].append({"url": url, "error": str(exc)})
            continue
        finally:
            time.sleep(delay)
        records.append(rec)
        report["articles_parsed"] += 1
        report["text_only"] += rec["parse_status"] == "text_only"
    report["records_added"] = append_programs(records, export_path)
    return report
