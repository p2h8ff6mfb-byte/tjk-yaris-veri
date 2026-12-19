"""Pre-race GanyanMetrik bulletin snapshots.

GanyanMetrik publishes its model ranking ("GanyanMetrik favorileri") for some
races on the public day page /y/<venue>/<date> before the race. The rest of the
ranking is behind a free login and is NOT collected here. This module saves
what is public, together with the capture time, so the ranking can later be
compared with the results without any look-ahead.

The full visible page text is always stored next to the parsed rows, so a
change in the page layout never loses data.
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

from .ganyanmetrik_archive import BASE, USER_AGENT

# Used when /altili does not list a venue; unknown venues simply return 404 and are skipped.
DEFAULT_VENUES = ["istanbul", "ankara", "izmir", "bursa", "adana", "antalya",
                  "kocaeli", "sanliurfa", "diyarbakir", "elazig"]

_RACE_HEAD = re.compile(r"^(\d+)\. Koşu$")
_RACE_META = re.compile(r"^(\d{1,2}:\d{2})\s*·\s*(\d+)\s*m\s*·\s*(.+)$")
_RANK = re.compile(r"(\d)\)\s*(\d+)\s+(.+?)(?=\s+·\s+\d\)|$)", re.MULTILINE)


def istanbul_today() -> str:
    return datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%Y-%m-%d")


def parse_bulletin_day(html: str, source_url: str, captured_at: str | None = None) -> dict:
    """Parse the public part of a day page. Races without a public ranking get gated=True."""
    if not source_url.startswith(BASE + "/y/"):
        raise ValueError("Only GanyanMetrik day-page URLs are accepted")
    soup = BeautifulSoup(html, "html.parser")
    lines = [ln.strip() for ln in soup.get_text("\n", strip=True).split("\n") if ln.strip()]
    starts = [i for i, ln in enumerate(lines) if _RACE_HEAD.match(ln)
              and i + 1 < len(lines) and _RACE_META.match(lines[i + 1])]
    races = []
    for n, i in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        block = lines[i:end]
        meta = _RACE_META.match(block[1])
        text = "\n".join(block)
        ranking = []
        if "favorileri" in text.casefold():
            tail = text[text.casefold().index("favorileri"):]
            for pos, no, name in _RANK.findall(tail):
                ranking.append({"rank": int(pos), "no": int(no), "name": name.strip()})
                if len(ranking) == 3:
                    break
        races.append({
            "race_number": int(_RACE_HEAD.match(block[0]).group(1)),
            "time": meta.group(1), "distance_m": int(meta.group(2)),
            "surface": meta.group(3).strip(),
            "ranking_top3": ranking,
            "gated": not ranking and "üyelik" in text.casefold(),
        })
    parts = urlsplit(source_url).path.strip("/").split("/")
    return {
        "source": "ganyanmetrik_bulletin_snapshot",
        "source_url": source_url,
        "venue_slug": parts[1] if len(parts) > 2 else None,
        "race_date": parts[2] if len(parts) > 2 else None,
        "captured_at": captured_at or datetime.now(ZoneInfo("Europe/Istanbul")).isoformat(timespec="seconds"),
        "races": races,
        "visible_text": "\n".join(lines),
    }


def snapshot_hash(snapshot: dict) -> str:
    """Hash of the parsed rankings only, so an unchanged page is not stored twice."""
    payload = json.dumps(snapshot.get("races", []), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_snapshots(snapshots: list[dict], export_path: str) -> int:
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    item = json.loads(line)
                    seen.add((item.get("source_url"), item.get("content_hash")))
                except (json.JSONDecodeError, AttributeError):
                    continue
    added = 0
    with path.open("a", encoding="utf-8") as stream:
        for snap in snapshots:
            snap["content_hash"] = snapshot_hash(snap)
            key = (snap.get("source_url"), snap["content_hash"])
            if key in seen:
                continue
            stream.write(json.dumps(snap, ensure_ascii=False) + "\n")
            seen.add(key)
            added += 1
    return added


def discover_day_urls(race_date: str, session=None, timeout: int = 20) -> list[str]:
    """Day-page URLs for race_date: links found on /altili plus the default venue list."""
    client = session or requests.Session()
    urls = []
    try:
        response = client.get(BASE + "/altili", timeout=timeout, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        for anchor in BeautifulSoup(response.text, "html.parser").find_all("a", href=True):
            url = urljoin(BASE, anchor["href"])
            if re.fullmatch(rf"{re.escape(BASE)}/y/[a-z-]+/{race_date}/?", url):
                urls.append(url.rstrip("/"))
    except requests.RequestException:
        pass
    for slug in DEFAULT_VENUES:
        url = f"{BASE}/y/{slug}/{race_date}"
        if url not in urls:
            urls.append(url)
    return urls


def fetch_bulletin_day(url: str, session=None, timeout: int = 20):
    """Return a parsed snapshot, or None when the venue has no race on that date (404)."""
    client = session or requests.Session()
    response = client.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    if response.status_code == 404:
        return None
    response.raise_for_status()
    snap = parse_bulletin_day(response.text, url)
    return snap if snap["races"] else None


def capture_today(export_path: str, race_date: str | None = None, delay: float = 3.0,
                  timeout: int = 20) -> dict:
    race_date = race_date or istanbul_today()
    session = requests.Session()
    report = {"race_date": race_date, "pages_seen": 0, "snapshots_added": 0,
              "races_with_public_ranking": 0, "errors": []}
    snaps = []
    for url in discover_day_urls(race_date, session, timeout):
        try:
            snap = fetch_bulletin_day(url, session, timeout)
        except requests.RequestException as exc:
            report["errors"].append({"url": url, "error": str(exc)})
            continue
        finally:
            time.sleep(delay)
        if snap:
            report["pages_seen"] += 1
            report["races_with_public_ranking"] += sum(bool(r["ranking_top3"]) for r in snap["races"])
            snaps.append(snap)
    report["snapshots_added"] = append_snapshots(snaps, export_path)
    return report
