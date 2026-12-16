"""Polite TJK HTML collector with raw archival and table-to-record extraction."""
from __future__ import annotations
import hashlib
import json
import time
from datetime import date
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .sources import SOURCES, source_url
from .pagination import discover_page_action, describe_controls

USER_AGENT = "Mozilla/5.0 (compatible; TJKHistoricalResearch/0.2; +https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"

class TJKCollector:
    def __init__(self, base_url: str, timeout: int = 45, delay_seconds: float = 10.0, retry_rate_limits: bool = True):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.delay_seconds = max(1.5, delay_seconds)
        self.retry_rate_limits = retry_rate_limits
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/json",
            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.7",
        })
        self._last_request = 0.0

    def _request(self, method: str, url: str, **kwargs):
        """Retry transient failures and honor explicit TJK rate-limit cool-downs."""
        for attempt in range(4):
            wait = self.delay_seconds - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            self._last_request = time.monotonic()
            if response.status_code == 429:
                if not self.retry_rate_limits:
                    response.raise_for_status()
                if attempt == 3:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After")
                try:
                    pause = max(60.0, float(retry_after)) if retry_after else 90.0 * (attempt + 1)
                except ValueError:
                    pause = 90.0 * (attempt + 1)
                time.sleep(min(600.0, pause))
                continue
            if response.status_code in {500, 502, 503, 504}:
                if attempt == 3:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After")
                try:
                    pause = float(retry_after) if retry_after else min(120.0, 10.0 * (2 ** attempt))
                except ValueError:
                    pause = min(120.0, 10.0 * (2 ** attempt))
                time.sleep(max(self.delay_seconds, pause))
                continue
            response.raise_for_status()
            return response
        raise RuntimeError("TJK request retry loop exhausted")


    def probe_data_rows(self, source: Source, page_html: str | None = None,
                        page_url: str | None = None) -> dict[str, Any]:
        """Submit the exact DataRows form discovered in the source page HTML."""
        if page_html is None or page_url is None:
            page_url = source_url(self.base_url, source)
            page = self.fetch(page_url)
            page_html = page["html"]
            page_url = page["url"]
        action = discover_page_action(page_html, page_url)
        if action is None:
            return {"source": source.key, "action_found": False,
                    "reason": "No explicit next-page form or link in the fetched HTML"}
        page = self.fetch_action(action)
        return {
            "source": source.key, "action_found": True,
            "method": action.method, "action_url": action.url,
            "submitted_fields": action.data, "status_code": page["status"],
            "content_type": page["content_type"], "table_count": page["table_count"],
            "record_count": len(self.table_records(page)),
            "next_action": str(discover_page_action(page["html"], page["url"])),
            "response_preview": page["html"][:1200],
        }

    def fetch(self, url: str) -> dict[str, Any]:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {"www.tjk.org", "tjk.org"}:
            raise ValueError(f"Refusing non-TJK or non-HTTPS URL: {url}")
        response = self._request("GET", url)
        body = response.text
        soup = BeautifulSoup(body, "html.parser")
        tables = []
        for table in soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["th", "td"])]
                if cells:
                    rows.append(cells)
            if rows:
                tables.append(rows)
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])]
        return {
            "url": url,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "status": response.status_code,
            "content_type": response.headers.get("content-type", ""),
            "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "title": soup.title.get_text(" ", strip=True) if soup.title else "",
            "headings": headings,
            "table_count": len(tables),
            "tables": tables,
            "html": body,
        }

    @staticmethod
    def table_records(page: dict[str, Any]) -> list[dict[str, str]]:
        """Convert HTML tables with a header row into dictionaries; retain source labels."""
        records = []
        for table_index, table in enumerate(page.get("tables", [])):
            if len(table) < 2:
                continue
            headers = [h.strip() for h in table[0]]
            if not any(headers):
                continue
            for row in table[1:]:
                if len(row) != len(headers):
                    continue
                record = {headers[i]: row[i].strip() for i in range(len(headers))}
                record["_table_index"] = str(table_index)
                records.append(record)
        return records

    def audit(self) -> list[dict[str, Any]]:
        report = []
        for source in SOURCES:
            url = source_url(self.base_url, source)
            try:
                page = self.fetch(url)
                searchable = " ".join([page["title"], *page["headings"]]) + " " + json.dumps(page["tables"], ensure_ascii=False)[:200000]
                report.append({
                    "source": source.key, "url": url, "ok": True,
                    "status": page["status"], "title": page["title"],
                    "table_count": page["table_count"],
                    "record_count": len(self.table_records(page)),
                    "sha256": page["sha256"],
                    "expected_labels_found": [x for x in source.expected_sections if x.casefold() in searchable.casefold()],
                    "html": page["html"], "content_type": page["content_type"],
                })
            except Exception as exc:
                report.append({"source": source.key, "url": url, "ok": False, "error": str(exc)})
        return report


    def fetch_action(self, action) -> dict[str, Any]:
        """Submit a page action discovered from TJK's own HTML; never invent parameters."""
        parsed = urlparse(action.url)
        if parsed.scheme != "https" or parsed.hostname not in {"www.tjk.org", "tjk.org"}:
            raise ValueError(f"Refusing non-TJK or non-HTTPS action: {action.url}")
        action_path = parsed.path
        page_path = action_path.replace("/Query/DataRows/", "/Query/Page/")
        if page_path == action_path:
            page_path = action_path
        headers = {
            "Referer": self.base_url + page_path,
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "text/html, application/json, */*",
        }
        # The browser pager advances the hidden PageNumber before AJAX.
        data = dict(action.data)
        if "PageNumber" in data:
            try:
                data["PageNumber"] = str(int(data["PageNumber"]) + 1)
            except (TypeError, ValueError):
                raise ValueError("TJK pagination supplied a non-numeric PageNumber")
        if action.method == "POST":
            response = self._request("POST", action.url, data=data, headers=headers)
        elif action.method == "GET":
            response = self._request("GET", action.url, params=data, headers=headers)
        else:
            raise ValueError(f"Unsupported form method: {action.method}")
        body = response.text
        soup = BeautifulSoup(body, "html.parser")
        tables = []
        for table in soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = [c.get_text(" ", strip=True).replace("\xa0", " ") for c in tr.find_all(["th", "td"])]
                if cells:
                    rows.append(cells)
            if rows:
                tables.append(rows)
        headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])]
        return {"url": response.url, "fetched_at": datetime.now(timezone.utc).isoformat(),
                "status": response.status_code, "content_type": response.headers.get("content-type", ""),
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                "title": soup.title.get_text(" ", strip=True) if soup.title else "",
                "headings": headings, "table_count": len(tables), "tables": tables, "html": body}

    def crawl_source(self, source_key: str, max_pages: int = 100,
                     start_url: str | None = None, start_page: int = 1) -> list[dict[str, Any]]:
        """Collect consecutive pages using only pagination actions exposed by TJK HTML."""
        if max_pages < 1:
            raise ValueError("max_pages must be at least 1")
        if start_page < 1:
            raise ValueError("start_page must be at least 1")
        source = next((item for item in SOURCES if item.key == source_key), None)
        if source is None:
            raise ValueError(f"Unknown source: {source_key}")
        initial_url = start_url or source_url(self.base_url, source)
        parsed = urlparse(initial_url)
        if parsed.scheme != "https" or parsed.hostname not in {"www.tjk.org", "tjk.org"}:
            raise ValueError(f"Refusing non-TJK or non-HTTPS URL: {initial_url}")
        page = self.fetch(initial_url)
        pages = []
        seen = set()
        page_number = 1
        if start_page > 1:
            action = discover_page_action(page["html"], page["url"])
            if action is None:
                return []
            action.data["PageNumber"] = str(start_page - 1)
            page = self.fetch_action(action)
            page_number = start_page
        for _ in range(max_pages):
            digest = page["sha256"]
            if digest in seen:
                break
            seen.add(digest)
            pages.append({"source": source.key, "url": page["url"], "status": page["status"],
                          "content_type": page["content_type"], "sha256": digest,
                          "page_number": page_number,
                          "records": self.table_records(page), "pagination_controls": describe_controls(page["html"]), "html": page["html"]})
            action = discover_page_action(page["html"], page["url"])
            if action is None:
                break
            try:
                page = self.fetch_action(action)
                page_number += 1
            except Exception as exc:
                pages[-1]["pagination_error"] = f"{type(exc).__name__}: {exc}"
                break
        return pages

    def workouts_for_horse(self, horse_name: str) -> dict[str, Any]:
        if not horse_name.strip():
            raise ValueError("Horse name cannot be empty")
        source = next(s for s in SOURCES if s.key == "workout_stats")
        # TJK's published search form uses QueryParameter_ATADI for the horse name.
        url = source_url(self.base_url, source, {"1": "1", "QueryParameter_ATADI": horse_name.strip()})
        pages = self.crawl_source("workout_stats", max_pages=100, start_url=url)
        return {
            "source": "workout_stats", "horse": horse_name.strip(), "url": url,
            "pages_fetched": len(pages),
            "records": [record for page in pages for record in page.get("records", [])],
            "pages": [{k: v for k, v in page.items() if k != "html"} for page in pages],
            "pagination_errors": [page["pagination_error"] for page in pages if page.get("pagination_error")],
        }


def _field(record: dict[str, str], *labels: str) -> str | None:
    folded = {key.casefold().replace("ı", "i").strip(): value.strip()
              for key, value in record.items()}
    for label in labels:
        value = folded.get(label.casefold().replace("ı", "i").strip())
        if value:
            return value
    return None


def _number(value: str | None, integer: bool = False):
    if not value:
        return None
    cleaned = value.strip()
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif cleaned.count(".") == 1 and len(cleaned.rsplit(".", 1)[1]) == 3:
        cleaned = cleaned.replace(".", "")
    try:
        number = float(cleaned)
        return int(number) if integer else number
    except ValueError:
        return None

def normalize_race_winner(record: dict[str, str]) -> dict[str, Any] | None:
    """Map TJK's published winner-grid columns into a conservative typed row."""
    date_text = _field(record, "Tarih")
    venue = _field(record, "Şehir", "Sehir")
    race_no = _number(_field(record, "Koşu", "Kosu"), integer=True)
    winner = _field(record, "Birinci")
    if not date_text or not venue or not race_no or not winner:
        return None
    try:
        race_date = datetime.strptime(date_text, "%d.%m.%Y").date()
    except ValueError:
        return None
    return {
        "race_date": race_date, "hippodrome": venue, "race_number": race_no,
        "age_group": _field(record, "Grup"), "race_type": _field(record, "Koşu Cinsi", "Kosu Cinsi"),
        "distance_m": _number(_field(record, "Mesafe"), integer=True),
        "surface": _field(record, "Pist"),
        "carried_weight_kg": _number(_field(record, "Sıklet")),
        "pedigree": _field(record, "Orijin (Baba-Anne)"),
        "prize_money": _number(_field(record, "İkramiye")),
        "winner_name": winner, "winner_age_sex": _field(record, "Yaş"),
        "winning_time": _field(record, "Derece"),
        "handicap_rating": _number(_field(record, "H. Puanı")),
    }


def save_race_winners(pages: list[dict[str, Any]], database_url: str | None) -> int:
    if not database_url:
        return 0
    import psycopg
    saved = 0
    sql = """INSERT INTO race_winners
        (race_date,hippodrome,race_number,age_group,race_type,distance_m,surface,
         carried_weight_kg,pedigree,prize_money,winner_name,winner_age_sex,
         winning_time,handicap_rating)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (race_date,hippodrome,race_number) DO UPDATE SET
        age_group=EXCLUDED.age_group,race_type=EXCLUDED.race_type,
        distance_m=EXCLUDED.distance_m,surface=EXCLUDED.surface,
        carried_weight_kg=EXCLUDED.carried_weight_kg,pedigree=EXCLUDED.pedigree,
        prize_money=EXCLUDED.prize_money,winner_name=EXCLUDED.winner_name,
        winner_age_sex=EXCLUDED.winner_age_sex,winning_time=EXCLUDED.winning_time,
        handicap_rating=EXCLUDED.handicap_rating"""
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            for page in pages:
                for record in page.get("records", []):
                    row = normalize_race_winner(record)
                    if row is None:
                        continue
                    cur.execute(sql, tuple(row[k] for k in (
                        "race_date","hippodrome","race_number","age_group","race_type",
                        "distance_m","surface","carried_weight_kg","pedigree","prize_money",
                        "winner_name","winner_age_sex","winning_time","handicap_rating")))
                    saved += 1
        conn.commit()
    return saved

def save_snapshots(items: list[dict[str, Any]], database_url: str | None) -> int:
    if not database_url:
        return 0
    import psycopg
    saved = 0
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            for item in items:
                if not item.get("html"):
                    continue
                cur.execute(
                    """INSERT INTO raw_snapshots
                       (source, source_url, http_status, content_type, payload, payload_text, payload_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (source, payload_sha256) DO NOTHING""",
                    (item["source"], item["url"], item.get("status"), item.get("content_type", ""),
                     json.dumps({"record_count": len(item.get("records", [])), "sha256": item["sha256"]}),
                     item["html"], item["sha256"]),
                )
                saved += cur.rowcount
        conn.commit()
    return saved
