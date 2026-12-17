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
            next_date = next((pos for pos in date_positions if pos > idx), len(lines))
            context_lines = [remainder or ""] + lines[idx + 1:next_date]
            context_text = " ".join(context_lines)
            # Pegadrom's live cards vary by layout: time/distance can be on
            # the date line, a following line, or embedded in the metadata row.
            time_line = next((line for line in context_lines
                              if not re.search(r"\b(?:1200|1000|800|600|400|200)\s*:", line)
                              and re.search(r"(?<![0-9])[0-9]{1,2}\.[0-9]{2}(?:\.[0-9]{2})?(?![0-9])", line)), "")
            time_match = re.search(r"(?<![0-9])([0-9]{1,2}\.[0-9]{2}(?:\.[0-9]{2})?)(?![0-9])", time_line)
            total_time = time_match.group(1) if time_match else None
            distance_match = re.search(r"\b([0-9]{3,4})\s*m\b", context_text, re.I)
            split_line = " ".join(line for line in context_lines
                                  if re.search(r"\b(?:1200|1000|800|600|400|200)\s*:", line))
            split_times = {f"{m.group(1)}m": m.group(2) for m in SPLIT_TIME.finditer(split_line)}
            if not distance_match and split_times:
                inferred_distance = max(int(k[:-1]) for k in split_times)
            else:
                inferred_distance = int(distance_match.group(1)) if distance_match else None
            surface_terms = {"kum": "Kum", "çim": "Çim", "cim": "Çim", "sentetik": "Sentetik"}
            type_terms = {"galop": "Galop", "sprint": "Sprint", "kenter": "Kenter", "canter": "Canter"}
            condition_terms = {"hafif": "Hafif", "normal": "Normal", "nemli": "Nemli",
                               "ıslak": "Islak", "islak": "Islak", "ağır": "Ağır",
                               "agir": "Ağır", "çok ağır": "Çok ağır", "cok agir": "Çok ağır"}
            metadata_line = ""
            for line in context_lines:
                folded = line.casefold()
                has_surface = any(term in folded for term in surface_terms)
                has_type = any(term in folded for term in type_terms)
                if has_surface and has_type and not re.search(r"\bkg\b", line, re.I):
                    metadata_line = line
                    break
            metadata_parts = [part.strip() for part in metadata_line.split("/") if part.strip()]
            metadata_parts = [part for part in metadata_parts
                              if not re.fullmatch(r"(?:[0-9]{1,2}\.[0-9]{2}(?:\.[0-9]{2})?|[0-9]{3,4}\s*m)", part, re.I)]
            venue_and_track = next((part for part in metadata_parts
                                    if not any(part.casefold().startswith(term) for term in surface_terms)
                                    and part.casefold() not in type_terms
                                    and part.casefold() not in condition_terms
                                    and part.casefold() not in {"iç", "ic", "dış", "dis", "rahat", "çalışarak", "calisarak"}), None)
            surface = next((label for part in metadata_parts for term, label in surface_terms.items()
                            if part.casefold().startswith(term)), None)
            workout_type = next((label for part in metadata_parts for term, label in type_terms.items()
                                 if term == part.casefold()), None)
            condition = next((label for part in metadata_parts for term, label in condition_terms.items()
                              if part.casefold() == term), None)
            inside_outside = next((
                (match.group(1).capitalize() if match else part.capitalize())
                for part in metadata_parts
                if part.casefold() in {"iç", "ic", "dış", "dis"}
                or (match := re.search(r"(?:-\s*)(iç|ic|dış|dis)\s*$", part, re.I))
            ), None)
            effort = next((part for part in reversed(metadata_parts)
                           if any(term in part.casefold() for term in ("rahat", "çalış", "calis"))), None)
            records.append({
                "source": "pegadrom_daily_galop_feed",
                "source_url": source_url,
                "race_date": race_date,
                "venue": venue_slug,
                "race_number": int(race_number),
                "horse_name": horse_name,
                "horse_profile_url": profile_url,
                "workout_date": _date_iso(date_text),
                "total_time": total_time,
                "distance_m": inferred_distance,
                "venue_and_track": venue_and_track,
                "surface": surface,
                "workout_type": workout_type,
                "track_condition": condition,
                "inside_outside": inside_outside,
                "effort": effort,
                "metadata_parts": metadata_parts,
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
    valid_venues = {"İstanbul", "Ankara", "İzmir", "Bursa", "Adana", "Kocaeli",
                    "Antalya", "Elazığ", "Diyarbakır", "Şanlıurfa"}
    valid_surfaces = {"Kum", "Çim", "Sentetik"}
    valid_types = {"Galop", "Sprint", "Kenter", "Canter"}

    def valid(item: dict) -> bool:
        venue = item.get("venue_and_track")
        return (
            bool(item.get("horse_profile_url"))
            and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(item.get("workout_date", ""))))
            and bool(re.fullmatch(r"\d{1,2}\.\d{2}(?:\.\d{2})?", str(item.get("total_time", ""))))
            and item.get("distance_m") in {200, 400, 600, 800, 1000, 1200}
            and item.get("surface") in valid_surfaces
            and item.get("workout_type") in valid_types
            and venue in valid_venues
        )

    # Remove malformed rows from earlier parser versions before deduplication.
    existing = []
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    if valid(item):
                        existing.append(item)
                except (json.JSONDecodeError, AttributeError, TypeError):
                    continue
    seen = set()
    for item in existing:
        key = (item.get("horse_profile_url"), item.get("workout_date"),
               item.get("total_time"), item.get("distance_m"),
               item.get("venue_and_track"), item.get("surface"),
               item.get("workout_type"), item.get("effort"))
        seen.add(key)
    added = 0
    with path.open("w", encoding="utf-8") as stream:
        for item in existing:
            stream.write(json.dumps(item, ensure_ascii=False) + "\n")
        for record in records:
            if not valid(record):
                continue
            key = (record.get("horse_profile_url"), record.get("workout_date"),
                   record.get("total_time"), record.get("distance_m"),
                   record.get("venue_and_track"), record.get("surface"),
                   record.get("workout_type"), record.get("effort"))
            if key in seen:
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
