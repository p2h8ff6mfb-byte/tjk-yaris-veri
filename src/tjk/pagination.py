"""Discover and follow explicit HTML pagination controls without guessing TJK APIs."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class PageAction:
    method: str
    url: str
    data: dict[str, str]
    label: str


def discover_page_action(html: str, current_url: str) -> PageAction | None:
    """Return a verifiable next-page link or ordinary HTML form submit action.

    JavaScript-only controls are intentionally not guessed; callers can report
    their markup for a browser/network inspection instead.
    """
    soup = BeautifulSoup(html, "html.parser")
    for anchor in soup.find_all("a", href=True):
        label = anchor.get_text(" ", strip=True)
        if any(x in label.casefold() for x in ("sonraki", "daha fazla", "next")):
            target = urljoin(current_url, anchor["href"])
            if urlparse(target).hostname in {"www.tjk.org", "tjk.org"}:
                return PageAction("GET", target, {}, label)

    for form in soup.find_all("form"):
        buttons = form.find_all(["button", "input"])
        for button in buttons:
            label = " ".join(x for x in (
                button.get_text(" ", strip=True), button.get("value", ""),
                button.get("aria-label", "")) if x).strip()
            if not any(x in label.casefold() for x in ("daha fazla", "sonraki", "next")):
                continue
            action = urljoin(current_url, form.get("action") or current_url)
            if urlparse(action).hostname not in {"www.tjk.org", "tjk.org"}:
                continue
            data = {}
            for field in form.find_all(["input", "select", "textarea"]):
                name = field.get("name")
                if not name or field.has_attr("disabled"):
                    continue
                if field.name == "select":
                    option = field.find("option", selected=True) or field.find("option")
                    if option:
                        data[name] = option.get("value", option.get_text(strip=True))
                elif field.get("type", "").casefold() not in {"submit", "button", "file"}:
                    data[name] = field.get("value", "")
            name = button.get("name")
            if name:
                data[name] = button.get("value", label)
            return PageAction((form.get("method") or "GET").upper(), action, data, label)
    return None


def describe_controls(html: str) -> dict[str, Any]:
    """Expose form/button metadata when the site uses a JS/AJAX pager."""
    soup = BeautifulSoup(html, "html.parser")
    forms = []
    for form in soup.find_all("form"):
        forms.append({
            "method": (form.get("method") or "GET").upper(),
            "action": form.get("action") or "",
            "inputs": [
                {"name": x.get("name"), "type": x.get("type", x.name),
                 "value": x.get("value", ""), "id": x.get("id", "")}
                for x in form.find_all(["input", "select", "textarea"])
            ],
            "buttons": [
                {"name": x.get("name"), "value": x.get("value", ""),
                 "text": x.get_text(" ", strip=True), "onclick": x.get("onclick", "")}
                for x in form.find_all(["button", "input"])
            ],
        })
    scripts = []
    for script in soup.find_all("script"):
        source = script.get("src")
        body = script.string or script.get_text(" ", strip=True)
        if source or any(k in body.casefold() for k in ("daha fazla", "pagination", "loadmore", "ajax")):
            scripts.append({"src": source, "relevant_excerpt": body[:4000]})
    return {"forms": forms, "scripts": scripts,
            "next_action_found": discover_page_action(html, "https://www.tjk.org/")}
