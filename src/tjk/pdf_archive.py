"""Fetch and preserve official TJK daily result PDFs as searchable text archives."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import requests
from pypdf import PdfReader

ALLOWED_HOSTS = {"medya-cdn.tjk.org"}
USER_AGENT = "Mozilla/5.0 (compatible; TJKHistoricalResearch/0.4)"


def validate_pdf_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"Refusing non-official or non-HTTPS TJK PDF URL: {url}")


def extract_result_pdf(pdf_bytes: bytes, url: str) -> dict:
    """Extract every page's text and preserve a checksum for deduplication."""
    validate_pdf_url(url)
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Response is not a PDF document")
    reader = PdfReader(BytesIO(pdf_bytes))
    pages = [(page.extract_text() or "") for page in reader.pages]
    return {
        "source": "tjk_daily_results_pdf",
        "source_url": url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "page_count": len(pages),
        "pages": pages,
        "text": "\n".join(pages),
    }


def fetch_result_pdf(
    url: str,
    timeout: int = 60,
    session: requests.Session | None = None,
    delay_seconds: float = 12.0,
    max_attempts: int = 4,
) -> dict:
    """Fetch an official TJK PDF with conservative pacing and bounded retries."""
    validate_pdf_url(url)
    client = session or requests.Session()
    client.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "application/pdf,*/*",
    })
    for attempt in range(max_attempts):
        last = getattr(client, "_tjk_last_request", 0.0)
        wait = max(0.0, delay_seconds - (time.monotonic() - last))
        if wait:
            time.sleep(wait)
        response = client.get(url, timeout=timeout)
        client._tjk_last_request = time.monotonic()
        if response.status_code == 429:
            if attempt + 1 == max_attempts:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After")
            try:
                pause = max(60.0, float(retry_after)) if retry_after else 90.0 * (attempt + 1)
            except ValueError:
                pause = 90.0 * (attempt + 1)
            time.sleep(min(pause, 600.0))
            continue
        if response.status_code in {500, 502, 503, 504} and attempt + 1 < max_attempts:
            time.sleep(30.0 * (attempt + 1))
            continue
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").casefold()
        if "pdf" not in content_type and not response.content.startswith(b"%PDF-"):
            raise ValueError(f"Expected PDF response, got Content-Type={content_type!r}")
        return extract_result_pdf(response.content, url)
    raise RuntimeError("TJK PDF request retry loop exhausted")


def append_pdf_archive(record: dict, export_path: str) -> bool:
    """Append one PDF record unless the same document checksum is already present."""
    path = Path(export_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = record["sha256"]
    if path.exists():
        with path.open("r", encoding="utf-8") as stream:
            for line in stream:
                try:
                    if json.loads(line).get("sha256") == digest:
                        return False
                except (json.JSONDecodeError, AttributeError):
                    continue
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    return True
