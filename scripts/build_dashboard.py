#!/usr/bin/env python3
"""Build a compact, phone-friendly search index from the archived JSONL files."""
from __future__ import annotations
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from tjk.dashboard_data import aggregate_horse_jockey_stats, aggregate_jockey_stats, flatten_bulletins, flatten_programs

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

def rows(name):
    path = DATA / name
    if not path.exists():
        return
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    yield value
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue

def date_key(value):
    value = str(value or "")
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return value

horses = {}
workouts = defaultdict(list)
for item in rows("ganyanmetrik-results-horses.jsonl"):
    name = str(item.get("horse_name") or "").strip()
    if not name:
        continue
    key = name.casefold()
    horse = horses.setdefault(key, {"name": name, "sources": [], "profile": "", "career": [], "workouts": [], "pedigree": ""})
    horse["sources"].append("GanyanMetrik")
    horse["profile"] = horse["profile"] or item.get("source_url", "")
    horse["pedigree"] = horse["pedigree"] or item.get("pedigree_text", "") or item.get("pedigree", "")
    for table in item.get("tables", []) or []:
        kind = str(table.get("kind", "")).lower()
        target = "workouts" if "work" in kind or "galop" in kind or "idman" in kind else "career"
        for row in table.get("rows", []) or []:
            if isinstance(row, dict):
                horse[target].append(row)

for item in rows("tjk-secondary-results-horses.jsonl"):
    name = str(item.get("horse_name") or "").strip()
    if not name:
        continue
    key = name.casefold()
    horse = horses.setdefault(key, {"name": name, "sources": [], "profile": "", "career": [], "workouts": [], "pedigree": ""})
    horse["sources"].append("TJK Bülten aynası")
    horse["profile"] = horse["profile"] or item.get("source_url", "")
    horse["pedigree"] = horse["pedigree"] or item.get("pedigree_text", "")
    for table in item.get("career_tables", []) or []:
        if isinstance(table, list) and len(table) > 1:
            headers = table[0]
            if isinstance(headers, list):
                for raw in table[1:]:
                    if isinstance(raw, list):
                        horse["career"].append({str(h): str(v) for h, v in zip(headers, raw)})

# Pegadrom profiles contain a separate, useful pedigree and career history.
for item in rows("pegadrom-results-horses.jsonl"):
    name = str(item.get("horse_name") or "").strip()
    if not name:
        continue
    key = name.casefold()
    horse = horses.setdefault(key, {"name": name, "sources": [], "profile": "", "career": [], "workouts": [], "pedigree": ""})
    horse["sources"].append("Pegadrom")
    horse["profile"] = horse["profile"] or item.get("source_url", "")
    horse["pedigree"] = horse["pedigree"] or item.get("pedigree_text", "")
    for table in item.get("tables", []) or []:
        kind = str(table.get("kind", "")).lower()
        target = "workouts" if "work" in kind or "galop" in kind or "idman" in kind else "career"
        for row in table.get("rows", []) or []:
            if isinstance(row, dict):
                horse[target].append(row)

for item in rows("ganyanmetrik-results-workouts.jsonl"):
    name = str(item.get("horse_name") or "").strip()
    if name:
        workouts[name.casefold()].append(item.get("workout", {}))

for item in rows("pegadrom-results-galops.jsonl"):
    name = str(item.get("horse_name") or "").strip()
    if name:
        workouts[name.casefold()].append(item.get("workout") or item.get("galop") or item)

for key, values in workouts.items():
    if key in horses:
        horses[key]["workouts"].extend(v for v in values if isinstance(v, dict))

horse_list = []
for horse in horses.values():
    horse["career"].sort(key=lambda x: date_key(x.get("Tarih") or x.get("Tarih ") or x.get("Tarih/Saat") or x.get("date") or x.get("workout_date")), reverse=True)
    horse["workouts"].sort(key=lambda x: date_key(x.get("Tarih") or x.get("date")), reverse=True)
    horse["career"] = horse["career"][:12]
    horse["workouts"] = horse["workouts"][:12]
    horse["sources"] = sorted(set(horse["sources"]))
    horse_list.append(horse)
horse_list.sort(key=lambda x: x["name"].casefold())

def pick_column(columns, *aliases):
    wanted = {re.sub(r"[^a-z0-9çğıöşü]", "", alias.casefold()) for alias in aliases}
    for header, value in columns.items():
        normalized = re.sub(r"[^a-z0-9çğıöşü]", "", str(header).casefold())
        if normalized in wanted:
            return value
    return ""


races = []
for item in rows("tjk-secondary-results.jsonl"):
    cols = item.get("columns") or {}
    races.append({
        "date": item.get("race_date", ""),
        "venue": item.get("venue", ""),
        "race": item.get("race_number", ""),
        "horse": item.get("horse_name", ""),
        "finish": pick_column(cols, "S", "Sıra", "Sonuç"),
        "jockey": pick_column(cols, "Jokey", "Binici"),
        "weight": pick_column(cols, "Kg", "Kilo", "Ağırlık"),
        "time": pick_column(cols, "Drce", "Derece", "Drce Derece"),
        "odds": pick_column(cols, "Gny", "Ganyan", "Gny Ganyan"),
        "agf": pick_column(cols, "Agf", "AGF"),
        "handicap": pick_column(cols, "Hp", "Hnd", "Hp Hnd", "Handikap"),
        "equipment": pick_column(cols, "Takı", "Aksesuar"),
        "surface": pick_column(cols, "Pist", "Zemin"),
        "race_type": pick_column(cols, "Şart", "Şartlı", "Koşu Türü", "Cins"),
        "age": pick_column(cols, "Yaş"),
        "horse_number": pick_column(cols, "No", "At No"),
        "raw_columns": cols,
        "url": item.get("source_url", ""),
    })
races.sort(key=lambda x: (date_key(x["date"]), str(x["venue"]), str(x["race"])), reverse=True)

# Daily next-day programs (horse, jockey, weight, draw) and pre-race model snapshots.
programs = flatten_programs(rows("habergazetesi-programs.jsonl"))
bulletins = flatten_bulletins(rows("ganyanmetrik-bulletin.jsonl"))
jockey_stats = aggregate_jockey_stats(races)
horse_jockey_stats = aggregate_horse_jockey_stats(races)

index = {
    "generated_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    "counts": {"horses": len(horse_list), "race_rows": len(races), "workout_rows": sum(len(h["workouts"]) for h in horse_list), "program_rows": len(programs), "bulletin_races": len(bulletins), "jockeys": len(jockey_stats), "horse_jockey_pairs": len(horse_jockey_stats), "sources": ["GanyanMetrik", "Pegadrom", "TJK Bülten aynası", "Haber Gazetesi programı", "GanyanMetrik açık bülteni"]},
    "horses": horse_list,
    "races": races,
    "programs": programs,
    "bulletins": bulletins,
    "jockey_stats": jockey_stats,
    "horse_jockey_stats": horse_jockey_stats,
}
out = DATA / "dashboard-index.json"
out.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"Dashboard index: {len(horse_list)} horses, {len(races)} race rows, {index['counts']['workout_rows']} horse workout rows; {out.stat().st_size:,} bytes")
