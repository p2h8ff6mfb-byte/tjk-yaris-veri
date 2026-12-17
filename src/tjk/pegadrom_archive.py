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



GALOP_RACE_PATH = re.compile(r"/galoplar/(\d{4}-\d{2}-\d{2})/([a-z0-9-]+)/(\d+)-kosu/?", re.I)
PROFILE_PATH = re.compile(r"/at/(\d+)/?$", re.I)
DATE_LINE = re.compile(r"^(\d{2}\.\d{2}\.\d{4})(?:\s+(.*))?$")
SPLIT_TIME = re.compile(r"(1200|1000|800|600|400|200)\s*:\s*([0-9]+(?:\.[0-9]+){1,2})")


def parse_galop_page_links(html: str, source_url: str = BASE + "/galoplar") -> list[str]:
    parsed_source = urlsplit(source_url)
    if parsed_source.netloc not in {"pegadrom.com", "www.pegadrom.com"} or not parsed_source.path.rstrip("/").endswith("/galoplar"):
        raise ValueError("Only Pegadrom galop index pages are accepted")
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for anchor in soup.find_all("a", href=True):
        url = urljoin(BASE, anchor["href"])
        parsed = urlsplit(url)
        if parsed.netloc not in {"pegadrom.com", "www.pegadrom.com"}:
            continue
        if GALOP_RACE_PATH.fullmatch(parsed.path):
            links.add("https://www.pegadrom.com" + parsed.path.rstrip("/"))
    return sorted(links)


def _date_iso(value: str) -> str:
    try:
        return time.strptime(value, "%d.%m.%Y") and f"{value[6:10]}-{value[3:5]}-{value[0:2]}"
    except ValueError:
        return value


def parse_galop_page(html: str, source_url: str) -> list[dict]:
    match = GALOP_RACE_PATH.fullmatch(urlsplit(source_url).path)
    if urlsplit(source_url).netloc not in {"pegadrom.com", "www.pegadrom.com"} or not match:
        raise ValueError("Only Pegadrom dated race galop pages are accepted")
    race_date, venue_slug, race_number = match.groups()
    soup = BeautifulSoup(html, "html.parser")
    records = []
    anchors = [a for a in soup.find_all("a", href=True)
               if PROFILE_PATH.fullmatch(urlsplit(urljoin(BASE, a["href"])).path)]
    for anchor in anchors:
        profile_url = "https://www.pegadrom.com" + urlsplit(urljoin(BASE, anchor["href"])).path.rstrip("/")
        horse_name = anchor.get_text(" ", strip=True)
        if not horse_name:
            continue
        node = anchor
        block = ""
        for _ in range(8):
            node = node.parent
            if node is None:
                break
            profile_count = sum(
                1 for link in node.find_all("a", href=True)
                if PROFILE_PATH.fullmatch(urlsplit(urljoin(BASE, link["href"])).path)
            )
            candidate = node.get_text("\n", strip=True)
            if profile_count == 1 and re.search(r"\d{2}\.\d{2}\.\d{4}", candidate):
                block = candidate
                break
        if not block:
            continue
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        jockey = None
        carried_weight = None
        recent_form = None
        score = None
        grade = None
        consistency = None
        for idx, line in enumerate(lines):
            if horse_name.casefold() in line.casefold():
                for candidate in lines[idx + 1:idx + 4]:
                    weight_match = re.search(r"([0-9]+(?:[.,][0-9]+)?)\s*kg", candidate, re.I)
                    if weight_match:
                        carried_weight = weight_match.group(1).replace(",", ".")
                        jockey = candidate.split("/")[0].strip() if "/" in candidate else None
                        form_match = re.search(r"Son:\s*([^/]+)", candidate, re.I)
                        recent_form = form_match.group(1).strip() if form_match else None
                        break
            score_match = re.match(r"^(\d{1,3})\s+([A-Z][+-]?)$", line)
            if score_match and score is None:
                score, grade = int(score_match.group(1)), score_match.group(2)
            consistency_match = re.search(r"İstikrar\s+(\d+)", line, re.I)
            if consistency_match:
                consistency = int(consistency_match.group(1))
        date_positions = [i for i, line in enumerate(lines) if DATE_LINE.match(line)]
        for idx in date_positions:
            date_match = DATE_LINE.match(lines[idx])
            date_text, remainder = date_match.groups()
            # Pegadrom renders workout date, time, distance, metadata and
            # split times in separate visual rows on some pages. Search the
            # nearby block instead of assuming a fixed line order.
            context_lines = [remainder or ""] + lines[idx + 1:idx + 6]
            context_text = " ".join(context_lines)
            total_time_match = re.search(r"(?<![0-9])(?:\d+\.\d{2}\.\d{2}|\d+\.\d{2})(?![0-9])", context_text)
            distance_match = re.search(r"\b(\d{3,4})\s*m\b", context_text, re.I)
            split_line = next((line for line in context_lines
                               if re.search(r"(?:1200|1000|800|600|400|200)\s*:", line)), "")
            # Select the workout metadata row, not the nearby jockey/weight
            # row (which also contains a slash).
            workout_markers = (
                "kum", "çim", "cim", "sentetik", "galop", "sprint",
                "normal", "hafif", "nemli", "ıslak", "islak", "ağır",
                "agir", "iç", "dış", "dis", "rahat", "çalış", "calis",
            )
            metadata_candidates = []
            for line in context_lines:
                if "/" not in line or re.search(r"\\bkg\\b", line, re.I):
                    continue
                if re.search(r"(?:1200|1000|800|600|400|200)\\s*:", line):
                    continue
                parts = [part.strip() for part in line.split("/") if part.strip()]
                marker_hits = sum(marker in line.casefold() for marker in workout_markers)
                if len(parts) >= 3 and marker_hits >= 2:
                    metadata_candidates.append((marker_hits, len(parts), line))
            metadata_line = max(metadata_candidates, default=(0, 0, ""))[2]
            # Some Pegadrom cards prepend the workout time/distance to the
            # slash-delimited metadata row (for example "0.49.50 / 800m /
            # İzmir / Kum / Galop / Normal / İç / Rahat"). Strip those
            # numeric tokens before assigning venue/surface/type fields.
            metadata = []
            for part in metadata_line.split("/"):
                part = part.strip()
                if not part:
                    continue
                if re.fullmatch(r"(?:\d+\.\d{2}(?:\.\d{2})?|\d{3,4}\s*m)", part, re.I):
                    continue
                metadata.append(part)
            remaining = metadata[3:]
            condition_terms = {"HAFİF", "NORMAL", "NEMLİ", "ISLAK", "AĞIR", "ÇOK AĞIR"}
            condition = next((part for part in remaining if part.upper() in condition_terms), None)
            inside_outside = next((part for part in remaining if part.upper() in {"İÇ", "DIŞ", "DIS"}), None)
            effort = next((part for part in reversed(remaining)
                           if any(term in part.casefold() for term in ("rahat", "çalış", "calis"))), None)
            split_times = {f"{m.group(1)}m": m.group(2) for m in SPLIT_TIME.finditer(split_line)}
            records.append({
                "source": "pegadrom_daily_galop_feed",
                "source_url": source_url,
                "race_date": race_date,
                "venue": venue_slug,
                "race_number": int(race_number),
                "horse_name": horse_name,
                "horse_profile_url": profile_url,
                "workout_date": _date_iso(date_text),
                "total_time": total_time_match.group(0) if total_time_match else None,
                "distance_m": int(distance_match.group(1)) if distance_match else
                               (max((int(k[:-1]) for k in split_times), default=None)),
                "venue_and_track": metadata[0] if metadata else None,
                "surface": metadata[1] if len(metadata) > 1 else None,
                "workout_type": metadata[2] if len(metadata) > 2 else None,
                "track_condition": condition,
                "inside_outside": inside_outside,
                "effort": effort,
                "metadata_parts": metadata,
                "split_times": split_times,
                "jockey": jockey,
                "carried_weight": carried_weight,
                "recent_form": recent_form,
                "pegadrom_score": score,
                "pegadrom_grade": grade,
                "consistency_score": consistency,
            })
    return records


def fetch_galop_page(url: str, session=None, delay_seconds: float = 1.0, timeout: int = 20) -> list[dict]:
    html = fetch_page(url, session=session, delay_seconds=delay_seconds, timeout=timeout)
    return parse_galop_page(html, url)


def append_galop_records(records: list[dict], export_path: str) -> int:
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    key = (item.get("horse_profile_url"), item.get("workout_date"),
                           item.get("total_time"), item.get("distance_m"),
                           item.get("venue_and_track"), item.get("surface"),
                           item.get("workout_type"), item.get("effort"))
                    seen.add(key)
                except (json.JSONDecodeError, AttributeError):
                    continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for record in records:
            key = (record.get("horse_profile_url"), record.get("workout_date"),
                   record.get("total_time"), record.get("distance_m"),
                   record.get("venue_and_track"), record.get("surface"),
                   record.get("workout_type"), record.get("effort"))
            if not key[0] or key in seen:
                continue
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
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
