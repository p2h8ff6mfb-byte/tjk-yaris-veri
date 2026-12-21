"""Archive yaristayiz.com race-day pages (programs now, results and history by following links).

Usage: python scripts/archive_yaristayiz.py [--export data/yaristayiz-pages.jsonl] [--max-pages 40]
The JSON report is printed and also committed by the workflow (data/yaristayiz-report.json).
"""
import argparse
import json

from tjk.yaristayiz_archive import crawl

parser = argparse.ArgumentParser()
parser.add_argument("--export", default="data/yaristayiz-pages.jsonl")
parser.add_argument("--max-pages", type=int, default=40)
parser.add_argument("--delay", type=float, default=3.0)
parser.add_argument("--backfill-days", type=int, default=0)
args = parser.parse_args()
print(json.dumps(crawl(args.export, args.max_pages, args.delay, backfill_days=args.backfill_days), ensure_ascii=False, indent=2))
