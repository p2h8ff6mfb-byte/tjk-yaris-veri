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
