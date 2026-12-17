"""Independent third-party horse profile adapter for GanyanMetrik.

The site exposes career and workout tables in server-rendered horse profiles.
Every imported record retains the exact source URL; values are kept as strings
and table headers are preserved to avoid inventing field meanings.
"""
from __future__ import annotations

import json
import re
from datetime import date
from urllib.parse import urljoin, urlsplit
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://www.ganyanmetrik.com"
USER_AGENT = "TJKHistoricalResearch/0.6 (+https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"


def parse_profile(html: str, source_url: str) -> dict:
    if not source_url.startswith(BASE + "/at/"):
        raise ValueError("Only GanyanMetrik horse profile URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    title = heading.get_text(" ", strip=True) if heading else None
    tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            values = [cell.get_text(" ", strip=True)
                      for cell in tr.find_all(["th", "td"])]
            if values:
                rows.append(values)
        if len(rows) < 2:
            continue
        headers = rows[0]
        mapped = []
        for values in rows[1:]:
            mapped.append({headers[i] if i < len(headers) else f"column_{i+1}": value
                           for i, value in enumerate(values)})
        header_text = " ".join(headers).casefold()
        kind = ("workouts" if any(x in header_text for x in
                                  ("galop", "idman", "800", "600", "400"))
                else "career")
        tables.append({"kind": kind, "headers": headers, "rows": mapped})
    text = soup.get_text("\n", strip=True)
    return {
        "source": "ganyanmetrik_third_party_profile",
        "source_url": source_url,
        "horse_name": title,
        "tables": tables,
        "visible_text": text,
        "parse_status": "tables_preserved" if tables else "text_only",
    }


def fetch_profile(url: str, session=None, delay_seconds: float = 3.0,
                  timeout: int = 20) -> dict:
    if not url.startswith(BASE + "/at/"):
        raise ValueError("Only GanyanMetrik horse profile URLs are accepted")
    client = session or requests.Session()
    last = getattr(client, "_ganyanmetrik_last_request", 0.0)
    wait = max(0.0, delay_seconds - (time.monotonic() - last))
    if wait:
        time.sleep(wait)
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    client._ganyanmetrik_last_request = time.monotonic()
    response.raise_for_status()
    return parse_profile(response.text, url)


def append_profiles(profiles: list[dict], export_path: str) -> int:
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    seen.add((item.get("source_url"), item.get("snapshot_date")))
                except (json.JSONDecodeError, AttributeError):
                    continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for profile in profiles:
            source_url = profile.get("source_url")
            if not source_url:
                continue
            key = (source_url, profile.get("snapshot_date"))
            if key in seen:
                continue
            stream.write(json.dumps(profile, ensure_ascii=False) + "\n")
            seen.add(key)
            added += 1
    return added


def parse_results_index(html: str) -> list[dict]:
    """Discover date/venue result pages published by GanyanMetrik."""
    soup = BeautifulSoup(html, "html.parser")
    found = {}
    for anchor in soup.find_all("a", href=True):
        url = urljoin(BASE, anchor["href"])
        parsed = urlsplit(url)
        if parsed.netloc not in {"www.ganyanmetrik.com", "ganyanmetrik.com"}:
            continue
        match = re.fullmatch(r"/y/([a-z-]+)/([0-9]{4}-[0-9]{2}-[0-9]{2})/?", parsed.path)
        if not match:
            continue
        found[url] = {"source_url": url, "venue_slug": match.group(1),
                      "race_date": match.group(2),
                      "label": anchor.get_text(" ", strip=True)}
    return list(found.values())



def select_backfill_pages(index: list[dict], archived_urls: set[str],
                          max_days: int = 7) -> list[dict]:
    """Choose the oldest unarchived result dates; refresh recent dates when caught up."""
    pending = [item for item in index if item.get("source_url") not in archived_urls]
    if pending:
        chosen_dates = sorted({item["race_date"] for item in pending})[:max_days]
        return [item for item in pending if item["race_date"] in set(chosen_dates)]
    recent_dates = sorted({item["race_date"] for item in index}, reverse=True)[:max_days]
    recent_set = set(recent_dates)
    return [item for item in index if item["race_date"] in recent_set]


def parse_result_day(html: str, source_url: str) -> dict:
    """Extract every linked horse profile from a GanyanMetrik daily result page."""
    if not source_url.startswith(BASE + "/y/"):
        raise ValueError("Only GanyanMetrik result-day URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    horses = {}
    for anchor in soup.find_all("a", href=True):
        url = urljoin(BASE, anchor["href"])
        parsed = urlsplit(url)
        if parsed.netloc not in {"www.ganyanmetrik.com", "ganyanmetrik.com"}:
            continue
        if not re.fullmatch(r"/at/[^/]+-[0-9]+/?", parsed.path):
            continue
        horses[url] = {"horse_name": anchor.get_text(" ", strip=True),
                       "horse_profile_url": url}
    return {"source": "ganyanmetrik_daily_results",
            "source_url": source_url, "horses": list(horses.values()),
            "visible_text": soup.get_text("\n", strip=True)}


def fetch_results_index(session=None, timeout: int = 20) -> list[dict]:
    client = session or requests.Session()
    response = client.get(BASE + "/sonuclar", timeout=timeout,
                          headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_results_index(response.text)


def fetch_result_day(url: str, session=None, timeout: int = 20) -> dict:
    if not url.startswith(BASE + "/y/"):
        raise ValueError("Only GanyanMetrik result-day URLs are accepted")
    client = session or requests.Session()
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_result_day(response.text, url)


def append_workout_rows(profiles: list[dict], export_path: str) -> int:
    """Flatten preserved workout-table rows into a separately searchable JSONL archive."""
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    row_key = json.dumps(item.get("workout", {}), ensure_ascii=False, sort_keys=True)
                    seen.add((item.get("source_url"), item.get("snapshot_date"), row_key))
                except (json.JSONDecodeError, AttributeError, TypeError):
                    continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for profile in profiles:
            for table in profile.get("tables", []):
                if table.get("kind") != "workouts":
                    continue
                for row_index, row in enumerate(table.get("rows", [])):
                    row_key = json.dumps(row, ensure_ascii=False, sort_keys=True)
                    key = (profile.get("source_url"), profile.get("snapshot_date"), row_key)
                    if not key[0] or key in seen:
                        continue
                    record = {
                        "source": "ganyanmetrik_workout_row",
                        "source_url": profile.get("source_url"),
                        "horse_name": profile.get("horse_name"),
                        "snapshot_date": profile.get("snapshot_date"),
                        "table_headers": table.get("headers", []),
                        "row_index": row_index,
                        "workout": row,
                    }
                    stream.write(json.dumps(record, ensure_ascii=False) + "\\n")
                    seen.add(key)
                    added += 1
    return added
