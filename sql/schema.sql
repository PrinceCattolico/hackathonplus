PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    feed_type   TEXT NOT NULL DEFAULT 'manual',
    feed_url    TEXT,
    last_synced TEXT
);

CREATE TABLE IF NOT EXISTS opportunities (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint     TEXT NOT NULL UNIQUE,
    source_id       INTEGER,
    title           TEXT NOT NULL,
    organization    TEXT NOT NULL DEFAULT 'Community',
    category        TEXT NOT NULL CHECK (category IN ('hackathon', 'grant', 'scholarship', 'fellowship', 'bounty')),
    prize_amount    REAL NOT NULL DEFAULT 0 CHECK (prize_amount >= 0),
    currency        TEXT NOT NULL DEFAULT 'GBP',
    deadline_date   TEXT NOT NULL,
    is_remote       INTEGER NOT NULL DEFAULT 1,
    location        TEXT NOT NULL DEFAULT 'UK / Online',
    eligibility     TEXT NOT NULL DEFAULT 'Open to UK applicants',
    url             TEXT NOT NULL DEFAULT '',
    description     TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (source_id) REFERENCES sources(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS opportunity_tags (
    opportunity_id  INTEGER NOT NULL,
    tag_id          INTEGER NOT NULL,
    PRIMARY KEY (opportunity_id, tag_id),
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS saved_bookmarks (
    opportunity_id  INTEGER PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'bookmarked'
                    CHECK (status IN ('bookmarked', 'in_progress', 'submitted', 'won')),
    notes           TEXT NOT NULL DEFAULT '',
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_opp_deadline ON opportunities(deadline_date ASC);
CREATE INDEX IF NOT EXISTS idx_opp_category ON opportunities(category, deadline_date ASC);

CREATE VIRTUAL TABLE IF NOT EXISTS opportunities_fts USING fts5(
    title,
    organization,
    eligibility,
    location,
    description,
    content='opportunities',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS trg_opp_ai AFTER INSERT ON opportunities BEGIN
    INSERT INTO opportunities_fts(rowid, title, organization, eligibility, location, description)
    VALUES (new.id, new.title, new.organization, new.eligibility, new.location, new.description);
END;

CREATE TRIGGER IF NOT EXISTS trg_opp_ad AFTER DELETE ON opportunities BEGIN
    INSERT INTO opportunities_fts(opportunities_fts, rowid, title, organization, eligibility, location, description)
    VALUES ('delete', old.id, old.title, old.organization, old.eligibility, old.location, old.description);
END;

CREATE TRIGGER IF NOT EXISTS trg_opp_au AFTER UPDATE ON opportunities BEGIN
    INSERT INTO opportunities_fts(opportunities_fts, rowid, title, organization, eligibility, location, description)
    VALUES ('delete', old.id, old.title, old.organization, old.eligibility, old.location, old.description);
    INSERT INTO opportunities_fts(rowid, title, organization, eligibility, location, description)
    VALUES (new.id, new.title, new.organization, new.eligibility, new.location, new.description);
END;

CREATE VIEW IF NOT EXISTS v_opportunities_enriched AS
SELECT
    o.id,
    o.title,
    o.organization,
    o.category,
    ROUND(o.prize_amount, 2) AS prize_amount,
    o.currency,
    o.deadline_date,
    CAST(julianday(o.deadline_date) - julianday(date('now')) AS INTEGER) AS days_remaining,
    CASE
        WHEN julianday(o.deadline_date) < julianday(date('now')) THEN 'expired'
        WHEN julianday(o.deadline_date) - julianday(date('now')) <= 7 THEN 'urgent'
        WHEN julianday(o.deadline_date) - julianday(date('now')) <= 30 THEN 'soon'
        ELSE 'upcoming'
    END AS urgency,
    o.is_remote,
    o.location,
    o.eligibility,
    o.url,
    o.description,
    COALESCE(sb.status, '') AS bookmark_status,
    COALESCE(sb.notes, '') AS bookmark_notes,
    COALESCE(
        (
            SELECT GROUP_CONCAT(t.name, ', ')
            FROM opportunity_tags ot
            JOIN tags t ON t.id = ot.tag_id
            WHERE ot.opportunity_id = o.id
        ),
        ''
    ) AS tag_list
FROM opportunities o
LEFT JOIN saved_bookmarks sb ON sb.opportunity_id = o.id;
