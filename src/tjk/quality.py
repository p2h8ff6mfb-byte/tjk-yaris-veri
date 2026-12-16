"""Basic validation helpers for normalized race records."""
from datetime import date

def validate_race_record(record: dict) -> list[str]:
    issues: list[str] = []
    for field in ("race_date", "hippodrome", "race_number", "distance_m", "surface"):
        if record.get(field) in (None, ""):
            issues.append(f"missing:{field}")
    if record.get("distance_m") is not None and int(record["distance_m"]) <= 0:
        issues.append("invalid:distance_m")
    race_date = record.get("race_date")
    if isinstance(race_date, str):
        try:
            date.fromisoformat(race_date)
        except ValueError:
            issues.append("invalid:race_date")
    return issues
