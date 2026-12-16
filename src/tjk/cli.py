"""Small operational CLI; collection commands will be added after source audits."""
import argparse
from .config import get_settings

def main() -> int:
    parser = argparse.ArgumentParser(description="TJK racing data platform")
    parser.add_argument("command", choices=["check-config"])
    args = parser.parse_args()
    if args.command == "check-config":
        settings = get_settings()
        print(f"TJK base URL: {settings.tjk_base_url}")
        print(f"Database configured: {'yes' if settings.database_url else 'no'}")
        return 0
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
