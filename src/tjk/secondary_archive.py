"""Secondary public results archive adapter.

This adapter reads public, server-rendered result pages from tjkbulten.com.
It is an independent secondary source, not an official TJK endpoint. Requests
are paced and every row retains its source URL and raw table cells.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://tjkbulten.com"
VENUES = {
    "istanbul": "İstanbul", "ankara": "Ankara", "izmir": "İzmir",
    "bursa": "Bursa", "adana": "Adana", "kocaeli": "Kocaeli",
    "antalya": "Antalya", "elazig": "Elazığ", "diyarbakir": "Diyarbakır",
    "sanliurfa": "Şanlıurfa",
}
USER_AGENT = "TJKHistoricalResearch/0.5 (+https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"


def result_page_url(day: date, venue_slug: str) -> str:
    if venue_slug not in VENUES:
        raise ValueError(f"Unsupported venue slug: {venue_slug}")
    return f"{BASE}/sonuclar/{day.day:02d}-{_month_slug(day.month)}-{day.year}/{venue_slug}"


def _month_slug(month: int) -> str:
    return ("ocak", "subat", "mart", "nisan", "mayis", "haziran",
            "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik")[month - 1]


def parse_results_html(html: str, source_url: str, race_date: date,
                       venue_slug: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    output = []
    race_number = 0
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [cell.get_text(" ", strip=True) for cell in rows[0].find_all(["th", "td"])]
        normalized = [re.sub(r"[^a-z0-9çğıöşü]", "", x.casefold()) for x in headers]
        if not any(x in {"at", "atisim", "atınadı"} for x in normalized):
            continue
        race_number += 1
        for row_number, tr in enumerate(rows[1:], start=1):
            cells = tr.find_all(["td", "th"])
            values = [cell.get_text(" ", strip=True) for cell in cells]
            if not values or not any(values):
                continue
            columns = {headers[i] if i < len(headers) else f"column_{i+1}": value
                       for i, value in enumerate(values)}
            horse_link = tr.find("a", href=re.compile(r"^/at/"))
            output.append({
                "source": "tjkbulten_secondary_public_archive",
                "source_url": source_url,
                "race_date": race_date.isoformat(),
                "venue": VENUES[venue_slug],
                "race_number": race_number,
                "row_number": row_number,
                "horse_name": horse_link.get_text(" ", strip=True) if horse_link else None,
                "horse_profile_url": urljoin(BASE, horse_link["href"]) if horse_link else None,
                "columns": columns,
                "raw_cells": values,
                "parse_status": "raw_table_mapped",
            })
    return output


def fetch_results(day: date, venue_slug: str, session=None,
                  delay_seconds: float = 5.0, timeout: int = 30) -> dict:
    if venue_slug not in VENUES:
        raise ValueError(f"Unsupported venue slug: {venue_slug}")
    client = session or requests.Session()
    last = getattr(client, "_tjk_mirror_last_request", 0.0)
    wait = max(0.0, delay_seconds - (time.monotonic() - last))
    if wait:
        time.sleep(wait)
    url = result_page_url(day, venue_slug)
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    client._tjk_mirror_last_request = time.monotonic()
    response.raise_for_status()
    rows = parse_results_html(response.text, url, day, venue_slug)
    return {"source": "tjkbulten_secondary_public_archive",
            "source_url": url, "race_date": day.isoformat(),
            "venue": VENUES[venue_slug], "records_seen": len(rows), "records": rows}


def parse_horse_profile(html: str, source_url: str) -> dict:
    """Extract a horse's profile facts and visible career rows without guessing columns."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.find("h1")
    text = soup.get_text("\n", strip=True)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    def after(label):
        try:
            return lines[lines.index(label) + 1]
        except (ValueError, IndexError):
            return None
    pedigree = None
    for i, line in enumerate(lines):
        if line.casefold() in {"sahip", "antrenör", "doğum"} and i > 1:
            pedigree = lines[i - 1]
            break
    career_tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            values = [cell.get_text(" ", strip=True)
                      for cell in tr.find_all(["th", "td"])]
            if values:
                rows.append(values)
        if len(rows) > 1:
            career_tables.append(rows)
    return {
        "source": "tjkbulten_secondary_horse_profile",
        "source_url": source_url,
        "horse_name": title.get_text(" ", strip=True) if title else None,
        "handicap_points": after("Handikap Puanı"),
        "owner": after("Sahip"),
        "trainer": after("Antrenör"),
        "birth": after("Doğum"),
        "breeder": after("Yetiştirici"),
        "pedigree_text": pedigree,
        "career_tables": career_tables,
        "visible_text": text,
        "parse_status": "profile_text_and_tables",
    }


def fetch_horse_profile(url: str, session=None, delay_seconds: float = 5.0,
                        timeout: int = 30) -> dict:
    if not url.startswith(BASE + "/at/"):
        raise ValueError("Refusing non-horse-profile URL")
    client = session or requests.Session()
    last = getattr(client, "_tjk_mirror_last_request", 0.0)
    wait = max(0.0, delay_seconds - (time.monotonic() - last))
    if wait:
        time.sleep(wait)
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    client._tjk_mirror_last_request = time.monotonic()
    response.raise_for_status()
    return parse_horse_profile(response.text, url)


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
            key = (profile.get("source_url"), profile.get("snapshot_date"))
            if not key[0] or key in seen:
                continue
            stream.write(json.dumps(profile, ensure_ascii=False) + "\n")
            seen.add(key)
            added += 1
    return added


def append_records(records: list[dict], export_path: str) -> int:
    """Upsert result rows by source page/race/runner so corrected results replace old values.

    Raw source columns and provenance are preserved exactly. The return value is
    the number of new or changed rows written.
    """
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stored = {}
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        continue
                    key = (row.get("source_url"), row.get("race_number"),
                           row.get("row_number"))
                    stored[key] = row
                except (json.JSONDecodeError, AttributeError, TypeError):
                    continue

    changed = 0
    for row in records:
        key = (row.get("source_url"), row.get("race_number"), row.get("row_number"))
        if not key[0]:
            continue
        if stored.get(key) != row:
            stored[key] = row
            changed += 1

    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        for row in stored.values():
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)
    return changed
