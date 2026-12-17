"""Operational CLI for TJK data collection."""
import argparse
import json
import requests
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .config import get_settings
from .collector import TJKCollector, save_snapshots, save_race_winners, normalize_race_winner
from .sources import SOURCES, source_url
from .pagination import describe_controls
from .pdf_archive import fetch_result_pdf, append_pdf_archive
from .daily_archive import archive_date, archive_recent_days, archive_date_range
from .secondary_archive import VENUES, fetch_results, append_records, fetch_horse_profile, append_profiles
from .ganyanmetrik_archive import fetch_results_index, fetch_result_day, fetch_profile as fetch_ganyan_profile, append_profiles as append_ganyan_profiles, append_workout_rows, select_backfill_pages
from .pegadrom_archive import fetch_page as fetch_pegadrom_page, fetch_profile as fetch_pegadrom_profile, parse_profile_links, append_profiles as append_pegadrom_profiles, append_workout_rows as append_pegadrom_workouts, select_profiles_for_refresh, parse_galop_page_links, parse_galop_page, append_galop_records


def parse_tjk_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must be DD/MM/YYYY") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="TJK racing data platform")
    parser.add_argument("command", choices=["check-config", "audit-sources", "inspect-pagination", "crawl-races", "crawl-source", "workouts", "archive-results-pdf", "archive-results-day", "archive-results-mirror", "archive-ganyanmetrik", "archive-pegadrom"])
    parser.add_argument("--delay", type=float, default=12.0)
    parser.add_argument("--retry-rate-limits", action="store_true", help="Wait and retry TJK HTTP 429 responses instead of failing fast")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in seconds")
    parser.add_argument("--horse", help="Horse name for TJK workout search")
    parser.add_argument("--source", help="TJK source key, e.g. horse_query or workout_stats")
    parser.add_argument("--url", help="Exact official TJK daily-results PDF URL")
    parser.add_argument("--profile-delay", type=float, default=0.5, help="Delay between third-party horse profile requests")
    parser.add_argument("--max-profiles", type=int, default=100, help="Maximum new horse profiles to fetch in one mirror batch")\n    parser.add_argument("--max-galop-pages", type=int, default=50, help="Maximum Pegadrom race-specific galop pages to fetch per run")
    parser.add_argument("--backfill", action="store_true", help="Automatically process oldest unarchived GanyanMetrik result dates first")
    parser.add_argument("--date", help="One date as DD/MM/YYYY")
    parser.add_argument("--start-date", help="Inclusive historical backfill start date DD/MM/YYYY")
    parser.add_argument("--end-date", help="Inclusive historical backfill end date DD/MM/YYYY")
    parser.add_argument("--max-days", type=int, help="Maximum consecutive dates to process in a range run")
    parser.add_argument("--days-back", type=int, default=0, help="Also archive N previous dates")
    parser.add_argument("--max-pages", type=int, default=30, help="Maximum consecutive TJK pages to collect")
    parser.add_argument("--export", default="tjk-race-archive.jsonl", help="JSONL archive output path")
    args = parser.parse_args()
    settings = get_settings()
    collector = TJKCollector(settings.tjk_base_url, timeout=args.timeout, delay_seconds=args.delay, retry_rate_limits=args.retry_rate_limits)
    if args.command == "check-config":
        print(f"TJK base URL: {settings.tjk_base_url}")
        print(f"Database configured: {'yes' if settings.database_url else 'no'}")
        return 0
    if args.command == "audit-sources":
        report = collector.audit()
        print(json.dumps([{k:v for k,v in x.items() if k != "html"} for x in report], ensure_ascii=False, indent=2))
        print(f"Raw snapshots newly saved: {save_snapshots(report, settings.database_url)}")
        return 0 if all(x.get("ok") for x in report) else 2
    if args.command == "inspect-pagination":
        report = []
        for key in ("race_query", "horse_query", "workout_stats"):
            source = next(item for item in SOURCES if item.key == key)
            try:
                page = collector.fetch(source_url(settings.tjk_base_url, source))
                report.append({"source": source.key, "url": page["url"],
                               "table_count": page["table_count"],
                               "record_count": len(collector.table_records(page)),
                               "controls": describe_controls(page["html"]),
                               "data_rows_probe": collector.probe_data_rows(source, page["html"], page["url"]) if key == "race_query" else None})
            except Exception as exc:
                report.append({"source": key, "error": f"{type(exc).__name__}: {exc}"})
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.command == "crawl-races":
        start_page = 1
        try:
            with open(args.export, "r", encoding="utf-8") as existing:
                for line in existing:
                    try:
                        start_page = max(start_page, int(json.loads(line).get("page_number", 0)) + 1)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
        except FileNotFoundError:
            pass
        pages = collector.crawl_source("race_query", max_pages=args.max_pages, start_page=start_page)
        count = save_snapshots(pages, settings.database_url)
        exported = 0
        duplicates = 0
        seen = set()
        try:
            with open(args.export, "r", encoding="utf-8") as existing:
                for line in existing:
                    try:
                        item = json.loads(line)
                        seen.add((item.get("page_sha256"), item.get("row_index")))
                    except (json.JSONDecodeError, TypeError):
                        continue
        except FileNotFoundError:
            pass
        with open(args.export, "a", encoding="utf-8") as archive:
            for page in pages:
                for row_index, record in enumerate(page.get("records", [])):
                    key = (page["sha256"], row_index)
                    if key in seen:
                        duplicates += 1
                        continue
                    normalized = normalize_race_winner(record)
                    if normalized and normalized.get("race_date"):
                        normalized["race_date"] = normalized["race_date"].isoformat()
                    archive.write(json.dumps({"source": page["source"], "page_url": page["url"],
                                              "page_sha256": page["sha256"], "page_number": page["page_number"], "row_index": row_index,
                                              "raw": record, "normalized": normalized},
                                             ensure_ascii=False, default=str) + "\n")
                    exported += 1
        print(json.dumps({"pages_fetched": len(pages),
                          "records_seen": sum(len(p["records"]) for p in pages),
                          "records_exported": exported, "duplicate_records_skipped": duplicates, "export_file": args.export,
                          "snapshots_saved": count,
                          "normalized_winners_upserted": save_race_winners(pages, settings.database_url),
                          "database_configured": bool(settings.database_url),
                          "page_hashes": [p["sha256"] for p in pages],
                          "pagination_errors": [p["pagination_error"] for p in pages if p.get("pagination_error")]}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "crawl-source":
        if not args.source:
            parser.error("crawl-source requires --source")
        start_page = 1
        try:
            with open(args.export, "r", encoding="utf-8") as existing:
                for line in existing:
                    try:
                        start_page = max(start_page, int(json.loads(line).get("page_number", 0)) + 1)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
        except FileNotFoundError:
            pass
        pages = collector.crawl_source(args.source, max_pages=args.max_pages, start_page=start_page)
        snapshots_saved = save_snapshots(pages, settings.database_url)
        exported = duplicates = 0
        seen = set()
        try:
            with open(args.export, "r", encoding="utf-8") as existing:
                for line in existing:
                    try:
                        item = json.loads(line)
                        seen.add((item.get("page_sha256"), item.get("row_index")))
                    except (json.JSONDecodeError, TypeError):
                        continue
        except FileNotFoundError:
            pass
        with open(args.export, "a", encoding="utf-8") as archive:
            for page in pages:
                for row_index, record in enumerate(page.get("records", [])):
                    key = (page["sha256"], row_index)
                    if key in seen:
                        duplicates += 1
                        continue
                    archive.write(json.dumps({
                        "source": page["source"], "page_url": page["url"],
                        "page_sha256": page["sha256"], "page_number": page["page_number"], "row_index": row_index,
                        "record": record,
                    }, ensure_ascii=False, default=str) + "\n")
                    exported += 1
        print(json.dumps({
            "source": args.source, "start_page": start_page,
            "end_page": pages[-1]["page_number"] if pages else None,
            "pages_fetched": len(pages),
            "records_seen": sum(len(p.get("records", [])) for p in pages),
            "records_exported": exported, "duplicate_records_skipped": duplicates,
            "snapshots_saved": snapshots_saved, "database_configured": bool(settings.database_url),
            "pagination_errors": [p["pagination_error"] for p in pages if p.get("pagination_error")],
            "pagination_diagnostics": [p.get("pagination_controls") for p in pages],
            "export_file": args.export,
        }, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.command == "archive-results-mirror":
        if args.start_date or args.end_date:
            if not (args.start_date and args.end_date):
                parser.error("archive-results-mirror requires both --start-date and --end-date")
            start_day, end_day = parse_tjk_date(args.start_date), parse_tjk_date(args.end_date)
        elif args.date:
            start_day = end_day = parse_tjk_date(args.date)
        else:
            parser.error("archive-results-mirror requires --date or a --start-date/--end-date range")
        if end_day < start_day:
            parser.error("--end-date must be on or after --start-date")
        days = [start_day + timedelta(days=i) for i in range((end_day - start_day).days + 1)]
        if args.max_days and len(days) > args.max_days:
            parser.error(f"Requested {len(days)} days exceeds --max-days={args.max_days}")
        report = {"source": "tjkbulten_secondary_public_archive",
                  "start_date": start_day.isoformat(), "end_date": end_day.isoformat(),
                  "days_processed": len(days), "venues": [], "records_seen": 0,
                  "records_exported": 0, "horse_profiles_seen": 0,
                  "horse_profiles_added": 0, "errors": []}
        profile_export = args.export.replace(".jsonl", "-horses.jsonl")
        horse_urls = {}
        mirror_session = requests.Session()
        for day in days:
            for slug in VENUES:
                try:
                    result = fetch_results(day, slug, session=mirror_session,
                                           delay_seconds=args.delay, timeout=args.timeout)
                    added = append_records(result["records"], args.export)
                    report["records_seen"] += result["records_seen"]
                    report["records_exported"] += added
                    for row in result["records"]:
                        if row.get("horse_profile_url"):
                            horse_urls[row["horse_profile_url"]] = True
                    report["venues"].append({"date": day.isoformat(), "venue": result["venue"],
                                             "records_seen": result["records_seen"], "records_added": added})
                except Exception as exc:
                    report["errors"].append({"date": day.isoformat(), "venue": slug,
                                             "error": f"{type(exc).__name__}: {exc}"})
        # Resume profile enrichment in bounded batches. Existing URLs are not
        # fetched again on every daily run; the next run continues the backlog.
        known_profile_urls = set()
        profile_path = __import__("pathlib").Path(profile_export)
        if profile_path.exists():
            with profile_path.open(encoding="utf-8") as existing:
                for line in existing:
                    try:
                        known_profile_urls.add(json.loads(line).get("source_url"))
                    except (json.JSONDecodeError, AttributeError):
                        continue
        pending_urls = [url for url in horse_urls if url not in known_profile_urls]
        report["horse_profile_candidates"] = len(horse_urls)
        report["horse_profiles_already_archived"] = len(horse_urls) - len(pending_urls)
        limit = max(0, args.max_profiles)
        batch_urls = pending_urls[:limit]
        report["horse_profiles_deferred"] = max(0, len(pending_urls) - len(batch_urls))
        profiles = []
        for horse_url in batch_urls:
            try:
                profile = fetch_horse_profile(horse_url, session=mirror_session,
                                               delay_seconds=args.delay, timeout=args.timeout)
                profile["snapshot_date"] = end_day.isoformat()
                profiles.append(profile)
            except Exception as exc:
                report["errors"].append({"horse_profile": horse_url,
                                         "error": f"{type(exc).__name__}: {exc}"})
        report["horse_profiles_attempted"] = len(batch_urls)
        report["horse_profiles_seen"] = len(profiles)
        report["horse_profiles_added"] = append_profiles(profiles, profile_export)
        report["horse_profile_export"] = profile_export
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["records_exported"] or not report["errors"] else 2

    if args.command == "archive-ganyanmetrik":
        if args.backfill and not args.start_date and not args.end_date and not args.date:
            end_day = datetime.now(ZoneInfo("Europe/Istanbul")).date()
            start_day = end_day - timedelta(days=max(1, args.max_days or 7) - 1)
        elif args.start_date or args.end_date:
            if not (args.start_date and args.end_date):
                parser.error("archive-ganyanmetrik requires both --start-date and --end-date")
            start_day, end_day = parse_tjk_date(args.start_date), parse_tjk_date(args.end_date)
        elif args.date:
            start_day = end_day = parse_tjk_date(args.date)
        else:
            parser.error("archive-ganyanmetrik requires --date or a --start-date/--end-date range")
        if end_day < start_day:
            parser.error("--end-date must be on or after --start-date")
        if args.max_days and (end_day - start_day).days + 1 > args.max_days:
            parser.error(f"Requested {(end_day - start_day).days + 1} days exceeds --max-days={args.max_days}")
        start_key, end_key = start_day.isoformat(), end_day.isoformat()
        report = {"source": "ganyanmetrik_public_horse_history_and_workout_archive",
                  "start_date": start_key, "end_date": end_key,
                  "result_pages_seen": 0, "result_pages_added": 0,
                  "horse_profile_candidates": 0, "horse_profiles_attempted": 0,
                  "horse_profiles_deferred": 0, "horse_profiles_seen": 0,
                  "horse_profiles_added": 0, "workout_tables_seen": 0, "errors": []}
        result_export = args.export
        profile_export = args.export.replace(".jsonl", "-horses.jsonl")
        try:
            ganyan_session = requests.Session()
            index = fetch_results_index(session=ganyan_session)
            if args.backfill:
                archived_urls = set()
                result_path = __import__("pathlib").Path(result_export)
                if result_path.exists():
                    with result_path.open(encoding="utf-8") as existing:
                        for line in existing:
                            try:
                                archived_urls.add(json.loads(line).get("source_url"))
                            except (json.JSONDecodeError, AttributeError):
                                continue
                day_pages = select_backfill_pages(index, archived_urls, args.max_days or 7)
                report["backfill_mode"] = "oldest_unarchived_then_recent_refresh"
                report["selected_dates"] = sorted({item["race_date"] for item in day_pages})
            else:
                day_pages = [item for item in index if start_key <= item["race_date"] <= end_key]
                report["backfill_mode"] = "explicit_date_range"
            report["result_pages_seen"] = len(day_pages)
            result_rows, horse_urls = [], {}
            for item in day_pages:
                try:
                    page = fetch_result_day(item["source_url"], session=ganyan_session)
                    result_rows.append(page)
                    for horse in page["horses"]:
                        horse_urls[horse["horse_profile_url"]] = horse["horse_name"]
                except Exception as exc:
                    report["errors"].append({"result_page": item["source_url"],
                                             "error": f"{type(exc).__name__}: {exc}"})
            report["result_pages_added"] = append_ganyan_profiles(result_rows, result_export)
            latest_snapshot = {}
            profile_path = __import__("pathlib").Path(profile_export)
            if profile_path.exists():
                with profile_path.open(encoding="utf-8") as existing:
                    for line in existing:
                        try:
                            saved = json.loads(line)
                            url, stamp = saved.get("source_url"), saved.get("snapshot_date")
                            if url and stamp and (url not in latest_snapshot or stamp > latest_snapshot[url]):
                                latest_snapshot[url] = stamp
                        except (json.JSONDecodeError, AttributeError):
                            continue
            refresh_before = (end_day - timedelta(days=7)).isoformat()
            pending = [url for url in horse_urls if latest_snapshot.get(url, "0000-00-00") <= refresh_before]
            batch = pending[:max(0, args.max_profiles)]
            report["horse_profile_candidates"] = len(horse_urls)
            report["horse_profiles_due"] = len(pending)
            report["horse_profiles_deferred"] = max(0, len(pending) - len(batch))
            profiles = []
            for url in batch:
                try:
                    profile = fetch_ganyan_profile(url, session=ganyan_session,
                                                   delay_seconds=args.profile_delay, timeout=int(args.timeout))
                    profile["horse_name"] = profile.get("horse_name") or horse_urls[url]
                    profile["snapshot_date"] = end_key
                    profiles.append(profile)
                    report["workout_tables_seen"] += sum(1 for table in profile.get("tables", [])
                                                          if table.get("kind") == "workouts")
                except Exception as exc:
                    report["errors"].append({"horse_profile": url,
                                             "error": f"{type(exc).__name__}: {exc}"})
            report["horse_profiles_attempted"] = len(batch)
            report["horse_profiles_seen"] = len(profiles)
            report["horse_profiles_added"] = append_ganyan_profiles(profiles, profile_export)
            workout_export = args.export.replace(".jsonl", "-workouts.jsonl")
            report["workout_rows_added"] = append_workout_rows(profiles, workout_export)
            report["profile_export"] = profile_export
            report["workout_export"] = workout_export
        except Exception as exc:
            report["errors"].append({"index": f"{type(exc).__name__}: {exc}"})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if not report["errors"] or report["result_pages_added"] or report["horse_profiles_added"] else 2
    if args.command == "archive-pegadrom":
        from pathlib import Path
        snapshot = datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat()
        report = {"source": "pegadrom_third_party_profiles_and_workouts",
                  "snapshot_date": snapshot, "index_pages_seen": 0,
                  "profile_candidates": 0, "profiles_attempted": 0,
                  "profiles_deferred": 0, "profiles_seen": 0,
                  "profiles_added": 0, "workout_rows_added": 0, "errors": []}
        profile_export = args.export.replace(".jsonl", "-horses.jsonl")
        workout_export = args.export.replace(".jsonl", "-workouts.jsonl")
        session = requests.Session()
        discovered = set()
        for index_url in ("https://www.pegadrom.com/yarislar", "https://www.pegadrom.com/atlar"):
            try:
                html = fetch_pegadrom_page(index_url, session=session,
                                           delay_seconds=args.profile_delay, timeout=int(args.timeout))
                report["index_pages_seen"] += 1
                discovered.update(parse_profile_links(html, index_url))
            except Exception as exc:
                report["errors"].append({"index_url": index_url,
                                         "error": f"{type(exc).__name__}: {exc}"})
        latest_snapshot = {}
        path = Path(profile_export)
        if path.exists():
            with path.open(encoding="utf-8") as existing:
                for line in existing:
                    try:
                        saved = json.loads(line)
                        url, stamp = saved.get("source_url"), saved.get("snapshot_date")
                        if url and stamp and (url not in latest_snapshot or stamp > latest_snapshot[url]):
                            latest_snapshot[url] = stamp
                    except (json.JSONDecodeError, AttributeError):
                        continue
        pending = select_profiles_for_refresh(
            discovered, latest_snapshot, datetime.strptime(snapshot, "%Y-%m-%d").date(), refresh_days=7)
        batch = pending[:max(0, args.max_profiles)]
        report["profile_candidates"] = len(discovered)
        report["profiles_due"] = len(pending)
        report["profiles_already_archived"] = len(discovered) - len(pending)
        report["profiles_deferred"] = max(0, len(pending) - len(batch))
        profiles = []
        for url in batch:
            try:
                profile = fetch_pegadrom_profile(url, session=session,
                                                 delay_seconds=args.profile_delay, timeout=int(args.timeout))
                profile["snapshot_date"] = snapshot
                profiles.append(profile)
            except Exception as exc:
                report["errors"].append({"profile_url": url,
                                         "error": f"{type(exc).__name__}: {exc}"})
        report["profiles_attempted"] = len(batch)
        report["profiles_seen"] = len(profiles)
        report["profiles_added"] = append_pegadrom_profiles(profiles, profile_export)
        report["profile_workout_rows_added"] = append_pegadrom_workouts(profiles, workout_export)
        # The dedicated daily galop pages contain more complete runner-level
        # records (workout date, distance, splits, track, condition, effort).
        galop_export = args.export.replace(".jsonl", "-galops.jsonl")
        galop_urls = []
        try:
            index_html = fetch_pegadrom_page("https://www.pegadrom.com/galoplar",
                                             session=session, delay_seconds=args.profile_delay,
                                             timeout=int(args.timeout))
            galop_urls = parse_galop_page_links(index_html)
        except Exception as exc:
            report["errors"].append({"galop_index": "https://www.pegadrom.com/galoplar",
                                     "error": f"{type(exc).__name__}: {exc}"})
        report["galop_page_candidates"] = len(galop_urls)
        galop_records = []
        for galop_url in galop_urls[:max(0, args.max_galop_pages)]:
            try:
                html = fetch_pegadrom_page(galop_url, session=session,
                                           delay_seconds=args.profile_delay, timeout=int(args.timeout))
                galop_records.extend(parse_galop_page(html, galop_url))
            except Exception as exc:
                report["errors"].append({"galop_url": galop_url,
                                         "error": f"{type(exc).__name__}: {exc}"})
        report["galop_pages_attempted"] = min(len(galop_urls), max(0, args.max_galop_pages))
        report["galop_records_seen"] = len(galop_records)
        report["galop_rows_added"] = append_galop_records(galop_records, galop_export)
        report["profile_workout_export"] = workout_export
        report["galop_export"] = galop_export
        report["profile_export"] = profile_export
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if profiles or not report["errors"] else 2
    if args.command == "archive-results-day":
        if args.start_date or args.end_date:
            if not (args.start_date and args.end_date):
                parser.error("--start-date and --end-date must be supplied together")
            start_day, end_day = parse_tjk_date(args.start_date), parse_tjk_date(args.end_date)
            report = archive_date_range(start_day, end_day, args.export, args.delay, args.max_days)
        elif args.days_back:
            report = archive_recent_days(args.days_back, args.export, args.delay)
        else:
            day = parse_tjk_date(args.date) if args.date else datetime.now(ZoneInfo("Europe/Istanbul")).date()
            report = [archive_date(day, args.export, args.delay)]
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    if args.command == "archive-results-pdf":
        if not args.url:
            parser.error("archive-results-pdf requires --url")
        record = fetch_result_pdf(args.url, delay_seconds=args.delay)
        added = append_pdf_archive(record, args.export)
        print(json.dumps({"source": record["source"], "source_url": record["source_url"],
                          "page_count": record["page_count"], "sha256": record["sha256"],
                          "text_characters": len(record["text"]), "new_document_archived": added,
                          "export_file": args.export}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "workouts":
        if not args.horse:
            parser.error("workouts command requires --horse")
        item = collector.workouts_for_horse(args.horse)
        print(json.dumps({k:v for k,v in item.items() if k != "html"}, ensure_ascii=False, indent=2))
        print(f"Raw snapshots newly saved: {save_snapshots([item], settings.database_url)}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
