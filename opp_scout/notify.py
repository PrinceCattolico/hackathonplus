from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .calendar_export import build_ics
from .config import PROJECT_ROOT, get_feeds_path, load_env_file
from .db import search_opportunities, seed_demo_data, upsert_opportunity
from .ingestor import fetch_feed_records, load_feed_configs


def _format_award(amount: float | int | None, currency: str | None) -> str:
    if not amount:
        return ""
    sym = "£" if (currency or "GBP").upper() == "GBP" else "$"
    return f" ({sym}{float(amount):,.0f})"


def select_balanced_cs_items(items: list[dict], limit: int = 8) -> list[dict]:
    priority_groups = [
        ("hackathon", 3),
        ("scholarship", 2),
        ("grant", 2),
        ("fellowship", 1),
        ("bounty", 1),
    ]
    chosen: list[dict] = []
    seen_ids: set[int] = set()

    for cat, cap in priority_groups:
        taken = 0
        for item in items:
            if item.get("category") == cat and item["id"] not in seen_ids:
                chosen.append(item)
                seen_ids.add(item["id"])
                taken += 1
                if taken >= cap or len(chosen) >= limit:
                    break
        if len(chosen) >= limit:
            break

    if len(chosen) < limit:
        for item in items:
            if item["id"] not in seen_ids:
                chosen.append(item)
                seen_ids.add(item["id"])
                if len(chosen) >= limit:
                    break

    chosen.sort(key=lambda o: (o.get("deadline_date", "9999-99-99"), o.get("category", "")))
    return chosen


def format_digest(items: list[dict], limit: int = 8) -> str:
    balanced = select_balanced_cs_items(items, limit=limit)
    if not balanced:
        return "No upcoming UK Computer Science hackathons, scholarships, or grants found."
    lines = ["**hackathonplus (UK Computer Science) — Upcoming Deadlines**", ""]
    for o in balanced:
        award = _format_award(o.get("prize_amount"), o.get("currency"))
        location = (o.get("location") or "UK / Online").strip()
        url_part = f" — {o['url']}" if o.get("url") else ""
        lines.append(
            f"- [{o['category'].upper()}] **{o['title']}**{award} | "
            f"Location: {location} | Due: {o['deadline_date']} ({o['days_remaining']}d left){url_part}"
        )
    return "\n".join(lines)


def write_daily_snapshots(items: list[dict], out_dir: Path | None = None) -> tuple[Path, Path]:
    target_dir = out_dir or (PROJECT_ROOT / "data")
    target_dir.mkdir(parents=True, exist_ok=True)

    ics_path = target_dir / "upcoming_deadlines.ics"
    ics_path.write_text(build_ics(items, calendar_name="hackathonplus UK CS Deadlines"), encoding="utf-8")

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    md_path = target_dir / "UPCOMING.md"
    md_lines = [
        f"# Upcoming UK CS Hackathons, Scholarships & Grants ({today})",
        "",
        "| Category | Title | Location | Award | Deadline | Days Left |",
        "| :--- | :--- | :--- | ---: | :--- | ---: |",
    ]
    for o in items[:30]:
        sym = "£" if (o.get("currency") or "GBP").upper() == "GBP" else "$"
        award = f"{sym}{float(o['prize_amount']):,.0f}" if o.get("prize_amount") else "-"
        location = (o.get("location") or "UK / Online").strip()
        title_cell = f"[{o['title']}]({o['url']})" if o.get("url") else o["title"]
        md_lines.append(
            f"| {o['category']} | {title_cell} | {location} | {award} | "
            f"{o['deadline_date']} | {o['days_remaining']}d |"
        )
    md_lines.append("")
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return ics_path, md_path


def send_discord_webhook(webhook_url: str, message: str) -> None:
    payload = json.dumps({"content": message[:1950]}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "HackathonPlusScoutUK/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def run_daily_digest(
    db_path: str | Path | None = None,
    max_days: int = 45,
    write_snapshot: bool = True,
) -> int:
    load_env_file()
    seed_demo_data(db_path)

    feeds = [f for f in load_feed_configs(get_feeds_path()) if f.get("enabled", True)]
    for feed in feeds:
        try:
            for rec in fetch_feed_records(feed):
                upsert_opportunity(
                    rec,
                    source_name=feed.get("name", "UK CS Feed"),
                    feed_type=feed.get("feed_type", "rss"),
                    feed_url=feed.get("url", ""),
                    db_path=db_path,
                )
        except (urllib.error.URLError, ValueError, OSError):
            continue

    upcoming = search_opportunities(max_days=max_days, include_expired=False, limit=40, db_path=db_path)
    if write_snapshot:
        ics_path, md_path = write_daily_snapshots(upcoming)
        print(f"Updated snapshots: {ics_path.name}, {md_path.name}")

    digest = format_digest(upcoming)
    print(digest)

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        Path(summary_path).write_text(digest + "\n", encoding="utf-8")

    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if webhook:
        send_discord_webhook(webhook, digest)
        print("Sent digest to Discord webhook.")
    return 0


if __name__ == "__main__":
    sys.exit(run_daily_digest())
