"""Discover official result PDFs from every TJK venue tab, with conservative throttling."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qs, urlencode
import time
import requests

ROOT = "https://www.tjk.org/TR/YarisSever/Info/Page/GunlukYarisSonuclari"
USER_AGENT = "Mozilla/5.0 (compatible; TJKHistoricalResearch/0.4; +https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri)"


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.href, self.text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.text = []

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            self.links.append((self.href, " ".join(" ".join(self.text).split())))
            self.href, self.text = None, []


def links(html):
    parser = Anchors()
    parser.feed(html)
    return parser.links


def _get(session, url, delay_seconds=12.0):
    """Respect TJK throttling; retry 429 only after a substantial cool-down."""
    last = getattr(session, "_tjk_last_request", 0.0)
    wait = max(0.0, delay_seconds - (time.monotonic() - last))
    if wait:
        time.sleep(wait)
    for attempt in range(4):
        response = session.get(url, timeout=60)
        session._tjk_last_request = time.monotonic()
        if response.status_code == 429:
            if attempt == 3:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After")
            try:
                pause = max(60.0, float(retry_after)) if retry_after else 90.0 * (attempt + 1)
            except ValueError:
                pause = 90.0 * (attempt + 1)
            time.sleep(min(pause, 600.0))
            continue
        if response.status_code in {500, 502, 503, 504} and attempt < 3:
            time.sleep(30.0 * (attempt + 1))
            continue
        response.raise_for_status()
        return response
    raise RuntimeError("TJK request retry loop exhausted")


def discover_venues(day, session, delay_seconds=12.0):
    query = urlencode({"Era": "today", "QueryParameter_Tarih": day.strftime("%d/%m/%Y")})
    response = _get(session, ROOT + "?" + query, delay_seconds)
    venues = {}
    for href, label in links(response.text):
        target = urljoin(ROOT, href)
        parsed = urlparse(target)
        if parsed.hostname == "www.tjk.org" and "SehirId" in parsed.query:
            city = parse_qs(parsed.query).get("SehirAdi", [label])[0]
            venues[target] = city
    return list(venues.items())


def discover_pdfs(city_url, session, delay_seconds=12.0):
    response = _get(session, city_url, delay_seconds)
    found = []
    for href, label in links(response.text):
        target = urljoin(city_url, href)
        parsed = urlparse(target)
        if (parsed.scheme == "https" and parsed.hostname == "medya-cdn.tjk.org"
                and parsed.path.lower().endswith(".pdf")
                and ("PDF Sonuçlar" in label or "/TJKPDF/" in parsed.path)):
            found.append(target)
    return list(dict.fromkeys(found))


def archive_date(day, export_path, delay_seconds=12.0, session=None):
    from .pdf_archive import fetch_result_pdf, append_pdf_archive
    client = session or requests.Session()
    client.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9"})
    report = {"date": day.isoformat(), "venues_discovered": 0,
              "pdfs_found": 0, "pdfs_archived": 0, "pdfs_duplicate": 0,
              "venue_reports": [], "errors": []}
    try:
        venues = discover_venues(day, client, delay_seconds)
        report["venues_discovered"] = len(venues)
    except Exception as exc:
        report["errors"].append({"stage": "discover_venues", "error": f"{type(exc).__name__}: {exc}"})
        return report
    for city_url, city in venues:
        try:
            pdfs = discover_pdfs(city_url, client, delay_seconds)
            report["pdfs_found"] += len(pdfs)
            report["venue_reports"].append({"city": city, "pdfs_found": len(pdfs)})
            for pdf_url in pdfs:
                try:
                    record = fetch_result_pdf(
                        pdf_url, session=client, delay_seconds=delay_seconds
                    )
                    record["race_date"] = day.isoformat()
                    record["hippodrome"] = city
                    if append_pdf_archive(record, export_path):
                        report["pdfs_archived"] += 1
                    else:
                        report["pdfs_duplicate"] += 1
                except Exception as exc:
                    report["errors"].append({"city": city, "url": pdf_url, "error": str(exc)})
        except Exception as exc:
            report["errors"].append({"city": city, "url": city_url, "error": f"{type(exc).__name__}: {exc}"})
    return report


def archive_date_range(start_date: date, end_date: date, export_path: str,
                       delay_seconds: float = 12.0, max_days: int | None = None):
    """Backfill an inclusive date range in order; each PDF is committed as it arrives."""
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    total_days = (end_date - start_date).days + 1
    if max_days is not None:
        if max_days < 1:
            raise ValueError("max_days must be at least 1")
        total_days = min(total_days, max_days)
    client = requests.Session()
    client.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "tr-TR,tr;q=0.9"})
    reports = []
    for offset in range(total_days):
        day = start_date + timedelta(days=offset)
        reports.append(archive_date(day, export_path, delay_seconds, client))
    return {
        "start_date": start_date.isoformat(),
        "end_date_requested": end_date.isoformat(),
        "end_date_processed": (start_date + timedelta(days=total_days - 1)).isoformat(),
        "days_processed": total_days,
        "days_remaining": (end_date - (start_date + timedelta(days=total_days - 1))).days,
        "totals": {
            "venues_discovered": sum(x["venues_discovered"] for x in reports),
            "pdfs_found": sum(x["pdfs_found"] for x in reports),
            "pdfs_archived": sum(x["pdfs_archived"] for x in reports),
            "pdfs_duplicate": sum(x["pdfs_duplicate"] for x in reports),
            "errors": sum(len(x["errors"]) for x in reports),
        },
        "daily_reports": reports,
    }


def archive_recent_days(days_back, export_path, delay_seconds=12.0):
    today = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    return archive_date_range(today - timedelta(days=max(0, days_back)), today,
                              export_path, delay_seconds)
