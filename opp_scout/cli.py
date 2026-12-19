from __future__ import annotations

import argparse
import csv
import sys
import urllib.error
from pathlib import Path

from .calendar_export import build_ics
from .config import get_feeds_path, get_flask_config
from .db import (
    VALID_BOOKMARK_STATUSES,
    VALID_CATEGORIES,
    init_db,
    run_named_query,
    search_opportunities,
    seed_demo_data,
    set_bookmark,
    upsert_opportunity,
)
from .ingestor import fetch_feed_records, load_feed_configs


def _print_table(headers: list[str], rows: list[list[object]]) -> None:
    if not rows:
        print("  (no records found)")
        return
    str_rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in str_rows)) for i, h in enumerate(headers)]
    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in widths) + " |"
    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for r in str_rows:
        print(fmt.format(*r))
    print(sep)


def cmd_init(args: argparse.Namespace) -> int:
    path = init_db(args.db)
    print(f"Initialized Opportunity Scout SQLite + FTS5 database at: {path}")
    return 0


def cmd_seed(args: argparse.Namespace) -> int:
    count = seed_demo_data(args.db)
    if count:
        print(f"Seeded {count} upcoming hackathons, grants, scholarships & fellowships.")
    else:
        print("Database already contains opportunities; skipping seed.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    feeds = load_feed_configs(Path(args.feeds) if args.feeds else get_feeds_path())
    enabled = [f for f in feeds if f.get("enabled", True)]
    if not enabled:
        print("No enabled feeds found in feeds.json.")
        return 0
    total = 0
    for feed in enabled:
        try:
            records = fetch_feed_records(feed)
            for rec in records:
                upsert_opportunity(
                    rec,
                    source_name=feed.get("name", "Public Feed"),
                    feed_type=feed.get("feed_type", "rss"),
                    feed_url=feed.get("url", ""),
                    db_path=args.db,
                )
            total += len(records)
            print(f"  [ok] {feed.get('name')}: ingested {len(records)} items")
        except (urllib.error.URLError, ValueError, OSError) as exc:
            print(f"  [warn] {feed.get('name')}: skipped ({exc})", file=sys.stderr)
    print(f"Sync complete. Processed {total} feed items (deduplicated via fingerprint).")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    rows = search_opportunities(
        query=args.query,
        category=args.category,
        remote_only=args.remote,
        include_expired=args.include_expired,
        max_days=args.days,
        limit=args.limit,
        db_path=args.db,
    )
    print("\n=== Matching UK Opportunities (SQLite FTS5 Search) ===")
    _print_table(
        ["ID", "Category", "Title", "Location", "Award", "Deadline", "Days Left", "Saved"],
        [
            [
                r["id"],
                r["category"],
                r["title"][:32],
                r["location"][:22],
                (f"£{r['prize_amount']:,.0f}" if r["currency"] == "GBP" else f"${r['prize_amount']:,.0f}") if r["prize_amount"] else "-",
                r["deadline_date"],
                f"{r['days_remaining']}d ({r['urgency']})",
                r["bookmark_status"] or "-",
            ]
            for r in rows
        ],
    )
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    opp_id = upsert_opportunity(
        {
            "title": args.title,
            "organization": args.org,
            "category": args.category,
            "prize_amount": args.prize,
            "deadline_date": args.deadline,
            "is_remote": not args.in_person,
            "location": args.location,
            "eligibility": args.eligibility,
            "url": args.url,
            "description": args.description,
            "tags": tags,
        },
        db_path=args.db,
    )
    print(f"Saved opportunity #{opp_id}: {args.title} (deadline {args.deadline})")
    return 0


def cmd_bookmark(args: argparse.Namespace) -> int:
    set_bookmark(args.id, status=args.status, notes=args.notes, db_path=args.db)
    print(f"Updated bookmark for opportunity #{args.id} -> {args.status}")
    return 0


def cmd_funding(args: argparse.Namespace) -> int:
    rows = run_named_query("funding_by_category", args.db)
    print("\n=== Active UK Funding & Prize Pool by Category (SQL Analytics) ===")
    _print_table(
        ["Category", "Open Count", "Total Pool", "Avg Award", "Top Award"],
        [
            [
                r["category"],
                r["open_opportunities"],
                f"£{r['total_funding_pool']:,.0f}",
                f"£{r['avg_award']:,.0f}",
                f"£{r['top_award']:,.0f}",
            ]
            for r in rows
        ],
    )
    return 0


def cmd_export_ics(args: argparse.Namespace) -> int:
    rows = search_opportunities(
        category=args.category,
        bookmarked_only=args.bookmarked_only,
        include_expired=False,
        limit=200,
        db_path=args.db,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_ics(rows), encoding="utf-8")
    print(f"Exported {len(rows)} deadlines to iCalendar file: {out}")
    return 0


def cmd_export_csv(args: argparse.Namespace) -> int:
    rows = search_opportunities(include_expired=args.include_expired, limit=500, db_path=args.db)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "id", "title", "organization", "category", "prize_amount", "currency",
        "deadline_date", "days_remaining", "urgency", "location", "eligibility",
        "bookmark_status", "tag_list", "url",
    ]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})
    print(f"Exported {len(rows)} opportunities to {out}")
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    from .web import create_app

    host, port, debug = get_flask_config()
    if args.host:
        host = args.host
    if args.port:
        port = args.port
    app = create_app(args.db)
    print(f"Starting Hackathon, Grant & Scholarship Scout on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="opp_scout",
        description="Hackathon, Grant & Scholarship Scout (Python + SQLite FTS5 + .ics Calendar Export)",
    )
    parser.add_argument("--db", default=None, help="Optional path to SQLite database.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialize SQLite schema, FTS5 index, and views.").set_defaults(func=cmd_init)
    sub.add_parser("seed", help="Seed sample upcoming opportunities.").set_defaults(func=cmd_seed)

    p_sync = sub.add_parser("sync", help="Fetch enabled public RSS/JSON feeds from feeds.json.")
    p_sync.add_argument("--feeds", default=None, help="Optional path to feeds.json.")
    p_sync.set_defaults(func=cmd_sync)

    p_search = sub.add_parser("search", help="Full-text search and filter opportunities.")
    p_search.add_argument("query", nargs="?", default=None, help="FTS5 keyword query (e.g. 'python sql').")
    p_search.add_argument("--category", choices=VALID_CATEGORIES, default=None)
    p_search.add_argument("--days", type=int, default=None, help="Only deadlines within N days.")
    p_search.add_argument("--remote", action="store_true")
    p_search.add_argument("--include-expired", action="store_true")
    p_search.add_argument("--limit", type=int, default=30)
    p_search.set_defaults(func=cmd_search)

    p_add = sub.add_parser("add", help="Manually add a hackathon, grant, or scholarship.")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--org", default="Community")
    p_add.add_argument("--category", choices=VALID_CATEGORIES, default="hackathon")
    p_add.add_argument("--prize", type=float, default=0.0)
    p_add.add_argument("--deadline", required=True, help="ISO deadline date YYYY-MM-DD.")
    p_add.add_argument("--location", default="UK / Online")
    p_add.add_argument("--eligibility", default="Open to UK applicants")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--description", default="")
    p_add.add_argument("--tags", default="")
    p_add.add_argument("--in-person", action="store_true")
    p_add.set_defaults(func=cmd_add)

    p_bm = sub.add_parser("bookmark", help="Bookmark or update application status for an opportunity.")
    p_bm.add_argument("id", type=int)
    p_bm.add_argument("--status", choices=VALID_BOOKMARK_STATUSES, default="bookmarked")
    p_bm.add_argument("--notes", default="")
    p_bm.set_defaults(func=cmd_bookmark)

    sub.add_parser("funding", help="Show active funding/prize pools by category.").set_defaults(func=cmd_funding)

    p_ics = sub.add_parser("export-ics", help="Export upcoming deadlines to an .ics calendar file.")
    p_ics.add_argument("--out", default="exports/deadlines.ics")
    p_ics.add_argument("--category", choices=VALID_CATEGORIES, default=None)
    p_ics.add_argument("--bookmarked-only", action="store_true")
    p_ics.set_defaults(func=cmd_export_ics)

    p_csv = sub.add_parser("export-csv", help="Export opportunities to CSV.")
    p_csv.add_argument("--out", default="exports/opportunities.csv")
    p_csv.add_argument("--include-expired", action="store_true")
    p_csv.set_defaults(func=cmd_export_csv)

    p_web = sub.add_parser("web", help="Launch the Flask web dashboard.")
    p_web.add_argument("--host", default=None)
    p_web.add_argument("--port", type=int, default=None)
    p_web.set_defaults(func=cmd_web)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
