"""Archive next-day race programs (names, jockey, kilo, kulvar) from habergazetesi.com.tr.

Usage: python scripts/archive_program.py [--export data/habergazetesi-programs.jsonl]
"""
import argparse
import json

from tjk.habergazetesi_program import capture_programs

parser = argparse.ArgumentParser()
parser.add_argument("--export", default="data/habergazetesi-programs.jsonl")
parser.add_argument("--max-articles", type=int, default=12)
args = parser.parse_args()
print(json.dumps(capture_programs(args.export, args.max_articles), ensure_ascii=False, indent=2))
