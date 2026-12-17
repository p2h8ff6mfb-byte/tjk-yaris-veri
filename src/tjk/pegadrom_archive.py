"""Pegadrom public horse-profile and workout archive adapter.

Pegadrom is a third-party presentation layer. Preserve source URLs, raw visible
text and original table headers; do not treat its records as official TJK data.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

BASE = "https://www.pegadrom.com"
USER_AGENT = "TJKHistoricalResearch/0.7 (+https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"


def _allowed_url(url: str, path_pattern: str) -> bool:
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc in {"pegadrom.com", "www.pegadrom.com"}
            and re.fullmatch(path_pattern, parsed.path) is not None)


def parse_profile_links(html: str, source_url: str) -> list[str]:
    if not _allowed_url(source_url, r"/(?:atlar|yarislar)/?"):
        raise ValueError("Only Pegadrom horse index/program URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for anchor in soup.find_all("a", href=True):
        url = urljoin(BASE, anchor["href"])
        parsed = urlsplit(url)
        if parsed.netloc in {"pegadrom.com", "www.pegadrom.com"} and re.fullmatch(r"/at/[0-9]+/?", parsed.path):
            links.add("https://www.pegadrom.com" + parsed.path.rstrip("/"))
    return sorted(links)


def parse_profile(html: str, source_url: str) -> dict:
    if not _allowed_url(source_url, r"/at/[0-9]+/?"):
        raise ValueError("Only Pegadrom /at/{numeric-id} profile URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    horse_name = heading.get_text(" ", strip=True) if heading else None
    tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            values = [cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])]
            if values:
                rows.append(values)
        if len(rows) < 2:
            continue
        headers = rows[0]
        header_text = unicodedata.normalize("NFKD", " ".join(headers).casefold().replace("ı", "i"))
        header_text = "".join(ch for ch in header_text if not unicodedata.combining(ch))
        workout_markers = ("galop", "idman", "calisma", "efor", "ara derece",
                           "ic/dis", "kilo/ap", "merkez", "kaynak", "sure")
        marker_hits = sum(term in header_text for term in workout_markers)
        # Race-history tables also contain date/venue/distance/time; require
        # multiple workout-specific columns to avoid false classification.
        kind = "workouts" if marker_hits >= 2 else "career"
        mapped = []
        for values in rows[1:]:
            mapped.append({headers[i] if i < len(headers) else f"column_{i+1}": value
                           for i, value in enumerate(values)})
        tables.append({"kind": kind, "headers": headers, "rows": mapped})
    visible_text = soup.get_text("\n", strip=True)
    pedigree = None
    for line in visible_text.splitlines():
        candidate = line.strip()
        if "/" in candidate and ("×" in candidate or "-" in candidate or "–" in candidate):
            if len(candidate) < 180 and any(ch.isalpha() for ch in candidate):
                pedigree = candidate
                break
    return {
        "source": "pegadrom_third_party_profile",
        "source_url": source_url.rstrip("/"),
        "horse_name": horse_name,
        "pedigree_text": pedigree,
        "tables": tables,
        "visible_text": visible_text,
        "parse_status": "tables_preserved" if tables else "text_only",
    }


def fetch_page(url: str, session=None, delay_seconds: float = 1.0, timeout: int = 20) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in {"pegadrom.com", "www.pegadrom.com"}:
        raise ValueError("Only HTTPS Pegadrom pages are accepted")
    client = session or requests.Session()
    last = getattr(client, "_pegadrom_last_request", 0.0)
    wait = max(0.0, delay_seconds - (time.monotonic() - last))
    if wait:
        time.sleep(wait)
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    client._pegadrom_last_request = time.monotonic()
    response.raise_for_status()
    return response.text


def fetch_profile(url: str, session=None, delay_seconds: float = 1.0, timeout: int = 20) -> dict:
    if not _allowed_url(url, r"/at/[0-9]+/?"):
        raise ValueError("Only Pegadrom horse profile URLs are accepted")
    # Pegadrom separates career and galop content into profile tabs. Fetch
    # both views explicitly; preserve the query-view provenance in each table.
    career_html = fetch_page(url, session, delay_seconds, timeout)
    profile = parse_profile(career_html, url)
    galop_url = url.rstrip("/") + "?tab=galop"
    try:
        galop_html = fetch_page(galop_url, session, delay_seconds, timeout)
        galop_profile = parse_profile(galop_html, url)
        for table in galop_profile.get("tables", []):
            if table.get("kind") == "workouts" and table not in profile["tables"]:
                table["view"] = "galop"
                profile["tables"].append(table)
        profile["galop_view_fetched"] = True
    except requests.RequestException as exc:
        profile["galop_view_fetched"] = False
        profile["galop_view_error"] = f"{type(exc).__name__}: {exc}"
    return profile


def select_profiles_for_refresh(discovered_urls: set[str], latest_snapshots: dict[str, str],
                                as_of: date, refresh_days: int = 7) -> list[str]:
    """Return new profiles and snapshots older than the refresh window."""
    cutoff = (as_of - timedelta(days=refresh_days)).isoformat()
    return sorted(url for url in discovered_urls
                  if latest_snapshots.get(url, "0000-00-00") <= cutoff)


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


def append_workout_rows(profiles: list[dict], export_path: str) -> int:
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    row = json.dumps(item.get("workout", {}), ensure_ascii=False, sort_keys=True)
                    seen.add((item.get("source_url"), item.get("snapshot_date"), row))
                except (json.JSONDecodeError, AttributeError, TypeError):
                    continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for profile in profiles:
            for table in profile.get("tables", []):
                if table.get("kind") != "workouts":
                    continue
                for index, workout in enumerate(table.get("rows", [])):
                    row = json.dumps(workout, ensure_ascii=False, sort_keys=True)
                    key = (profile.get("source_url"), profile.get("snapshot_date"), row)
                    if not key[0] or key in seen:
                        continue
                    record = {"source": "pegadrom_workout_row", "source_url": key[0],
                              "horse_name": profile.get("horse_name"),
                              "snapshot_date": profile.get("snapshot_date"),
                              "table_headers": table.get("headers", []),
                              "row_index": index, "workout": workout}
                    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                    seen.add(key)
                    added += 1
    return added
