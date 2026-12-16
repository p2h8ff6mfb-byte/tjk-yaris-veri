"""Operational CLI for the TJK data platform."""
import argparse
import json
from .config import get_settings
from .collector import TJKCollector, save_snapshots

def main() -> int:
    parser = argparse.ArgumentParser(description="TJK racing data platform")
    parser.add_argument("command", choices=["check-config", "audit-sources"])
    parser.add_argument("--delay", type=float, default=2.0, help="Seconds between TJK requests (minimum 1)")
    args = parser.parse_args()
    settings = get_settings()
    if args.command == "check-config":
        print(f"TJK base URL: {settings.tjk_base_url}")
        print(f"Database configured: {'yes' if settings.database_url else 'no'}")
        return 0
    if args.command == "audit-sources":
        report = TJKCollector(settings.tjk_base_url, delay_seconds=args.delay).audit()
        public_report = [{k: v for k, v in item.items() if k != "html"} for item in report]
        print(json.dumps(public_report, ensure_ascii=False, indent=2))
        saved = save_snapshots(report, settings.database_url)
        print(f"\nRaw snapshots newly saved: {saved}")
        return 0 if all(x.get("ok") for x in report) else 2
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
