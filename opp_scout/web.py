from __future__ import annotations

import csv
import io
import urllib.error
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, render_template, request, url_for

from .calendar_export import build_ics
from .config import PROJECT_ROOT, get_feeds_path
from .db import (
    VALID_BOOKMARK_STATUSES,
    VALID_CATEGORIES,
    get_dashboard_stats,
    init_db,
    load_analytics_queries,
    remove_bookmark,
    run_named_query,
    search_opportunities,
    seed_demo_data,
    set_bookmark,
    upsert_opportunity,
)
from .ingestor import fetch_feed_records, load_feed_configs


def create_app(db_path: str | Path | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(PROJECT_ROOT / "templates"),
        static_folder=str(PROJECT_ROOT / "static"),
    )
    app.config["DB_PATH"] = db_path
    init_db(db_path)

    @app.route("/", methods=["GET"])
    def index():
        db = app.config["DB_PATH"]
        q = request.args.get("q", "").strip() or None
        category = request.args.get("category", "").strip() or None
        remote_only = request.args.get("remote") == "1"
        bookmarked_only = request.args.get("saved") == "1"
        notice = request.args.get("notice", "").strip()

        stats = get_dashboard_stats(db)
        opportunities = search_opportunities(
            query=q,
            category=category,
            remote_only=remote_only,
            bookmarked_only=bookmarked_only,
            db_path=db,
        )
        funding = run_named_query("funding_by_category", db)
        calendar_summary = run_named_query("monthly_deadline_calendar", db)
        saved_pipeline = run_named_query("saved_pipeline", db)
        sql_queries = load_analytics_queries()

        return render_template(
            "index.html",
            stats=stats,
            opportunities=opportunities,
            funding=funding,
            calendar_summary=calendar_summary,
            saved_pipeline=saved_pipeline,
            categories=VALID_CATEGORIES,
            statuses=VALID_BOOKMARK_STATUSES,
            sql_queries=sql_queries,
            filters={
                "q": q or "",
                "category": category or "",
                "remote": remote_only,
                "saved": bookmarked_only,
            },
            notice=notice,
        )

    @app.route("/seed", methods=["POST"])
    def seed_route():
        seed_demo_data(app.config["DB_PATH"])
        return redirect(url_for("index", notice="Loaded sample upcoming hackathons, grants, and scholarships."))

    @app.route("/sync", methods=["POST"])
    def sync_route():
        db = app.config["DB_PATH"]
        feeds = [f for f in load_feed_configs(get_feeds_path()) if f.get("enabled", True)]
        total, errors = 0, 0
        for feed in feeds:
            try:
                records = fetch_feed_records(feed)
                for rec in records:
                    upsert_opportunity(
                        rec,
                        source_name=feed.get("name", "Public Feed"),
                        feed_type=feed.get("feed_type", "rss"),
                        feed_url=feed.get("url", ""),
                        db_path=db,
                    )
                total += len(records)
            except (urllib.error.URLError, ValueError, OSError):
                errors += 1
        msg = f"Synced {total} items from public feeds."
        if errors:
            msg += f" ({errors} feed(s) unreachable right now.)"
        return redirect(url_for("index", notice=msg))

    @app.route("/add", methods=["POST"])
    def add_route():
        title = request.form.get("title", "").strip()
        deadline = request.form.get("deadline_date", "").strip()
        if title and deadline:
            tags = [t.strip() for t in request.form.get("tags", "").split(",") if t.strip()]
            upsert_opportunity(
                {
                    "title": title,
                    "organization": request.form.get("organization", "Community"),
                    "category": request.form.get("category", "hackathon"),
                    "prize_amount": float(request.form.get("prize_amount") or 0),
                    "deadline_date": deadline,
                    "is_remote": request.form.get("is_remote") == "1",
                    "location": request.form.get("location", "UK / Online"),
                    "eligibility": request.form.get("eligibility", "Open to UK applicants"),
                    "url": request.form.get("url", ""),
                    "description": request.form.get("description", ""),
                    "tags": tags,
                },
                db_path=app.config["DB_PATH"],
            )
            return redirect(url_for("index", notice=f"Saved '{title}' to Opportunity Scout."))
        return redirect(url_for("index"))

    @app.route("/bookmark/<int:opp_id>", methods=["POST"])
    def bookmark_route(opp_id: int):
        status = request.form.get("status", "bookmarked")
        notes = request.form.get("notes", "")
        if status == "remove":
            remove_bookmark(opp_id, app.config["DB_PATH"])
        else:
            set_bookmark(opp_id, status=status, notes=notes, db_path=app.config["DB_PATH"])
        return redirect(url_for("index"))

    @app.route("/export.ics", methods=["GET"])
    def export_ics():
        saved_only = request.args.get("saved") == "1"
        rows = search_opportunities(bookmarked_only=saved_only, include_expired=False, limit=200, db_path=app.config["DB_PATH"])
        ics_body = build_ics(rows)
        filename = "saved_deadlines.ics" if saved_only else "all_opportunity_deadlines.ics"
        return Response(
            ics_body,
            mimetype="text/calendar",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.route("/export.csv", methods=["GET"])
    def export_csv():
        rows = search_opportunities(include_expired=False, limit=500, db_path=app.config["DB_PATH"])
        buf = io.StringIO()
        fields = [
            "id", "title", "organization", "category", "prize_amount", "currency",
            "deadline_date", "days_remaining", "urgency", "location", "bookmark_status", "url",
        ]
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=opportunities.csv"},
        )

    @app.route("/api/opportunities", methods=["GET"])
    def api_opportunities():
        db = app.config["DB_PATH"]
        return jsonify({
            "stats": get_dashboard_stats(db),
            "funding_by_category": run_named_query("funding_by_category", db),
            "opportunities": search_opportunities(db_path=db),
        })

    return app
