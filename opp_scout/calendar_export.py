from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any


def _escape_ics(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def build_ics(opportunities: list[dict[str, Any]], calendar_name: str = "Opportunity Scout Deadlines") -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//HackathonGrantScout//PythonSQL//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape_ics(calendar_name)}",
    ]

    for opp in opportunities:
        raw_date = str(opp.get("deadline_date", "")).strip()
        try:
            d = date.fromisoformat(raw_date[:10])
        except ValueError:
            continue
        dt_start = d.strftime("%Y%m%d")
        dt_end = (d + timedelta(days=1)).strftime("%Y%m%d")
        uid = f"opp-{opp.get('id', 'x')}-{dt_start}@opportunity-scout.local"
        summary = f"[{str(opp.get('category', 'opp')).upper()} DEADLINE] {opp.get('title', 'Opportunity')}"
        desc_parts = [
            f"Organization: {opp.get('organization', 'Community')}",
            f"Award/Prize: {opp.get('currency', 'USD')} {float(opp.get('prize_amount', 0)):,.2f}",
            f"Eligibility: {opp.get('eligibility', 'Open')}",
        ]
        if opp.get("url"):
            desc_parts.append(f"URL: {opp['url']}")
        if opp.get("description"):
            desc_parts.append("")
            desc_parts.append(str(opp["description"]))

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{dt_start}",
            f"DTEND;VALUE=DATE:{dt_end}",
            f"SUMMARY:{_escape_ics(summary)}",
            f"DESCRIPTION:{_escape_ics(chr(10).join(desc_parts))}",
            f"LOCATION:{_escape_ics(str(opp.get('location', 'Online')))}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER:-P3D",
            f"DESCRIPTION:{_escape_ics('3 days left: ' + summary)}",
            "END:VALARM",
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
