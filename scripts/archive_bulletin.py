"""Capture today's public GanyanMetrik bulletin rankings before the races.

Usage: python scripts/archive_bulletin.py [--date YYYY-MM-DD] [--export data/ganyanmetrik-bulletin.jsonl]
Prints a JSON report; exits 0 even when nothing is public yet.
"""
import argparse
import json

from tjk.ganyanmetrik_bulletin import capture_today

parser = argparse.ArgumentParser()
parser.add_argument("--date")
parser.add_argument("--export", default="data/ganyanmetrik-bulletin.jsonl")
parser.add_argument("--delay", type=float, default=3.0)
args = parser.parse_args()
print(json.dumps(capture_today(args.export, args.date, args.delay), ensure_ascii=False, indent=2))
