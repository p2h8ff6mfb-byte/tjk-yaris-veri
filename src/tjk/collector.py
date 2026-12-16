"""Conservative TJK page collector: rate-limited GET, raw archival, and source audit."""
from __future__ import annotations
import hashlib
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .sources import SOURCES, source_url

USER_AGENT = "TJKHistoricalResearchBot/0.1 (polite public-page collector)"

class TJKCollector:
    def __init__(self, base_url: str, timeout: int = 25, delay_seconds: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.delay_seconds = max(1.0, delay_seconds)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})

    def fetch(self, url: str) -> dict[str, Any]:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {"www.tjk.org", "tjk.org"}:
            raise ValueError(f"Refusing non-TJK or non-HTTPS URL: {url}")
        time.sleep(self.delay_seconds)
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        body = response.text
        soup = BeautifulSoup(body, "html.parser")
        tables = []
        for table in soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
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

    def audit(self) -> list[dict[str, Any]]:
        report = []
        for source in SOURCES:
            url = source_url(self.base_url, source)
            try:
                page = self.fetch(url)
                text = " ".join([page["title"], *page["headings"]])
                # Table contents are included in the check because TJK pages often render
                # their labels in table headers rather than headings.
                sample = json.dumps(page["tables"], ensure_ascii=False)[:200000]
                searchable = text + " " + sample
                report.append({
                    "source": source.key, "url": url, "ok": True,
                    "status": page["status"], "title": page["title"],
                    "table_count": page["table_count"], "sha256": page["sha256"],
                    "expected_labels_found": [x for x in source.expected_sections if x.casefold() in searchable.casefold()],
                    "html": page["html"], "content_type": page["content_type"],
                })
            except Exception as exc:
                report.append({"source": source.key, "url": url, "ok": False, "error": str(exc)})
        return report

def save_snapshots(report: list[dict[str, Any]], database_url: str | None) -> int:
    if not database_url:
        return 0
    import psycopg
    saved = 0
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            for item in report:
                if not item.get("ok"):
                    continue
                cur.execute(
                    """INSERT INTO raw_snapshots
                       (source, source_url, http_status, content_type, payload, payload_text, payload_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (source, payload_sha256) DO NOTHING""",
                    (item["source"], item["url"], item["status"], item["content_type"],
                     json.dumps({"table_count": item["table_count"], "title": item["title"]}),
                     item["html"], item["sha256"]),
                )
                saved += cur.rowcount
        conn.commit()
    return saved
