"""Flatten newly captured daily program and pre-race bulletin snapshots for the mobile index."""
from __future__ import annotations


def _pick(row: dict, *names: str) -> str:
    wanted = {name.casefold().replace(" ", "") for name in names}
    for key, value in row.items():
        if str(key).casefold().replace(" ", "") in wanted and value not in (None, ""):
            return str(value).strip()
    return ""


def flatten_programs(records):
    """Return one searchable record per declared runner, preserving original fields."""
    output = []
    for record in records:
        if not isinstance(record, dict):
            continue
        for race in record.get("races", []) or []:
            if not isinstance(race, dict):
                continue
            for entry in race.get("entries", []) or []:
                if not isinstance(entry, dict):
                    continue
                output.append({
                    "source": record.get("source", "habergazetesi_program_article"),
                    "source_url": record.get("source_url", ""),
                    "captured_at": record.get("captured_at", ""),
                    "published": record.get("published", ""),
                    "date": record.get("race_date", ""),
                    "venue": record.get("venue_slug", ""),
                    "race": race.get("race_number", ""),
                    "time": race.get("time", ""),
                    "distance_m": race.get("distance_m", ""),
                    "race_header": race.get("header_text", ""),
                    "horse_number": _pick(entry, "No", "At No", "Numara"),
                    "horse": _pick(entry, "At", "At Adı", "Safkan"),
                    "jockey": _pick(entry, "Jokey", "Binici"),
                    "weight": _pick(entry, "Kilo", "Kg", "Ağırlık"),
                    "draw": _pick(entry, "Kulvar", "Start", "Start Kulvarı"),
                    "equipment": _pick(entry, "Takı", "Aksesuar"),
                    "raw_fields": entry,
                })
    output.sort(key=lambda x: int(x["race"]) if str(x["race"]).isdigit() else 0)
    output.sort(key=lambda x: (x["date"], x["venue"]), reverse=True)
    return output


def flatten_bulletins(records):
    """Return one record per race snapshot; keep empty/gated rankings visible."""
    output = []
    for record in records:
        if not isinstance(record, dict):
            continue
        for race in record.get("races", []) or []:
            if not isinstance(race, dict):
                continue
            output.append({
                "source": record.get("source", "ganyanmetrik_bulletin_snapshot"),
                "source_url": record.get("source_url", ""),
                "captured_at": record.get("captured_at", ""),
                "date": record.get("race_date", ""),
                "venue": record.get("venue_slug", ""),
                "race": race.get("race_number", ""),
                "time": race.get("time", ""),
                "distance_m": race.get("distance_m", ""),
                "surface": race.get("surface", ""),
                "ranking_top3": race.get("ranking_top3", []) or [],
                "gated": bool(race.get("gated")),
            })
    output.sort(key=lambda x: x["captured_at"], reverse=True)
    output.sort(key=lambda x: int(x["race"]) if str(x["race"]).isdigit() else 0)
    output.sort(key=lambda x: (x["date"], x["venue"]), reverse=True)
    return output


def aggregate_jockey_stats(race_rows):
    """Aggregate archived race starts by jockey, counting each horse/race once."""
    import re

    stats = {}
    seen = set()
    for row in race_rows:
        if not isinstance(row, dict):
            continue
        jockey = str(row.get("jockey") or "").strip()
        horse = str(row.get("horse") or "").strip()
        if not jockey or not horse:
            continue
        key = (str(row.get("date") or ""), str(row.get("venue") or ""),
               str(row.get("race") or ""), horse.casefold(), jockey.casefold())
        if key in seen:
            continue
        seen.add(key)
        item = stats.setdefault(jockey.casefold(), {
            "jockey": jockey, "starts": 0, "wins": 0, "top3": 0, "latest_date": "",
        })
        item["starts"] += 1
        pos = re.match(r"^\s*(\d+)", str(row.get("finish") or ""))
        if pos:
            place = int(pos.group(1))
            if place == 1:
                item["wins"] += 1
            if 1 <= place <= 3:
                item["top3"] += 1
        date = str(row.get("date") or "")
        if date > item["latest_date"]:
            item["latest_date"] = date

    output = []
    for item in stats.values():
        starts = item["starts"]
        item["win_pct"] = round(100 * item["wins"] / starts, 1) if starts else 0.0
        item["top3_pct"] = round(100 * item["top3"] / starts, 1) if starts else 0.0
        output.append(item)
    output.sort(key=lambda x: (x["starts"], x["wins"], x["jockey"].casefold()), reverse=True)
    return output


def aggregate_horse_jockey_stats(race_rows):
    """Measure archived results for each horse/jockey pairing."""
    import re

    pairs = {}
    seen = set()
    for row in race_rows:
        if not isinstance(row, dict):
            continue
        horse = str(row.get("horse") or "").strip()
        jockey = str(row.get("jockey") or "").strip()
        if not horse or not jockey:
            continue
        key = (str(row.get("date") or ""), str(row.get("venue") or ""),
               str(row.get("race") or ""), horse.casefold(), jockey.casefold())
        if key in seen:
            continue
        seen.add(key)
        pair_key = (horse.casefold(), jockey.casefold())
        item = pairs.setdefault(pair_key, {
            "horse": horse, "jockey": jockey, "starts": 0, "wins": 0,
            "top3": 0, "latest_date": "",
        })
        item["starts"] += 1
        pos = re.match(r"^\s*(\d+)", str(row.get("finish") or ""))
        if pos:
            place = int(pos.group(1))
            if place == 1:
                item["wins"] += 1
            if 1 <= place <= 3:
                item["top3"] += 1
        date = str(row.get("date") or "")
        if date > item["latest_date"]:
            item["latest_date"] = date

    output = []
    for item in pairs.values():
        starts = item["starts"]
        item["win_pct"] = round(100 * item["wins"] / starts, 1) if starts else 0.0
        item["top3_pct"] = round(100 * item["top3"] / starts, 1) if starts else 0.0
        output.append(item)
    output.sort(key=lambda x: (x["horse"].casefold(), x["starts"], x["wins"]), reverse=False)
    return output
