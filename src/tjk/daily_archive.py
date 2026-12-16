"""Discover official result PDFs from every TJK venue tab."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qs, urlencode
import time
import requests

ROOT = "https://www.tjk.org/TR/YarisSever/Info/Page/GunlukYarisSonuclari"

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
    p = Anchors()
    p.feed(html)
    return p.links

def discover_venues(day, session):
    query = urlencode({"Era": "today", "QueryParameter_Tarih": day.strftime("%d/%m/%Y")})
    url = ROOT + "?" + query
    r = session.get(url, timeout=45, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    venues = {}
    for href, label in links(r.text):
        target = urljoin(ROOT, href)
        parsed = urlparse(target)
        if parsed.hostname == "www.tjk.org" and "SehirId" in parsed.query:
            city = parse_qs(parsed.query).get("SehirAdi", [label])[0]
            venues[target] = city
    return list(venues.items())

def discover_pdfs(city_url, session):
    r = session.get(city_url, timeout=45, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    found = []
    for href, label in links(r.text):
        target = urljoin(city_url, href)
        parsed = urlparse(target)
        if (parsed.scheme == "https" and parsed.hostname == "medya-cdn.tjk.org"
                and parsed.path.lower().endswith(".pdf")
                and ("PDF Sonuçlar" in label or "/TJKPDF/" in parsed.path)):
            found.append(target)
    return list(dict.fromkeys(found))

def archive_date(day, export_path, delay_seconds=3.0, session=None):
    from .pdf_archive import fetch_result_pdf, append_pdf_archive
    client = session or requests.Session()
    venues = discover_venues(day, client)
    report = {"date": day.isoformat(), "venues_discovered": len(venues),
              "pdfs_found": 0, "pdfs_archived": 0, "pdfs_duplicate": 0,
              "venue_reports": [], "errors": []}
    for index, (city_url, city) in enumerate(venues):
        if index:
            time.sleep(delay_seconds)
        try:
            pdfs = discover_pdfs(city_url, client)
            report["venue_reports"].append({"city": city, "pdfs_found": len(pdfs)})
            for pdf_url in pdfs:
                try:
                    record = fetch_result_pdf(pdf_url)
                    record["race_date"] = day.isoformat()
                    record["hippodrome"] = city
                    report["pdfs_found"] += 1
                    if append_pdf_archive(record, export_path):
                        report["pdfs_archived"] += 1
                    else:
                        report["pdfs_duplicate"] += 1
                except Exception as exc:
                    report["errors"].append({"city": city, "url": pdf_url, "error": str(exc)})
        except Exception as exc:
            report["errors"].append({"city": city, "url": city_url, "error": str(exc)})
    return report

def archive_recent_days(days_back, export_path, delay_seconds=3.0):
    today = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    return [archive_date(today - timedelta(days=n), export_path, delay_seconds)
            for n in range(max(0, days_back) + 1)]
