from __future__ import annotations

import email.utils
import hashlib
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from typing import Any

USER_AGENT = "HackathonPlusUK/1.0 (+https://github.com/PrinceCattolico/hackathonplus)"

UK_LOCATIONS = [
    "London, UK", "Manchester, UK", "Birmingham, UK", "Edinburgh, UK", "Glasgow, UK",
    "Bristol, UK", "Leeds, UK", "Liverpool, UK", "Oxford, UK", "Cambridge, UK",
    "Northampton, UK", "Nottingham, UK", "Sheffield, UK", "Newcastle, UK", "Cardiff, UK",
    "Belfast, UK", "Coventry, UK", "Leicester, UK", "Milton Keynes, UK", "Southampton, UK",
]

UK_KEYWORDS = (
    "united kingdom", "uk", "britain", "british", "england", "scotland", "wales",
    "northern ireland", "ukri", "innovate uk", "epsrc", "london", "manchester", "birmingham",
    "edinburgh", "glasgow", "bristol", "leeds", "oxford", "cambridge", "northampton",
    "cardiff", "belfast", "midlands", "gbp", "£",
)

NON_UK_EXCLUSIVE = (
    "us citizens only", "u.s. residents only", "united states only", "canada only",
    "india only", "australia only", "residents of the united states",
)

CS_TECH_KEYWORDS = (
    "computer science", "computing", "software", "python", "sql", "database", "data science",
    "data engineering", "artificial intelligence", "machine learning", "deep learning", "llm",
    "cyber", "cybersecurity", "cloud", "developer", "coding", "programming", "hackathon",
    "open source", "open-source", "algorithm", "quantum computing", "robotics", "fintech",
    "digital", "web", "api", "devops", "distributed systems", "supercomputing", "hpc",
    "dirac", "gridpp", "semiconductor", "autonomous", "nlp", "computer vision",
)

NON_CS_BLOCKLIST = (
    "biology", "biological", "biotech", "bioscience", "life sciences", "life science",
    "clinical", "brain", "disease", "therapeutic", "therapeutics", "cns", "medical",
    "medicine", "healthcare", "health care", "nursing", "pharma", "pharmaceutical",
    "oncology", "cancer", "dementia", "genomic", "genomics", "immunology", "vaccine",
    "agriculture", "veterinary", "livestock", "forestry", "archaeology", "humanities",
    "arts and humanities", "theatre", "museum", "soil", "marine biology", "mental health",
    "astronomy", "planetary", "solar", "astrophysics", "geology", "paleontology",
)


def compute_fingerprint(title: str, url: str, organization: str = "") -> str:
    key = (url.strip().lower() or f"{title.strip().lower()}|{organization.strip().lower()}")
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def _strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_prize_and_currency(text: str) -> tuple[float, str]:
    raw = text or ""
    gbp_match = re.search(r"£\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,})(?:\.[0-9]{1,2})?", raw)
    if gbp_match:
        try:
            return float(gbp_match.group(1).replace(",", "")), "GBP"
        except ValueError:
            pass
    usd_match = re.search(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,})(?:\.[0-9]{1,2})?", raw)
    if usd_match:
        try:
            return float(usd_match.group(1).replace(",", "")), "USD"
        except ValueError:
            pass
    return 0.0, "GBP"


def detect_uk_location(text: str, default_location: str = "UK / Online") -> str:
    lowered = (text or "").lower()
    for city_label in UK_LOCATIONS:
        city_name = city_label.split(",")[0].lower()
        if re.search(rf"\b{re.escape(city_name)}\b", lowered):
            return city_label
    if "online" in lowered or "virtual" in lowered or "remote" in lowered:
        return "UK / Online"
    if any(re.search(rf"\b{re.escape(k)}\b", lowered) for k in ("united kingdom", "uk", "ukri", "innovate uk", "britain", "england", "scotland", "wales")):
        return "United Kingdom"
    return default_location


def is_uk_relevant(title: str, description: str, location: str = "", default_org: str = "") -> bool:
    combined = f"{title} {description} {location} {default_org}".lower()
    if any(phrase in combined for phrase in NON_UK_EXCLUSIVE):
        return False
    if any(k in combined for k in UK_KEYWORDS):
        return True
    if any(word in combined for word in ("online", "virtual", "remote")):
        return True
    return False


def is_cs_relevant(title: str, description: str, category: str = "") -> bool:
    combined = f"{title} {description}".lower()
    if any(re.search(rf"\b{re.escape(term)}\b", combined) for term in NON_CS_BLOCKLIST):
        return False
    if category.lower() == "hackathon":
        return True
    return any(re.search(rf"\b{re.escape(term)}\b", combined) for term in CS_TECH_KEYWORDS)


def _parse_deadline_or_default(raw_date: str | None, fallback_days: int = 30) -> str:
    if raw_date:
        iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", raw_date)
        if iso:
            return iso.group(1)
        try:
            dt = email.utils.parsedate_to_datetime(raw_date)
            candidate = dt.date()
            if candidate >= date.today():
                return candidate.isoformat()
            return (date.today() + timedelta(days=21)).isoformat()
        except (TypeError, ValueError):
            pass
    return (date.today() + timedelta(days=fallback_days)).isoformat()


def parse_rss_xml(
    xml_text: str,
    *,
    default_category: str = "hackathon",
    default_org: str = "UK Community",
    default_location: str = "UK / Online",
    uk_only: bool = True,
    cs_only: bool = True,
) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_text)
    records: list[dict[str, Any]] = []

    items = root.findall(".//item")
    if items:
        for item in items:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = _strip_html(item.findtext("description") or "")
            pub_date = item.findtext("pubDate")
            if not title:
                continue
            if uk_only and not is_uk_relevant(title, desc, default_location, default_org):
                continue
            if cs_only and not is_cs_relevant(title, desc, default_category):
                continue
            prize, currency = _extract_prize_and_currency(f"{title} {desc}")
            location = detect_uk_location(f"{title} {desc}", default_location=default_location)
            records.append({
                "fingerprint": compute_fingerprint(title, link, default_org),
                "title": title,
                "organization": default_org,
                "category": default_category,
                "prize_amount": prize,
                "currency": currency,
                "deadline_date": _parse_deadline_or_default(pub_date),
                "is_remote": 1 if ("online" in location.lower() or "remote" in location.lower() or location == "United Kingdom") else 0,
                "location": location,
                "eligibility": "UK CS students & developers / see listing",
                "url": link,
                "description": desc[:600],
                "tags": ["uk", "cs", default_category, "feed"],
            })
        return records

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
    for entry in entries:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
        link_el = entry.find("atom:link", ns) or entry.find("link")
        link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
        summary = _strip_html(
            entry.findtext("atom:summary", default="", namespaces=ns) or entry.findtext("summary") or ""
        )
        updated = entry.findtext("atom:updated", default="", namespaces=ns) or entry.findtext("updated")
        if not title:
            continue
        if uk_only and not is_uk_relevant(title, summary, default_location, default_org):
            continue
        if cs_only and not is_cs_relevant(title, summary, default_category):
            continue
        prize, currency = _extract_prize_and_currency(f"{title} {summary}")
        location = detect_uk_location(f"{title} {summary}", default_location=default_location)
        records.append({
            "fingerprint": compute_fingerprint(title, link, default_org),
            "title": title,
            "organization": default_org,
            "category": default_category,
            "prize_amount": prize,
            "currency": currency,
            "deadline_date": _parse_deadline_or_default(updated),
            "is_remote": 1 if ("online" in location.lower() or "remote" in location.lower() or location == "United Kingdom") else 0,
            "location": location,
            "eligibility": "UK CS students & developers / see listing",
            "url": link,
            "description": summary[:600],
            "tags": ["uk", "cs", default_category, "feed"],
        })
    return records


def load_feed_configs(feeds_path: Path) -> list[dict[str, Any]]:
    if not feeds_path.exists():
        return []
    return json.loads(feeds_path.read_text(encoding="utf-8"))


def fetch_feed_records(feed_cfg: dict[str, Any], timeout: int = 15) -> list[dict[str, Any]]:
    url = str(feed_cfg.get("url", "")).strip()
    if not url:
        return []
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="ignore")

    feed_type = str(feed_cfg.get("feed_type", "rss")).lower()
    category = str(feed_cfg.get("category", "hackathon")).lower()
    name = str(feed_cfg.get("name", "UK Public Feed"))
    default_location = str(feed_cfg.get("default_location", "UK / Online"))

    if feed_type == "json":
        payload = json.loads(body)
        items = payload if isinstance(payload, list) else payload.get("items", [])
        results: list[dict[str, Any]] = []
        for item in items:
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            item_url = str(item.get("url", "")).strip()
            org = str(item.get("organization", name))
            desc = str(item.get("description", ""))
            cat = str(item.get("category", category)).lower()
            loc = str(item.get("location", "")).strip() or detect_uk_location(f"{title} {desc}", default_location)
            if not is_uk_relevant(title, desc, loc, org):
                continue
            if not is_cs_relevant(title, desc, cat):
                continue
            results.append({
                "fingerprint": compute_fingerprint(title, item_url, org),
                "title": title,
                "organization": org,
                "category": cat,
                "prize_amount": float(item.get("prize_amount", 0) or 0),
                "currency": str(item.get("currency", "GBP")),
                "deadline_date": _parse_deadline_or_default(item.get("deadline_date")),
                "is_remote": 1 if item.get("is_remote", True) else 0,
                "location": loc,
                "eligibility": str(item.get("eligibility", "Open to UK CS applicants")),
                "url": item_url,
                "description": desc[:600],
                "tags": list(item.get("tags", ["uk", "cs", cat])),
            })
        return results

    return parse_rss_xml(
        body,
        default_category=category,
        default_org=name,
        default_location=default_location,
        uk_only=True,
        cs_only=True,
    )
